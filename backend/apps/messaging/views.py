import asyncio
import json
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from apps.bookings.models import CaseRequest
from apps.bookings.views import get_case_for_participant
from apps.core.db import stream_query
from apps.documents import services as documents
from apps.documents.models import Document
from apps.notifications import service as notifications
from apps.notifications.models import Notification

from .models import Message
from .serializers import MessageSerializer, message_payload


def post_file_message(case, sender, document, body="", request=None):
    """Send a stored document on a case as a chat message, sharing it with the other person."""
    with transaction.atomic():
        message = Message.objects.create(case=case, sender=sender, body=(body or "").strip()[:5000], document=document)
        share, created = documents.share(document, case, sender, request=request, message=message)
    notifications.message_event(message)
    return message


class CaseMessageListCreateView(generics.ListCreateAPIView):
    """GET: messages on a case (?after=<message id> for only newer ones).

    POST: send a message. Text as JSON, or a file: multipart `file` (a new upload, saved in
    the sender's "Sent in chat" folder) or JSON `document_id` (one of the sender's files).
    """

    serializer_class = MessageSerializer
    pagination_class = None
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_case(self):
        if not hasattr(self, "_case"):
            self._case = get_case_for_participant(self.request.user, self.kwargs["case_pk"])
        return self._case

    def get_queryset(self):
        case = self.get_case()
        if not case.messages_visible:
            raise PermissionDenied("Messages are available once the lawyer accepts the request.")
        qs = case.messages.select_related("document")
        after = self.request.query_params.get("after")
        if after:
            try:
                qs = qs.filter(id__gt=int(after))
            except ValueError:
                raise ValidationError({"after": "Must be a message id."})
        return qs[:500]

    def perform_create(self, serializer):
        case = self.get_case()
        if not case.messaging_open:
            raise PermissionDenied("You can only send messages on an accepted, active case.")
        user = self.request.user
        upload = self.request.FILES.get("file")
        document_id = serializer.validated_data.pop("document_id", None)
        if upload is not None:
            folder = documents.folder_of_type(user, documents.SENT_IN_CHAT)
            try:
                document = documents.create_document(user, upload, folder, request=self.request)
            except documents.QuotaExceeded:
                raise ValidationError({"file": ["Your storage is full. Delete some files first."]})
        elif document_id:
            document = get_object_or_404(Document, pk=document_id, owner=user, deleted_at__isnull=True)
        else:
            message = serializer.save(case=case, sender=user)
            notifications.message_event(message)
            return
        serializer.instance = post_file_message(case, user, document, serializer.validated_data.get("body", ""), self.request)


class MarkMessagesReadView(APIView):
    """Mark every message from the other party on this case as read."""

    def post(self, request, case_pk):
        case = get_case_for_participant(request.user, case_pk)
        updated = (
            case.messages.filter(read_at__isnull=True)
            .exclude(sender=request.user)
            .update(read_at=timezone.now())
        )
        notifications.mark_read(request.user, case_id=case.pk, kind=Notification.Kind.MESSAGE)
        return Response({"marked_read": updated}, status=status.HTTP_200_OK)


# --- Server-sent events --------------------------------------------------------
#
# Browsers' EventSource cannot set an Authorization header, so the stream accepts
# the JWT access token as a `?token=` query parameter (or the usual header).
# The stream polls the messages table and closes after SSE_MAX_STREAM_SECONDS;
# EventSource reconnects automatically and sends Last-Event-ID so nothing is missed.


def _get_token(request):
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header[len("Bearer ") :]
    return request.GET.get("token")


@stream_query
def _authorize(raw_token, case_pk):
    """Return (case, user) if the token is valid and its user is on the case."""
    try:
        token = AccessToken(raw_token)
    except TokenError:
        return None, None
    User = get_user_model()
    user = User.objects.filter(pk=token.get("user_id"), is_active=True).first()
    if user is None:
        return None, None
    case = CaseRequest.objects.filter(Q(client=user) | Q(lawyer=user), pk=case_pk).first()
    return case, user


@stream_query
def _fetch_new(case_id, last_id):
    return [message_payload(m) for m in Message.objects.filter(case_id=case_id, id__gt=last_id).select_related("document").order_by("id")[:100]]


@stream_query
def _case_status(case_id):
    return CaseRequest.objects.filter(pk=case_id).values_list("status", flat=True).first()


def _format_event(payload):
    return f"id: {payload['id']}\nevent: message\ndata: {json.dumps(payload)}\n\n"


async def _event_stream(case_id, last_id):
    poll = settings.SSE_POLL_INTERVAL_SECONDS
    heartbeat = settings.SSE_HEARTBEAT_SECONDS
    deadline = time.monotonic() + settings.SSE_MAX_STREAM_SECONDS
    last_beat = time.monotonic()
    yield f"retry: {int(poll * 1000)}\n\n"
    while True:
        for payload in await _fetch_new(case_id, last_id):
            last_id = payload["id"]
            yield _format_event(payload)
        now = time.monotonic()
        if now >= deadline:
            break
        if now - last_beat >= heartbeat:
            yield ": keep-alive\n\n"
            last_beat = now
        await asyncio.sleep(poll)


@require_GET
async def message_stream(request, case_pk):
    raw_token = _get_token(request)
    if not raw_token:
        return JsonResponse({"detail": "Authentication credentials were not provided."}, status=401)
    case, user = await _authorize(raw_token, case_pk)
    if user is None:
        return JsonResponse({"detail": "Invalid or expired token."}, status=401)
    if case is None:
        return JsonResponse({"detail": "Not found."}, status=404)
    if not case.messages_visible:
        return JsonResponse({"detail": "Messages are available once the lawyer accepts the request."}, status=403)

    last_id = request.headers.get("Last-Event-ID") or request.GET.get("after") or 0
    try:
        last_id = int(last_id)
    except ValueError:
        return HttpResponse(status=400)

    response = StreamingHttpResponse(_event_stream(case.pk, last_id), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"  # stop nginx from buffering the stream
    return response
