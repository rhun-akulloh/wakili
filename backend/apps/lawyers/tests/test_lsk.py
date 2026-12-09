from django.contrib.admin.sites import site
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.testing import PASSWORD, auth_client, make_client_user, make_lawyer
from apps.lawyers.admin import LawyerProfileAdmin
from apps.lawyers.models import LawyerProfile
from apps.lawyers.validators import normalize_lsk_number, validate_lsk_number


class LskNumberFormatTests(TestCase):
    def test_accepts_admission_and_practising_numbers(self):
        for value in ("P.105/1234/10", "p105/56/98", " P.105 / 7 / 2004 ", "P.105/18000/20"):
            validate_lsk_number(value)

    def test_rejects_other_shapes(self):
        for value in ("OTHER", "12345", "P.106/1234/10", "LSK/2024/01234", "P.105/1234", "P.105/12/3"):
            with self.assertRaises(ValidationError, msg=value):
                validate_lsk_number(value)

    def test_normalizes(self):
        self.assertEqual(normalize_lsk_number(" p105 / 56 / 98 "), "P.105/56/98")
        self.assertEqual(normalize_lsk_number("p.105/01234/2015"), "P.105/1234/15")
        self.assertEqual(normalize_lsk_number(None), "")


class LskNumberUniquenessTests(TestCase):
    def test_database_rejects_duplicate_numbers(self):
        first = make_lawyer("a@example.com")
        other = make_lawyer("b@example.com")
        other.lsk_number = first.lsk_number.lower()
        with self.assertRaises(IntegrityError), transaction.atomic():
            other.save()

    def test_many_lawyers_may_have_no_number_yet(self):
        for email in ("a@example.com", "b@example.com"):
            profile = make_lawyer(email, verified=False)
            profile.lsk_number = ""
            profile.save()
        self.assertEqual(LawyerProfile.objects.filter(lsk_number="").count(), 2)

    def test_model_cannot_be_verified_without_number(self):
        profile = make_lawyer(verified=True)
        profile.lsk_number = ""
        with self.assertRaises(ValidationError) as ctx:
            profile.full_clean()
        self.assertIn("lsk_number", ctx.exception.message_dict)


class RegisterWithLskNumberTests(TestCase):
    def setUp(self):
        cache.clear()
        self.api = APIClient()

    def register(self, email="adv@example.com", **extra):
        data = {"email": email, "password": PASSWORD, "first_name": "Achieng", "last_name": "Mwangi", "role": "lawyer"}
        data.update(extra)
        return self.api.post(reverse("register"), data, format="json")

    def test_lawyer_can_send_bar_details_at_signup(self):
        res = self.register(lsk_number="p105 / 1234 / 2015", admission_year=2015)
        self.assertEqual(res.status_code, 201, res.data)
        profile = User.objects.get(email="adv@example.com").lawyer_profile
        self.assertEqual(profile.lsk_number, "P.105/1234/15")
        self.assertEqual(profile.admission_year, 2015)
        self.assertEqual(profile.verification_status, "pending")

    def test_bad_format_is_rejected(self):
        res = self.register(lsk_number="12345")
        self.assertEqual(res.status_code, 400)
        self.assertIn("lsk_number", res.data)
        self.assertFalse(User.objects.filter(email="adv@example.com").exists())

    def test_number_already_claimed_is_rejected(self):
        existing = make_lawyer()
        res = self.register(lsk_number=existing.lsk_number)
        self.assertEqual(res.status_code, 400)
        self.assertIn("lsk_number", res.data)

    def test_future_admission_year_is_rejected(self):
        res = self.register(lsk_number="P.105/1/15", admission_year=3000)
        self.assertEqual(res.status_code, 400)

    def test_next_year_is_rejected_and_this_year_is_allowed(self):
        from apps.lawyers.models import current_year

        res = self.register(lsk_number="P.105/2/27", admission_year=current_year() + 1)
        self.assertEqual(res.status_code, 400)
        self.assertIn("admission_year", res.data)
        res = self.register(email="now@example.com", lsk_number="P.105/3/26", admission_year=current_year())
        self.assertEqual(res.status_code, 201, res.data)


class ProfileLskNumberTests(TestCase):
    def patch(self, profile, data):
        return auth_client(profile.user).patch(reverse("lawyer-me"), data, format="json")

    def test_number_is_normalized_and_status_exposed(self):
        profile = make_lawyer(verified=False)
        res = self.patch(profile, {"lsk_number": " p105 / 77 / 23 "})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["lsk_number"], "P.105/77/23")
        self.assertEqual(res.data["verification_status"], "pending")
        self.assertFalse(res.data["is_verified"])

    def test_practising_certificate_number_gets_a_clear_message(self):
        res = self.patch(make_lawyer(verified=False), {"lsk_number": "LSK/2024/01234"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("practising certificate", str(res.data["lsk_number"]))

    def test_bad_format_is_rejected(self):
        res = self.patch(make_lawyer(verified=False), {"lsk_number": "not-a-number"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("lsk_number", res.data)

    def test_cannot_claim_another_lawyers_number(self):
        taken = make_lawyer("a@example.com")
        res = self.patch(make_lawyer("b@example.com", verified=False), {"lsk_number": taken.lsk_number})
        self.assertEqual(res.status_code, 400)

    def test_cannot_clear_number(self):
        res = self.patch(make_lawyer(verified=False), {"lsk_number": ""})
        self.assertEqual(res.status_code, 400)

    def test_verified_lawyer_can_resend_same_number(self):
        profile = make_lawyer(verified=True)
        res = self.patch(profile, {"lsk_number": profile.lsk_number.lower(), "bio": "Hi"})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(res.data["is_verified"])

    def test_verified_lawyer_cannot_switch_to_another_valid_number(self):
        res = self.patch(make_lawyer(verified=True), {"lsk_number": "P.105/55555/24"})
        self.assertEqual(res.status_code, 400)

    def test_profile_rejects_next_year(self):
        from apps.lawyers.models import current_year

        profile = make_lawyer(verified=False)
        res = self.patch(profile, {"admission_year": current_year() + 1})
        self.assertEqual(res.status_code, 400)
        self.assertIn("admission_year", res.data)
        self.assertEqual(self.patch(profile, {"admission_year": current_year()}).status_code, 200)

    def test_model_rejects_future_year(self):
        from apps.lawyers.models import current_year

        profile = make_lawyer(verified=False)
        profile.admission_year = current_year() + 1
        with self.assertRaises(ValidationError) as ctx:
            profile.full_clean()
        self.assertIn("admission_year", ctx.exception.message_dict)

    def test_me_endpoint_shows_status(self):
        profile = make_lawyer(verified=False)
        self.assertEqual(auth_client(profile.user).get(reverse("me")).data["verification_status"], "pending")


class AdminLskTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            email="admin@example.com", password="x", first_name="A", last_name="B"
        )
        self.request = RequestFactory().post("/")
        self.request.user = self.admin_user
        self.model_admin = LawyerProfileAdmin(LawyerProfile, site)
        self.notes = []
        self.model_admin.message_user = lambda request, msg, level=None: self.notes.append(msg)

    def test_verify_action_skips_lawyers_without_number(self):
        ready = make_lawyer("a@example.com", verified=False)
        missing = make_lawyer("b@example.com", verified=False)
        missing.lsk_number = ""
        missing.save()
        self.model_admin.mark_verified(self.request, LawyerProfile.objects.all())
        ready.refresh_from_db()
        missing.refresh_from_db()
        self.assertEqual(ready.verification_status, "verified")
        self.assertEqual(missing.verification_status, "pending")
        self.assertTrue(any("no LSK number" in n for n in self.notes))

    def test_reject_action(self):
        profile = make_lawyer(verified=False)
        self.model_admin.mark_rejected(self.request, LawyerProfile.objects.filter(pk=profile.pk))
        profile.refresh_from_db()
        self.assertEqual(profile.verification_status, "rejected")
        self.assertIsNone(profile.verified_at)

    def test_unverified_lawyer_cannot_accept_cases(self):
        from apps.bookings.models import CaseRequest

        profile = make_lawyer(verified=False)
        case = CaseRequest.objects.create(
            client=make_client_user(), lawyer=profile.user, subject="s", description="d"
        )
        res = auth_client(profile.user).post(reverse("case-accept", args=[case.pk]))
        self.assertEqual(res.status_code, 403)


class RequestVerificationTests(TestCase):
    def setUp(self):
        from django.core import mail

        self.outbox = mail.outbox
        User.objects.create_superuser(email="admin@example.com", password="x", first_name="A", last_name="B")
        self.url = reverse("lawyer-request-verification")

    def test_request_sets_pending_and_emails_staff(self):
        profile = make_lawyer(verified=False)
        res = auth_client(profile.user).post(self.url)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["verification_status"], "pending")
        self.assertIsNotNone(res.data["verification_requested_at"])
        self.assertEqual(len(self.outbox), 1)
        self.assertIn(profile.lsk_number, self.outbox[0].body)
        self.assertEqual(self.outbox[0].to, ["admin@example.com"])

    def test_second_request_within_a_day_is_refused(self):
        profile = make_lawyer(verified=False)
        auth_client(profile.user).post(self.url)
        res = auth_client(profile.user).post(self.url)
        self.assertEqual(res.status_code, 429)
        self.assertEqual(len(self.outbox), 1)

    def test_reminder_allowed_after_a_day(self):
        from datetime import timedelta

        from django.utils import timezone

        profile = make_lawyer(verified=False)
        profile.verification_requested_at = timezone.now() - timedelta(hours=25)
        profile.save()
        self.assertEqual(auth_client(profile.user).post(self.url).status_code, 200)

    def test_rejected_lawyer_can_ask_again_straight_away(self):
        from django.utils import timezone

        profile = make_lawyer(verified=False)
        profile.verification_status = LawyerProfile.Verification.REJECTED
        profile.verification_requested_at = timezone.now()
        profile.save()
        res = auth_client(profile.user).post(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["verification_status"], "pending")

    def test_missing_details_are_reported(self):
        profile = make_lawyer(verified=False)
        profile.lsk_number = ""
        profile.admission_year = None
        profile.save()
        res = auth_client(profile.user).post(self.url)
        self.assertEqual(res.status_code, 400)
        self.assertIn("lsk_number", res.data)
        self.assertIn("admission_year", res.data)

    def test_verified_lawyer_cannot_request(self):
        res = auth_client(make_lawyer(verified=True).user).post(self.url)
        self.assertEqual(res.status_code, 400)

    def test_clients_cannot_request(self):
        self.assertEqual(auth_client(make_client_user()).post(self.url).status_code, 403)
