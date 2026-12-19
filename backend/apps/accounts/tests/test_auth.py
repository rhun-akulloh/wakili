from datetime import timedelta
from smtplib import SMTPAuthenticationError
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import OTPChallenge, User
from apps.lawyers.models import LawyerProfile
from apps.core.testing import PASSWORD, last_otp_code, make_client_user


class AuthFlowTests(TestCase):
    def setUp(self):
        cache.clear()  # reset auth throttling between tests
        self.api = APIClient()

    def register(self, **overrides):
        data = {
            "email": "New.User@Example.com",
            "password": PASSWORD,
            "first_name": "Achieng",
            "last_name": "Mwangi",
            "role": "client",
        }
        data.update(overrides)
        return self.api.post(reverse("register"), data, format="json")

    def test_register_sends_otp_and_returns_no_tokens(self):
        res = self.register()
        self.assertEqual(res.status_code, 201, res.data)
        self.assertIn("challenge_id", res.data)
        self.assertNotIn("access", res.data)
        self.assertEqual(len(mail.outbox), 1)
        user = User.objects.get(email="new.user@example.com")
        self.assertFalse(user.email_verified)

    def test_register_lawyer_creates_pending_profile(self):
        res = self.register(role="lawyer")
        self.assertEqual(res.status_code, 201)
        user = User.objects.get(email="new.user@example.com")
        self.assertEqual(user.lawyer_profile.verification_status, "pending")

    def test_register_cannot_choose_admin_role(self):
        res = self.register(role="admin")
        self.assertEqual(res.status_code, 400)

    def test_register_duplicate_email_rejected(self):
        self.register()
        User.objects.filter(email="new.user@example.com").update(email_verified=True)
        res = self.register(email="new.user@example.com")
        self.assertEqual(res.status_code, 400)

    def test_register_again_replaces_unfinished_signup(self):
        self.register(role="lawyer")
        res = self.register(email="new.user@example.com", first_name="Akinyi", role="client")
        self.assertEqual(res.status_code, 201, res.data)
        user = User.objects.get(email="new.user@example.com")
        self.assertEqual(user.first_name, "Akinyi")
        self.assertEqual(user.role, "client")
        self.assertFalse(LawyerProfile.objects.exists())

    def test_register_does_not_replace_signed_in_account(self):
        self.register()
        User.objects.filter(email="new.user@example.com").update(last_login=timezone.now())
        res = self.register(email="new.user@example.com")
        self.assertEqual(res.status_code, 400)

    def test_register_when_email_fails_keeps_no_account(self):
        with mock.patch("apps.core.email.send_mail", side_effect=SMTPAuthenticationError(535, b"bad login")):
            with self.assertLogs("apps.core.email", level="ERROR"):
                res = self.register(role="lawyer")
        self.assertEqual(res.status_code, 503)
        self.assertIn("could not send", res.data["detail"])
        self.assertFalse(User.objects.filter(email="new.user@example.com").exists())
        # Once email works again the same address can sign up.
        res = self.register(role="lawyer")
        self.assertEqual(res.status_code, 201, res.data)

    def test_login_when_email_fails(self):
        make_client_user(email="old@example.com")
        with mock.patch("apps.core.email.send_mail", side_effect=OSError("network unreachable")):
            with self.assertLogs("apps.core.email", level="ERROR"):
                res = self.api.post(
                    reverse("login"), {"email": "old@example.com", "password": PASSWORD}, format="json"
                )
        self.assertEqual(res.status_code, 503)
        self.assertFalse(OTPChallenge.objects.exists())

    def test_register_weak_password_rejected(self):
        res = self.register(password="123")
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", str(res.data).lower())

    def test_verify_otp_issues_tokens_and_verifies_email(self):
        challenge_id = self.register().data["challenge_id"]
        res = self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": last_otp_code()}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)
        self.assertTrue(User.objects.get(email="new.user@example.com").email_verified)

        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        me = self.api.get(reverse("me"))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["email"], "new.user@example.com")

    def test_otp_cannot_be_reused(self):
        challenge_id = self.register().data["challenge_id"]
        code = last_otp_code()
        self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": code}, format="json")
        res = self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": code}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_wrong_code_counts_attempts_and_locks(self):
        challenge_id = self.register().data["challenge_id"]
        code = last_otp_code()
        wrong = "000000" if code != "000000" else "111111"
        for remaining in (4, 3, 2, 1, 0):
            res = self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": wrong}, format="json")
            self.assertEqual(res.status_code, 400)
            self.assertEqual(res.data["attempts_remaining"], remaining)
        # Even the right code fails once attempts are used up.
        res = self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": code}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertNotIn("access", res.data)

    def test_expired_code_rejected(self):
        challenge_id = self.register().data["challenge_id"]
        OTPChallenge.objects.filter(pk=challenge_id).update(expires_at=timezone.now() - timedelta(seconds=1))
        res = self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": last_otp_code()}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_otp_is_stored_hashed(self):
        challenge_id = self.register().data["challenge_id"]
        challenge = OTPChallenge.objects.get(pk=challenge_id)
        self.assertNotEqual(challenge.code_hash, last_otp_code())
        self.assertEqual(len(challenge.code_hash), 64)

    def test_login_requires_correct_password_then_otp(self):
        make_client_user()
        bad = self.api.post(reverse("login"), {"email": "client@example.com", "password": "wrong"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)

        res = self.api.post(reverse("login"), {"email": "CLIENT@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("access", res.data)
        verify = self.api.post(
            reverse("otp-verify"), {"challenge_id": res.data["challenge_id"], "code": last_otp_code()}, format="json"
        )
        self.assertEqual(verify.status_code, 200)
        self.assertIn("access", verify.data)

    def test_inactive_user_cannot_log_in(self):
        make_client_user(is_active=False)
        res = self.api.post(reverse("login"), {"email": "client@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_new_login_invalidates_previous_challenge(self):
        make_client_user()
        first = self.api.post(reverse("login"), {"email": "client@example.com", "password": PASSWORD}, format="json")
        first_code = last_otp_code()
        self.api.post(reverse("login"), {"email": "client@example.com", "password": PASSWORD}, format="json")
        res = self.api.post(
            reverse("otp-verify"), {"challenge_id": first.data["challenge_id"], "code": first_code}, format="json"
        )
        self.assertEqual(res.status_code, 400)

    def test_resend_has_cooldown_then_sends_new_code(self):
        challenge_id = self.register().data["challenge_id"]
        old_code = last_otp_code()
        res = self.api.post(reverse("otp-resend"), {"challenge_id": challenge_id}, format="json")
        self.assertEqual(res.status_code, 429)

        OTPChallenge.objects.filter(pk=challenge_id).update(sent_at=timezone.now() - timedelta(minutes=2))
        res = self.api.post(reverse("otp-resend"), {"challenge_id": challenge_id}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)
        new_code = last_otp_code()
        if new_code != old_code:
            bad = self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": old_code}, format="json")
            self.assertEqual(bad.status_code, 400)
        ok = self.api.post(reverse("otp-verify"), {"challenge_id": challenge_id, "code": new_code}, format="json")
        self.assertEqual(ok.status_code, 200)

    def test_resend_limit(self):
        challenge_id = self.register().data["challenge_id"]
        for _ in range(3):
            OTPChallenge.objects.filter(pk=challenge_id).update(sent_at=timezone.now() - timedelta(minutes=2))
            self.assertEqual(self.api.post(reverse("otp-resend"), {"challenge_id": challenge_id}, format="json").status_code, 200)
        OTPChallenge.objects.filter(pk=challenge_id).update(sent_at=timezone.now() - timedelta(minutes=2))
        res = self.api.post(reverse("otp-resend"), {"challenge_id": challenge_id}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_logout_blacklists_refresh_token(self):
        challenge_id = self.register().data["challenge_id"]
        tokens = self.api.post(
            reverse("otp-verify"), {"challenge_id": challenge_id, "code": last_otp_code()}, format="json"
        ).data
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        res = self.api.post(reverse("logout"), {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(res.status_code, 205)
        self.api.credentials()
        res = self.api.post(reverse("token-refresh"), {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(res.status_code, 401)

    def test_me_requires_auth(self):
        self.assertEqual(self.api.get(reverse("me")).status_code, 401)

    def test_me_cannot_change_role_or_email(self):
        user = make_client_user()
        self.api.force_authenticate(user)
        res = self.api.patch(reverse("me"), {"role": "lawyer", "email": "x@example.com", "first_name": "Akinyi"}, format="json")
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.role, "client")
        self.assertEqual(user.email, "client@example.com")
        self.assertEqual(user.first_name, "Akinyi")
