from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import CaseRequest
from apps.core.testing import auth_client, make_client_user, make_lawyer
from apps.reviews.models import Review


class ReviewRuleTests(TestCase):
    def setUp(self):
        self.client_user = make_client_user()
        self.lawyer = make_lawyer()
        self.case = CaseRequest.objects.create(
            client=self.client_user, lawyer=self.lawyer.user, subject="s", description="d", status="accepted"
        )
        self.c = auth_client(self.client_user)
        self.l = auth_client(self.lawyer.user)
        self.url = reverse("case-reviews", args=[self.case.id])

    def test_cannot_review_before_completion(self):
        for status in ("pending", "accepted", "declined", "cancelled"):
            self.case.status = status
            self.case.save()
            self.assertEqual(self.c.post(self.url, {"rating": 5}, format="json").status_code, 400, status)
        self.assertEqual(Review.objects.count(), 0)

    def test_both_sides_review_after_completion(self):
        self.case.complete()
        res = self.c.post(self.url, {"rating": 5, "comment": "Excellent"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["reviewee"], self.lawyer.user.id)
        res = self.l.post(self.url, {"rating": 4, "comment": "Clear instructions"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["reviewee"], self.client_user.id)

    def test_one_review_per_side_per_case(self):
        self.case.complete()
        self.c.post(self.url, {"rating": 5}, format="json")
        res = self.c.post(self.url, {"rating": 1}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Review.objects.filter(reviewer=self.client_user).count(), 1)

    def test_outsider_cannot_review(self):
        self.case.complete()
        outsider = auth_client(make_client_user("x@example.com"))
        self.assertEqual(outsider.post(self.url, {"rating": 1}, format="json").status_code, 404)

    def test_rating_must_be_1_to_5(self):
        self.case.complete()
        for bad in (0, 6):
            self.assertEqual(self.c.post(self.url, {"rating": bad}, format="json").status_code, 400)

    def test_cannot_choose_reviewee(self):
        self.case.complete()
        other = make_lawyer("other@example.com")
        res = self.c.post(self.url, {"rating": 1, "reviewee": other.user.id}, format="json")
        self.assertEqual(res.data["reviewee"], self.lawyer.user.id)

    def test_rating_appears_on_lawyer_profile(self):
        self.case.complete()
        self.c.post(self.url, {"rating": 3}, format="json")
        second = CaseRequest.objects.create(
            client=make_client_user("z@example.com"), lawyer=self.lawyer.user, subject="s", description="d",
            status="completed",
        )
        auth_client(second.client).post(reverse("case-reviews", args=[second.id]), {"rating": 5}, format="json")
        profile = self.c.get(reverse("lawyer-detail", args=[self.lawyer.id])).data
        self.assertEqual(profile["average_rating"], 4.0)
        self.assertEqual(profile["review_count"], 2)

    def test_my_reviews(self):
        self.case.complete()
        self.c.post(self.url, {"rating": 5}, format="json")
        self.assertEqual(len(self.c.get(reverse("my-reviews"), {"direction": "written"}).data["results"]), 1)
        self.assertEqual(len(self.l.get(reverse("my-reviews"), {"direction": "received"}).data["results"]), 1)
        self.assertEqual(len(self.l.get(reverse("my-reviews"), {"direction": "written"}).data["results"]), 0)
        self.assertEqual(len(self.l.get(reverse("my-reviews")).data["results"]), 1)
