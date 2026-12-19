"""Rules for folders, uploads and sharing, used by the API views and the chat."""

import hashlib
import logging

from django.conf import settings
from django.core.files import File
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from . import filetypes
from .models import Document, DocumentEvent, DocumentShare, Folder, FolderType

log = logging.getLogger(__name__)

SENT_IN_CHAT = "sent-in-chat"
OTHER = "other"


class QuotaExceeded(Exception):
    pass


def types_for(user):
    return FolderType.objects.filter(is_active=True, audience__in=[FolderType.Audience.ALL, user.role])


def ensure_folders(user):
    """Give the person their own copy of every ready-made folder they don't have yet."""
    have = set(Folder.objects.filter(owner=user, folder_type__isnull=False).values_list("folder_type_id", flat=True))
    missing = [t for t in types_for(user) if t.id not in have]
    if missing:
        Folder.objects.bulk_create(
            [Folder(owner=user, folder_type=t, name=t.name) for t in missing], ignore_conflicts=True
        )


def folder_of_type(user, slug):
    ensure_folders(user)
    folder = Folder.objects.filter(owner=user, folder_type__slug=slug).first()
    if folder is None:  # type switched off: fall back to any ready-made folder, then a custom one
        folder, _ = Folder.objects.get_or_create(owner=user, folder_type=None, parent=None, name="My files")
    return folder


def used_bytes(user):
    return Document.objects.filter(owner=user, deleted_at__isnull=True).aggregate(s=Sum("size_bytes"))["s"] or 0


def client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (forwarded.split(",")[0].strip() or request.META.get("REMOTE_ADDR")) or None


def record(document, actor, action, case=None, request=None):
    DocumentEvent.objects.create(document=document, actor=actor, action=action, case=case, ip_address=client_ip(request))
    # Ids only: no file names or contents in the server log.
    log.info("document %s: %s by user %s", document.pk, action, getattr(actor, "pk", None))


def clean_name(name):
    name = (name or "").replace("/", "_").replace("\\", "_").strip()
    return name[:200] or "Untitled"


def create_document(user, upload, folder, name=None, request=None):
    """Check and store an uploaded file. Raises ValidationError or QuotaExceeded."""
    if upload.size > settings.DOCUMENT_MAX_BYTES:
        mb = settings.DOCUMENT_MAX_BYTES // (1024 * 1024)
        raise ValidationError({"file": [f"Files can be at most {mb} MB."]})
    content_type = filetypes.detect(upload, upload.name or "")
    if content_type is None:
        raise ValidationError({"file": [f"This file type isn't allowed. {filetypes.ALLOWED_HELP}"]})
    if used_bytes(user) + upload.size > settings.DOCUMENT_QUOTA_BYTES:
        raise QuotaExceeded()
    digest = hashlib.sha256()
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)
    document = Document(
        owner=user,
        folder=folder,
        name=clean_name(name or upload.name),
        content_type=content_type,
        size_bytes=upload.size,
        sha256=digest.hexdigest(),
    )
    document.file.save(upload.name or "file", upload, save=False)
    document.save()
    record(document, user, DocumentEvent.Action.UPLOAD, request=request)
    return document


def active_share(document, case):
    return DocumentShare.objects.filter(document=document, case=case, revoked_at__isnull=True).first()


def can_open(user, document):
    """The owner, or the other person on a case the document is shared on."""
    if document.deleted_at is not None:
        return False
    if document.owner_id == user.pk:
        return True
    return DocumentShare.objects.filter(document=document, shared_with=user, revoked_at__isnull=True).exists()


def mark_opened(user, document):
    """The receiver opened a shared file: it is no longer new to them."""
    if document.owner_id != user.pk:
        DocumentShare.objects.filter(
            document=document, shared_with=user, revoked_at__isnull=True, opened_at__isnull=True
        ).update(opened_at=timezone.now())


def save_copy(user, document, folder, request=None):
    """Copy a file someone shared with me into one of my own folders."""
    with document.file.open("rb") as handle:
        upload = File(handle, name=document.name)
        upload.size = document.size_bytes
        copy = create_document(user, upload, folder, name=document.name, request=request)
    mark_opened(user, document)
    return copy


def check_case_for_sharing(user, case):
    if case is None or user.pk not in (case.client_id, case.lawyer_id) or not case.messages_visible:
        raise ValidationError({"case_id": ["You can only share on an active case you are part of."]})


@transaction.atomic
def share(document, case, user, request=None, message=None):
    """Share the document with the other person on the case. Returns (share, created)."""
    check_case_for_sharing(user, case)
    existing = active_share(document, case)
    if existing:
        return existing, False
    item = DocumentShare.objects.create(
        document=document, case=case, shared_with=case.other_party(user), shared_by=user, message=message
    )
    record(document, user, DocumentEvent.Action.SHARE, case=case, request=request)
    return item, True


def revoke(item, user, request=None):
    item.revoked_at = timezone.now()
    item.save(update_fields=["revoked_at"])
    record(item.document, user, DocumentEvent.Action.UNSHARE, case=item.case, request=request)


@transaction.atomic
def soft_delete(document, user, request=None):
    now = timezone.now()
    document.deleted_at = now
    document.save(update_fields=["deleted_at", "updated_at"])
    document.shares.filter(revoked_at__isnull=True).update(revoked_at=now)
    record(document, user, DocumentEvent.Action.DELETE, request=request)


def documents_on_case(case):
    """Every document actively shared on the case, newest first."""
    return (
        Document.objects.filter(shares__case=case, shares__revoked_at__isnull=True, deleted_at__isnull=True)
        .select_related("owner")
        .distinct()
    )


def visible_to(user):
    return Q(owner=user) | Q(shares__shared_with=user, shares__revoked_at__isnull=True)
