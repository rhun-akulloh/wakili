import json

from asgiref.sync import sync_to_async
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework_simplejwt.tokens import AccessToken

from apps.bookings.models import CaseRequest
from apps.core.testing import auth_client, make_client_user, make_lawyer
from apps.messaging.models import Message


class MessagingTests(TestCase):
    def setUp(self):
        self.client_user = make_client_user()
        self.lawyer = make_lawyer()
        self.case = CaseRequest.objects.create(
            client=self.client_user, lawyer=self.lawyer.user, subject="s", description="d"
        )
        self.c = auth_client(self.client_user)
        self.l = auth_client(self.lawyer.user)
        self.url = reverse("case-messages", args=[self.case.id])

    def test_no_messaging_before_acceptance(self):
        self.assertEqual(self.c.post(self.url, {"body": "Hello"}, format="json").status_code, 403)
        self.assertEqual(self.c.get(self.url).status_code, 403)

    def test_messaging_after_acceptance(self):
        self.case.accept()
        res = self.c.post(self.url, {"body": "Hello"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["sender"], self.client_user.id)
        self.l.post(self.url, {"body": "Hi, how can I help?"}, format="json")
        msgs = self.l.get(self.url).data
        self.assertEqual([m["body"] for m in msgs], ["Hello", "Hi, how can I help?"])
        newer = self.c.get(self.url, {"after": msgs[0]["id"]}).data
        self.assertEqual(len(newer), 1)

    def test_empty_message_rejected(self):
        self.case.accept()
        self.assertEqual(self.c.post(self.url, {"body": "   "}, format="json").status_code, 400)

    def test_outsider_cannot_read_or_send(self):
        self.case.accept()
        outsider = auth_client(make_client_user("x@example.com"))
        self.assertEqual(outsider.get(self.url).status_code, 404)
        self.assertEqual(outsider.post(self.url, {"body": "hi"}, format="json").status_code, 404)

    def test_completed_case_is_read_only(self):
        self.case.accept()
        self.c.post(self.url, {"body": "Hello"}, format="json")
        self.case.complete()
        self.assertEqual(self.c.get(self.url).status_code, 200)
        self.assertEqual(self.c.post(self.url, {"body": "Again"}, format="json").status_code, 403)

    def test_declined_case_has_no_messaging(self):
        self.case.decline()
        self.assertEqual(self.c.post(self.url, {"body": "Hello"}, format="json").status_code, 403)

    def test_mark_read(self):
        self.case.accept()
        self.c.post(self.url, {"body": "Hello"}, format="json")
        res = self.l.post(reverse("case-messages-read", args=[self.case.id]))
        self.assertEqual(res.data["marked_read"], 1)
        self.assertIsNotNone(Message.objects.get().read_at)
        # Your own messages are not marked by you.
        self.assertEqual(self.c.post(reverse("case-messages-read", args=[self.case.id])).data["marked_read"], 0)


@override_settings(SSE_MAX_STREAM_SECONDS=0, SSE_POLL_INTERVAL_SECONDS=0)
class MessageStreamTests(TransactionTestCase):
    # Streams read through their own pooled connection on Postgres, so test data must be committed.
    serialized_rollback = True

    def setUp(self):
        self.client_user = make_client_user()
        self.lawyer = make_lawyer()
        self.case = CaseRequest.objects.create(
            client=self.client_user, lawyer=self.lawyer.user, subject="s", description="d", status="accepted"
        )
        self.url = reverse("case-messages-stream", args=[self.case.id])
        self.m1 = Message.objects.create(case=self.case, sender=self.client_user, body="first")
        self.m2 = Message.objects.create(case=self.case, sender=self.lawyer.user, body="second")

    async def read_stream(self, response):
        chunks = []
        async for chunk in response.streaming_content:
            chunks.append(chunk.decode() if isinstance(chunk, bytes) else chunk)
        return "".join(chunks)

    async def test_stream_sends_messages_as_events(self):
        token = str(await sync_to_async(AccessToken.for_user)(self.client_user))
        response = await self.async_client.get(self.url, {"token": token})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/event-stream")
        body = await self.read_stream(response)
        events = [json.loads(line[len("data: "):]) for line in body.splitlines() if line.startswith("data: ")]
        self.assertEqual([e["body"] for e in events], ["first", "second"])
        self.assertIn(f"id: {self.m2.id}", body)

    async def test_stream_resumes_from_last_event_id(self):
        token = str(await sync_to_async(AccessToken.for_user)(self.lawyer.user))
        response = await self.async_client.get(
            self.url, headers={"Authorization": f"Bearer {token}", "Last-Event-ID": str(self.m1.id)}
        )
        body = await self.read_stream(response)
        self.assertNotIn('"first"', body)
        self.assertIn('"second"', body)

    async def test_stream_requires_token(self):
        response = await self.async_client.get(self.url)
        self.assertEqual(response.status_code, 401)
        response = await self.async_client.get(self.url, {"token": "garbage"})
        self.assertEqual(response.status_code, 401)

    async def test_stream_hidden_from_outsiders(self):
        outsider = await sync_to_async(make_client_user)("x@example.com")
        token = str(await sync_to_async(AccessToken.for_user)(outsider))
        response = await self.async_client.get(self.url, {"token": token})
        self.assertEqual(response.status_code, 404)

    async def test_stream_closed_before_acceptance(self):
        await CaseRequest.objects.filter(pk=self.case.pk).aupdate(status="pending")
        token = str(await sync_to_async(AccessToken.for_user)(self.client_user))
        response = await self.async_client.get(self.url, {"token": token})
        self.assertEqual(response.status_code, 403)
