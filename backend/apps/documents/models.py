from django.conf import settings
from django.db import models
from django.db.models import Q

from .storage import document_path, private_storage


class FolderType(models.Model):
    """A ready-made folder everyone gets their own copy of. Managed by admins only."""

    class Audience(models.TextChoices):
        ALL = "all", "Everyone"
        CLIENT = "client", "Clients"
        LAWYER = "lawyer", "Advocates"

    slug = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    icon = models.CharField(max_length=30, blank=True)
    audience = models.CharField(max_length=10, choices=Audience.choices, default=Audience.ALL)
    is_system = models.BooleanField(default=False, help_text="Can be renamed but not removed (e.g. Sent in chat).")
    sort_order = models.PositiveIntegerField(default=100)
    is_active = models.BooleanField(default=True, help_text="Off: nobody gets new copies; existing ones stay.")

    class Meta:
        db_table = "document_folder_types"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.name


class Folder(models.Model):
    """A person's folder: their copy of a folder type, or a custom folder they made."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="document_folders")
    folder_type = models.ForeignKey(FolderType, null=True, blank=True, on_delete=models.PROTECT, related_name="copies")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    name = models.CharField(max_length=120)
    case = models.ForeignKey("bookings.CaseRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    hidden_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "document_folders"
        ordering = ["folder_type__sort_order", "name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "folder_type"], condition=Q(folder_type__isnull=False), name="one_copy_per_folder_type"
            )
        ]

    def __str__(self):
        return self.name

    @property
    def is_custom(self):
        return self.folder_type_id is None


class Document(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    folder = models.ForeignKey(Folder, on_delete=models.PROTECT, related_name="documents")
    name = models.CharField(max_length=200)
    file = models.FileField(storage=private_storage, upload_to=document_path, max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.BigIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "documents"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["owner", "deleted_at"]), models.Index(fields=["folder", "deleted_at"])]

    def __str__(self):
        return self.name


class DocumentShare(models.Model):
    """The other person on a case may open the document while the share is active."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="shares")
    case = models.ForeignKey("bookings.CaseRequest", on_delete=models.CASCADE, related_name="document_shares")
    shared_with = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    shared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    message = models.ForeignKey("messaging.Message", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    opened_at = models.DateTimeField(null=True, blank=True)  # first time the receiver opened it
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "document_shares"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "case", "shared_with"], condition=Q(revoked_at__isnull=True), name="one_active_share"
            )
        ]


class DocumentEvent(models.Model):
    """Audit trail of every action on a document. Never edited."""

    class Action(models.TextChoices):
        UPLOAD = "upload"
        DOWNLOAD = "download"
        SHARE = "share"
        UNSHARE = "unshare"
        RENAME = "rename"
        MOVE = "move"
        DELETE = "delete"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=10, choices=Action.choices)
    case = models.ForeignKey("bookings.CaseRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "document_events"
        ordering = ["-created_at"]
