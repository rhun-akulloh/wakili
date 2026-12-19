"""Create notifications for case and message events."""

from django.db import transaction
from django.utils import timezone

from .models import Notification

PREVIEW_LENGTH = 140


def _short(text):
    text = " ".join((text or "").split())
    return text if len(text) <= PREVIEW_LENGTH else text[: PREVIEW_LENGTH - 1].rstrip() + "…"


def notify(recipient, kind, *, actor=None, case=None, message=None, title, preview="", count=1):
    return Notification.objects.create(
        recipient=recipient,
        actor=actor,
        case=case,
        message=message,
        kind=kind,
        title=title,
        preview=_short(preview),
        count=count,
    )


def case_event(case, kind, actor):
    """A booking changed state: tell the other person on the case."""
    name = actor.full_name or "Someone"
    titles = {
        Notification.Kind.REQUEST: f"{name} sent you a request",
        Notification.Kind.ACCEPTED: f"{name} accepted your request",
        Notification.Kind.DECLINED: f"{name} declined your request",
        Notification.Kind.CANCELLED: f"{name} cancelled their request",
        Notification.Kind.COMPLETED: f"{name} marked your case complete",
    }
    preview = case.subject
    if kind == Notification.Kind.DECLINED and case.decline_reason:
        preview = case.decline_reason
    return notify(case.other_party(actor), kind, actor=actor, case=case, title=titles[kind], preview=preview)


def message_event(message):
    """A new message: one unread notification per case, carrying the latest text and a count."""
    case = message.case
    recipient = case.other_party(message.sender)
    with transaction.atomic():
        old = (
            Notification.objects.select_for_update()
            .filter(recipient=recipient, case=case, kind=Notification.Kind.MESSAGE, read_at__isnull=True)
            .first()
        )
        count, first = 1, message
        if old:
            first = old.message or message  # open at the first unread message
            count = old.count + 1
            old.delete()  # replaced by a new row, so open streams see a new id
        name = message.sender.full_name or "Someone"
        n = notify(
            recipient,
            Notification.Kind.MESSAGE,
            actor=message.sender,
            case=case,
            message=first,
            count=count,
            title=f"{name} sent you a message" if count == 1 else f"{name} sent you {count} messages",
            preview=message.body or (f"Sent a file: {message.document.name}" if message.document_id else ""),
        )
    return n


def review_event(review):
    name = review.reviewer.full_name or "Someone"
    return notify(
        review.reviewee,
        Notification.Kind.REVIEW,
        actor=review.reviewer,
        case=review.case,
        title=f"{name} left you a {review.rating}-star review",
        preview=review.comment,
    )


def mark_read(user, *, ids=None, case_id=None, kind=None):
    qs = Notification.objects.filter(recipient=user, read_at__isnull=True)
    if ids is not None:
        qs = qs.filter(id__in=ids)
    if case_id is not None:
        qs = qs.filter(case_id=case_id)
    if kind is not None:
        qs = qs.filter(kind=kind)
    return qs.update(read_at=timezone.now())


def unread_count(user_id):
    return Notification.objects.filter(recipient_id=user_id, read_at__isnull=True).count()
