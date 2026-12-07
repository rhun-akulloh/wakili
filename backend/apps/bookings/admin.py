from django.contrib import admin

from .models import CaseRequest


@admin.register(CaseRequest)
class CaseRequestAdmin(admin.ModelAdmin):
    list_display = ["id", "subject", "client", "lawyer", "status", "created_at"]
    list_filter = ["status"]
    search_fields = ["subject", "client__email", "lawyer__email"]
    raw_id_fields = ["client", "lawyer"]
