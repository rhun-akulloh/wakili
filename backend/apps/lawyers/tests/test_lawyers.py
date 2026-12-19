from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.bookings.models import CaseRequest
from apps.core.testing import auth_client, make_client_user, make_lawyer
from apps.lawyers.models import LawyerProfile, LegalField
from apps.reviews.models import Review


class LawyerSearchTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.family_nbi = make_lawyer("a@example.com", county="Nairobi", town="Westlands", specialities=["family-law"])
        self.crim_msa = make_lawyer("b@example.com", county="Mombasa", town="Nyali", specialities=["criminal-law"])
        self.pending = make_lawyer("c@example.com", verified=False, specialities=["family-law"])

    def ids(self, res):
        return {item["id"] for item in res.data["results"]}

    def test_search_is_public_and_only_shows_verified(self):
        res = self.api.get(reverse("lawyer-list"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.ids(res), {self.family_nbi.id, self.crim_msa.id})

    def test_filter_by_speciality_and_location(self):
        res = self.api.get(reverse("lawyer-list"), {"speciality": "family-law", "location": "nairobi"})
        self.assertEqual(self.ids(res), {self.family_nbi.id})
        res = self.api.get(reverse("lawyer-list"), {"speciality": "family-law", "county": "Mombasa"})
        self.assertEqual(self.ids(res), set())
        res = self.api.get(reverse("lawyer-list"), {"location": "nyali"})
        self.assertEqual(self.ids(res), {self.crim_msa.id})

    def test_pending_lawyer_detail_is_hidden(self):
        self.assertEqual(self.api.get(reverse("lawyer-detail", args=[self.pending.id])).status_code, 404)
        self.assertEqual(self.api.get(reverse("lawyer-detail", args=[self.family_nbi.id])).status_code, 200)

    def test_public_profile_hides_private_fields(self):
        data = self.api.get(reverse("lawyer-detail", args=[self.family_nbi.id])).data
        for hidden in ("lsk_number", "verification_note", "email"):
            self.assertNotIn(hidden, data)

    def test_profile_shows_active_cases_and_rating(self):
        client = make_client_user()
        CaseRequest.objects.create(client=client, lawyer=self.family_nbi.user, subject="a", description="d", status="accepted")
        done = CaseRequest.objects.create(client=client, lawyer=self.family_nbi.user, subject="b", description="d", status="completed")
        CaseRequest.objects.create(client=client, lawyer=self.family_nbi.user, subject="c", description="d", status="pending")
        Review.objects.create(case=done, reviewer=client, reviewee=self.family_nbi.user, rating=4)
        viewer = auth_client(client)
        data = viewer.get(reverse("lawyer-detail", args=[self.family_nbi.id])).data
        self.assertEqual(data["active_cases_count"], 1)
        self.assertEqual(data["average_rating"], 4.0)
        self.assertEqual(data["review_count"], 1)
        reviews = viewer.get(reverse("lawyer-reviews", args=[self.family_nbi.id])).data["results"]
        self.assertEqual(len(reviews), 1)

    def test_visitors_only_get_a_preview(self):
        preview = {"id", "first_name", "last_name", "photo", "specialities", "county", "town", "is_verified", "preview"}
        listed = self.api.get(reverse("lawyer-list")).data["results"]
        self.assertTrue(listed)
        for item in listed:
            self.assertEqual(set(item), preview)
        detail = self.api.get(reverse("lawyer-detail", args=[self.family_nbi.id])).data
        self.assertEqual(set(detail), preview)
        self.assertTrue(detail["is_verified"])
        for hidden in ("bio", "office_address", "admission_year", "average_rating", "active_cases_count", "user_id"):
            self.assertNotIn(hidden, detail)

    def test_signed_in_users_get_the_full_profile(self):
        viewer = auth_client(make_client_user())
        detail = viewer.get(reverse("lawyer-detail", args=[self.family_nbi.id])).data
        for shown in ("bio", "office_address", "admission_year", "average_rating"):
            self.assertIn(shown, detail)
        self.assertNotIn("preview", detail)

    def test_reviews_need_sign_in(self):
        self.assertEqual(self.api.get(reverse("lawyer-reviews", args=[self.family_nbi.id])).status_code, 401)

    def test_visitors_cannot_send_requests(self):
        res = self.api.post(reverse("case-list"), {"lawyer_profile_id": self.family_nbi.id, "subject": "a", "description": "d"}, format="json")
        self.assertIn(res.status_code, (401, 403))


class MyLawyerProfileTests(TestCase):
    def test_lawyer_edits_own_profile(self):
        profile = make_lawyer(verified=False)
        field = LegalField.objects.get(slug="tax-law")
        res = auth_client(profile.user).patch(
            reverse("lawyer-me"),
            {"bio": "Tax advocate", "specialities": [field.id], "offers_pro_bono": True, "county": "Kisumu"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["verification_status"], "pending")
        profile.refresh_from_db()
        self.assertEqual(profile.county, "Kisumu")
        self.assertEqual(list(profile.specialities.values_list("slug", flat=True)), ["tax-law"])

    def test_lawyer_cannot_self_verify(self):
        profile = make_lawyer(verified=False)
        auth_client(profile.user).patch(reverse("lawyer-me"), {"verification_status": "verified"}, format="json")
        profile.refresh_from_db()
        self.assertEqual(profile.verification_status, "pending")

    def test_verified_lawyer_cannot_change_lsk_number(self):
        profile = make_lawyer(verified=True)
        res = auth_client(profile.user).patch(reverse("lawyer-me"), {"lsk_number": "OTHER"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_rejected_lawyer_correcting_details_returns_to_pending(self):
        profile = make_lawyer(verified=False)
        profile.verification_status = LawyerProfile.Verification.REJECTED
        profile.save()
        auth_client(profile.user).patch(reverse("lawyer-me"), {"lsk_number": "P.105/9999/12"}, format="json")
        profile.refresh_from_db()
        self.assertEqual(profile.verification_status, "pending")

    def test_admission_year_cannot_be_future(self):
        profile = make_lawyer(verified=False)
        res = auth_client(profile.user).patch(reverse("lawyer-me"), {"admission_year": 3000}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_clients_cannot_use_lawyer_profile_endpoint(self):
        res = auth_client(make_client_user()).get(reverse("lawyer-me"))
        self.assertEqual(res.status_code, 403)


class AdminVerificationTests(TestCase):
    def test_admin_action_verifies_and_emails(self):
        from django.contrib.admin.sites import site
        from django.core import mail
        from django.test import RequestFactory

        from apps.accounts.models import User
        from apps.lawyers.admin import LawyerProfileAdmin

        admin_user = User.objects.create_superuser(email="admin@example.com", password="x", first_name="A", last_name="B")
        profile = make_lawyer(verified=False)
        request = RequestFactory().post("/")
        request.user = admin_user
        model_admin = LawyerProfileAdmin(LawyerProfile, site)
        model_admin.message_user = lambda *a, **k: None
        model_admin.mark_verified(request, LawyerProfile.objects.filter(pk=profile.pk))
        profile.refresh_from_db()
        self.assertEqual(profile.verification_status, "verified")
        self.assertEqual(profile.verified_by, admin_user)
        self.assertIsNotNone(profile.verified_at)
        self.assertEqual(len(mail.outbox), 1)
