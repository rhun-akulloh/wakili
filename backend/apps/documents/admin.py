from django.contrib import admin

from .models import Document, DocumentEvent, FolderType


@admin.register(FolderType)
class FolderTypeAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "audience", "is_system", "is_active", "sort_order"]
    list_editable = ["is_active", "sort_order"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    """Names, sizes and owners only. Admins can't open files; they can delete abusive ones."""

    list_display = ["id", "name", "owner", "content_type", "size_bytes", "created_at", "deleted_at"]
    list_filter = ["content_type"]
    search_fields = ["owner__email"]
    fields = ["owner", "folder", "name", "content_type", "size_bytes", "sha256", "created_at", "deleted_at"]
    readonly_fields = fields

    def has_add_permission(self, request):
        return False


@admin.register(DocumentEvent)
class DocumentEventAdmin(admin.ModelAdmin):
    list_display = ["created_at", "action", "document_id", "actor", "case_id", "ip_address"]
    list_filter = ["action"]
    readonly_fields = ["document", "actor", "action", "case", "ip_address", "created_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
