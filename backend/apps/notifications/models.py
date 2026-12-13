from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Kind(models.TextChoices):
        REQUEST = "request", "New request"
        ACCEPTED = "accepted", "Request accepted"
        DECLINED = "declined", "Request declined"
        CANCELLED = "cancelled", "Request cancelled"
        COMPLETED = "completed", "Case completed"
        MESSAGE = "message", "New message"
        REVIEW = "review", "New review"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    case = models.ForeignKey(
        "bookings.CaseRequest", null=True, blank=True, on_delete=models.CASCADE, related_name="notifications"
    )
    message = models.ForeignKey(
        "messaging.Message", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="The message to open when this is clicked.",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    title = models.CharField(max_length=200)
    preview = models.CharField(max_length=200, blank=True)
    count = models.PositiveIntegerField(default=1, help_text="Unread messages folded into this one.")
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["recipient", "id"]),
            models.Index(fields=["recipient", "read_at"]),
        ]

    def __str__(self):
        return f"{self.kind} for {self.recipient_id}"
