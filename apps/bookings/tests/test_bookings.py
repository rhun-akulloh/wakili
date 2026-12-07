from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import CaseRequest
from apps.core.testing import auth_client, make_client_user, make_lawyer


class BookingTests(TestCase):
    def setUp(self):
        self.client_user = make_client_user()
        self.lawyer = make_lawyer()
        self.c = auth_client(self.client_user)
        self.l = auth_client(self.lawyer.user)

    def create_request(self, api=None, profile=None):
        return (api or self.c).post(
            reverse("case-list"),
            {"lawyer_profile_id": (profile or self.lawyer).id, "subject": "Land dispute", "description": "Details"},
            format="json",
        )

    def test_client_creates_request(self):
        res = self.create_request()
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["status"], "pending")
        self.assertEqual(res.data["lawyer"]["id"], self.lawyer.user.id)
        self.assertFalse(res.data["messaging_open"])

    def test_lawyer_cannot_create_request(self):
        other = make_lawyer("other@example.com")
        self.assertEqual(self.create_request(api=self.l, profile=other).status_code, 403)

    def test_cannot_request_unverified_lawyer(self):
        pending = make_lawyer("p@example.com", verified=False)
        self.assertEqual(self.create_request(profile=pending).status_code, 400)

    def test_only_one_pending_request_per_lawyer(self):
        self.create_request()
        self.assertEqual(self.create_request().status_code, 400)

    def test_anonymous_cannot_create(self):
        from rest_framework.test import APIClient

        self.assertEqual(self.create_request(api=APIClient()).status_code, 401)

    def test_lawyer_accepts(self):
        case_id = self.create_request().data["id"]
        res = self.l.post(reverse("case-accept", args=[case_id]))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "accepted")
        self.assertTrue(res.data["messaging_open"])

    def test_client_cannot_accept_own_request(self):
        case_id = self.create_request().data["id"]
        self.assertEqual(self.c.post(reverse("case-accept", args=[case_id])).status_code, 403)

    def test_lawyer_declines_with_reason(self):
        case_id = self.create_request().data["id"]
        res = self.l.post(reverse("case-decline", args=[case_id]), {"reason": "Conflict of interest"}, format="json")
        self.assertEqual(res.data["status"], "declined")
        self.assertEqual(res.data["decline_reason"], "Conflict of interest")
        # Cannot accept after declining.
        self.assertEqual(self.l.post(reverse("case-accept", args=[case_id])).status_code, 400)

    def test_client_cancels_pending(self):
        case_id = self.create_request().data["id"]
        self.assertEqual(self.l.post(reverse("case-cancel", args=[case_id])).status_code, 403)
        res = self.c.post(reverse("case-cancel", args=[case_id]))
        self.assertEqual(res.data["status"], "cancelled")

    def test_complete_only_by_lawyer_after_accept(self):
        case_id = self.create_request().data["id"]
        self.assertEqual(self.l.post(reverse("case-complete", args=[case_id])).status_code, 400)
        self.l.post(reverse("case-accept", args=[case_id]))
        self.assertEqual(self.c.post(reverse("case-complete", args=[case_id])).status_code, 403)
        res = self.l.post(reverse("case-complete", args=[case_id]))
        self.assertEqual(res.data["status"], "completed")
        self.assertIsNotNone(res.data["completed_at"])

    def test_status_note_only_by_lawyer_on_active_case(self):
        case_id = self.create_request().data["id"]
        self.assertEqual(self.l.patch(reverse("case-detail", args=[case_id]), {"status_note": "x"}, format="json").status_code, 400)
        self.l.post(reverse("case-accept", args=[case_id]))
        self.assertEqual(self.c.patch(reverse("case-detail", args=[case_id]), {"status_note": "x"}, format="json").status_code, 403)
        res = self.l.patch(reverse("case-detail", args=[case_id]), {"status_note": "Filed in court"}, format="json")
        self.assertEqual(res.data["status_note"], "Filed in court")

    def test_case_details_visible_only_to_participants(self):
        case_id = self.create_request().data["id"]
        outsider = auth_client(make_client_user("x@example.com"))
        other_lawyer = auth_client(make_lawyer("y@example.com").user)
        self.assertEqual(outsider.get(reverse("case-detail", args=[case_id])).status_code, 404)
        self.assertEqual(other_lawyer.get(reverse("case-detail", args=[case_id])).status_code, 404)
        self.assertEqual(outsider.post(reverse("case-accept", args=[case_id])).status_code, 404)
        self.assertEqual(self.c.get(reverse("case-detail", args=[case_id])).status_code, 200)
        self.assertEqual(self.l.get(reverse("case-detail", args=[case_id])).status_code, 200)
        self.assertEqual(outsider.get(reverse("case-list")).data["results"], [])

    def test_list_filters_by_status_and_role(self):
        self.create_request()
        res = self.l.get(reverse("case-list"), {"status": "pending", "role": "lawyer"})
        self.assertEqual(len(res.data["results"]), 1)
        res = self.l.get(reverse("case-list"), {"role": "client"})
        self.assertEqual(len(res.data["results"]), 0)

    def test_lawyer_sees_client_rating_but_client_does_not(self):
        case_id = self.create_request().data["id"]
        self.assertIsNotNone(self.l.get(reverse("case-detail", args=[case_id])).data["client_rating"])
        self.assertIsNone(self.c.get(reverse("case-detail", args=[case_id])).data["client_rating"])

    def test_unverified_lawyer_cannot_accept(self):
        case_id = self.create_request().data["id"]
        self.lawyer.verification_status = "rejected"
        self.lawyer.save()
        self.assertEqual(self.l.post(reverse("case-accept", args=[case_id])).status_code, 403)
        self.assertEqual(CaseRequest.objects.get(pk=case_id).status, "pending")
