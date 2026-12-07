from django.contrib import admin

from .models import Message


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["id", "case", "sender", "created_at", "read_at"]
    search_fields = ["sender__email"]
    raw_id_fields = ["case", "sender"]
