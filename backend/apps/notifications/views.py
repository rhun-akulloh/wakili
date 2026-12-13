import asyncio
import json
import time

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.http import require_GET
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from apps.messaging.views import _get_token

from . import service
from .models import Notification
from .serializers import MarkReadSerializer, notification_payload

LIST_LIMIT = 30


class NotificationListView(APIView):
    """Your latest notifications and how many are unread."""

    def get(self, request):
        items = Notification.objects.filter(recipient=request.user).select_related("actor")[:LIST_LIMIT]
        return Response(
            {
                "unread_count": service.unread_count(request.user.pk),
                "results": [notification_payload(n) for n in items],
            }
        )


class MarkNotificationsReadView(APIView):
    """Mark notifications read: send `ids`, or `case` for one case, or nothing for all."""

    def post(self, request):
        serializer = MarkReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        marked = service.mark_read(request.user, ids=data.get("ids"), case_id=data.get("case"))
        return Response({"marked_read": marked, "unread_count": service.unread_count(request.user.pk)})


# --- Server-sent events --------------------------------------------------------
#
# One stream per signed-in user. Sends `notification` events for new rows and an
# `unread` event whenever the unread count changes (including reads in another tab).


@sync_to_async
def _user_for(raw_token):
    try:
        token = AccessToken(raw_token)
    except TokenError:
        return None
    return get_user_model().objects.filter(pk=token.get("user_id"), is_active=True).first()


@sync_to_async
def _latest_id(user_id):
    return Notification.objects.filter(recipient_id=user_id).values_list("id", flat=True).first() or 0


@sync_to_async
def _poll(user_id, last_id):
    new = list(
        Notification.objects.filter(recipient_id=user_id, id__gt=last_id).select_related("actor").order_by("id")[:50]
    )
    return [notification_payload(n) for n in new], service.unread_count(user_id)


async def _event_stream(user_id, last_id):
    poll = settings.SSE_POLL_INTERVAL_SECONDS
    heartbeat = settings.SSE_HEARTBEAT_SECONDS
    deadline = time.monotonic() + settings.SSE_MAX_STREAM_SECONDS
    last_beat = time.monotonic()
    last_count = None
    yield f"retry: {int(poll * 1000)}\n\n"
    while True:
        payloads, count = await _poll(user_id, last_id)
        for payload in payloads:
            last_id = payload["id"]
            yield f"id: {last_id}\nevent: notification\ndata: {json.dumps(payload)}\n\n"
        if count != last_count:
            last_count = count
            yield f"event: unread\ndata: {json.dumps({'unread_count': count})}\n\n"
        now = time.monotonic()
        if now >= deadline:
            break
        if now - last_beat >= heartbeat:
            yield ": keep-alive\n\n"
            last_beat = now
        await asyncio.sleep(poll)


@require_GET
async def notification_stream(request):
    raw_token = _get_token(request)
    if not raw_token:
        return JsonResponse({"detail": "Authentication credentials were not provided."}, status=401)
    user = await _user_for(raw_token)
    if user is None:
        return JsonResponse({"detail": "Invalid or expired token."}, status=401)

    last_id = request.headers.get("Last-Event-ID") or request.GET.get("after")
    if last_id is None:
        last_id = await _latest_id(user.pk)  # a fresh page already loaded the list
    try:
        last_id = int(last_id)
    except ValueError:
        return HttpResponse(status=400)

    response = StreamingHttpResponse(_event_stream(user.pk, last_id), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
