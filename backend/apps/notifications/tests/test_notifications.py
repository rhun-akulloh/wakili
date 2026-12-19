import json

from asgiref.sync import sync_to_async
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework_simplejwt.tokens import AccessToken

from apps.bookings.models import CaseRequest
from apps.core.testing import auth_client, make_client_user, make_lawyer
from apps.notifications.models import Notification


class NotificationEventTests(TestCase):
    def setUp(self):
        self.client_user = make_client_user()
        self.lawyer = make_lawyer()
        self.c = auth_client(self.client_user)
        self.l = auth_client(self.lawyer.user)

    def request_case(self):
        res = self.c.post(
            reverse("case-list"),
            {"lawyer_profile_id": self.lawyer.id, "subject": "Land dispute", "description": "d"},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        return res.data["id"]

    def feed(self, client):
        return client.get(reverse("notifications")).data

    def test_case_lifecycle_notifies_the_other_person(self):
        case_id = self.request_case()
        feed = self.feed(self.l)
        self.assertEqual(feed["unread_count"], 1)
        n = feed["results"][0]
        self.assertEqual((n["kind"], n["case"], n["preview"]), ("request", case_id, "Land dispute"))
        self.assertEqual(n["actor"]["first_name"], "Wanjiru")
        self.assertEqual(self.feed(self.c)["unread_count"], 0)

        self.l.post(reverse("case-accept", args=[case_id]))
        self.assertEqual(self.feed(self.c)["results"][0]["kind"], "accepted")
        self.l.post(reverse("case-complete", args=[case_id]))
        self.assertEqual(self.feed(self.c)["results"][0]["kind"], "completed")

        self.c.post(reverse("case-reviews", args=[case_id]), {"rating": 5, "comment": "Great"}, format="json")
        self.assertEqual(self.feed(self.l)["results"][0]["kind"], "review")

    def test_decline_and_cancel(self):
        case_id = self.request_case()
        self.l.post(reverse("case-decline", args=[case_id]), {"reason": "Conflict of interest"}, format="json")
        n = self.feed(self.c)["results"][0]
        self.assertEqual((n["kind"], n["preview"]), ("declined", "Conflict of interest"))

        case_id = self.request_case()
        self.c.post(reverse("case-cancel", args=[case_id]))
        self.assertEqual(self.feed(self.l)["results"][0]["kind"], "cancelled")

    def test_messages_fold_into_one_notification_that_links_to_the_first(self):
        case_id = self.request_case()
        self.l.post(reverse("case-accept", args=[case_id]))
        url = reverse("case-messages", args=[case_id])
        first = self.c.post(url, {"body": "Hello"}, format="json").data
        self.c.post(url, {"body": "Are you there?"}, format="json")

        msgs = Notification.objects.filter(recipient=self.lawyer.user, kind="message")
        self.assertEqual(msgs.count(), 1)
        n = self.feed(self.l)["results"][0]
        self.assertEqual((n["count"], n["preview"], n["message"]), (2, "Are you there?", first["id"]))
        self.assertIn("2 messages", n["title"])

        # Reading the chat clears the message notification.
        self.l.post(reverse("case-messages-read", args=[case_id]))
        self.assertIsNotNone(msgs.get().read_at)
        # The next message starts a fresh notification.
        third = self.c.post(url, {"body": "Thanks"}, format="json").data
        self.assertEqual(self.feed(self.l)["results"][0]["message"], third["id"])

    def test_unread_messages_on_cases(self):
        case_id = self.request_case()
        self.l.post(reverse("case-accept", args=[case_id]))
        url = reverse("case-messages", args=[case_id])
        self.c.post(url, {"body": "One"}, format="json")
        self.c.post(url, {"body": "Two"}, format="json")
        self.assertEqual(self.l.get(reverse("case-list")).data["results"][0]["unread_messages"], 2)
        self.assertEqual(self.c.get(reverse("case-list")).data["results"][0]["unread_messages"], 0)
        self.assertEqual(self.l.get(reverse("case-detail", args=[case_id])).data["unread_messages"], 2)

    def test_mark_read(self):
        a = self.request_case()
        self.c.post(reverse("case-cancel", args=[a]))
        self.request_case()
        ids = [n["id"] for n in self.feed(self.l)["results"]]
        self.assertEqual(len(ids), 3)
        res = self.l.post(reverse("notifications-read"), {"ids": ids[1:2]}, format="json")
        self.assertEqual((res.data["marked_read"], res.data["unread_count"]), (1, 2))
        res = self.l.post(reverse("notifications-read"), {"case": a}, format="json")
        self.assertEqual(res.data["unread_count"], 1)
        res = self.l.post(reverse("notifications-read"), {}, format="json")
        self.assertEqual(res.data["unread_count"], 0)

    def test_others_cannot_mark_yours(self):
        self.request_case()
        n = self.feed(self.l)["results"][0]
        self.c.post(reverse("notifications-read"), {"ids": [n["id"]]}, format="json")
        self.assertEqual(self.feed(self.l)["unread_count"], 1)

    def test_requires_login(self):
        from rest_framework.test import APIClient

        self.assertEqual(APIClient().get(reverse("notifications")).status_code, 401)


@override_settings(SSE_MAX_STREAM_SECONDS=0, SSE_POLL_INTERVAL_SECONDS=0)
class NotificationStreamTests(TransactionTestCase):
    # Streams read through their own pooled connection on Postgres, so test data must be committed.
    serialized_rollback = True

    def setUp(self):
        self.client_user = make_client_user()
        self.lawyer = make_lawyer()
        self.case = CaseRequest.objects.create(client=self.client_user, lawyer=self.lawyer.user, subject="s", description="d")
        self.n1 = Notification.objects.create(recipient=self.lawyer.user, case=self.case, kind="request", title="one")
        self.n2 = Notification.objects.create(recipient=self.lawyer.user, case=self.case, kind="request", title="two")
        self.url = reverse("notifications-stream")

    async def events(self, response):
        body = "".join([(c.decode() if isinstance(c, bytes) else c) async for c in response.streaming_content])
        out = []
        for block in body.split("\n\n"):
            lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
            if "event" in lines:
                out.append((lines["event"], json.loads(lines["data"])))
        return out

    async def token(self, user):
        return str(await sync_to_async(AccessToken.for_user)(user))

    async def test_fresh_stream_sends_only_the_count(self):
        response = await self.async_client.get(self.url, {"token": await self.token(self.lawyer.user)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/event-stream")
        self.assertEqual(await self.events(response), [("unread", {"unread_count": 2})])

    async def test_stream_sends_new_notifications(self):
        response = await self.async_client.get(
            self.url, {"after": self.n1.id}, headers={"Authorization": f"Bearer {await self.token(self.lawyer.user)}"}
        )
        events = await self.events(response)
        self.assertEqual([e for e, _ in events], ["notification", "unread"])
        self.assertEqual(events[0][1]["title"], "two")

    async def test_stream_is_per_user(self):
        response = await self.async_client.get(self.url, {"token": await self.token(self.client_user), "after": 0})
        self.assertEqual(await self.events(response), [("unread", {"unread_count": 0})])

    async def test_stream_requires_token(self):
        self.assertEqual((await self.async_client.get(self.url)).status_code, 401)
        self.assertEqual((await self.async_client.get(self.url, {"token": "bad"})).status_code, 401)
