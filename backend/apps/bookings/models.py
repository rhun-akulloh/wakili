from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class CaseRequest(models.Model):
    """A client's request to a lawyer. Once accepted it becomes an active case.

    Status flow:
        pending -> accepted -> completed
        pending -> declined
        pending -> cancelled (by the client)
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted (active case)"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="case_requests_made")
    lawyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="case_requests_received"
    )
    subject = models.CharField(max_length=200)
    description = models.TextField()
    legal_field = models.ForeignKey(
        "lawyers.LegalField", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    status_note = models.TextField(
        blank=True, help_text="Progress note from the lawyer, visible only to the client and lawyer."
    )
    decline_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["client", "lawyer"],
                condition=Q(status="pending"),
                name="one_pending_request_per_client_lawyer",
            )
        ]

    def __str__(self):
        return f"#{self.pk} {self.subject} ({self.status})"

    def is_participant(self, user):
        return user.is_authenticated and user.pk in (self.client_id, self.lawyer_id)

    def other_party(self, user):
        return self.lawyer if user.pk == self.client_id else self.client

    @property
    def messaging_open(self):
        return self.status == self.Status.ACCEPTED

    @property
    def messages_visible(self):
        return self.status in (self.Status.ACCEPTED, self.Status.COMPLETED)

    def accept(self):
        self.status = self.Status.ACCEPTED
        self.responded_at = timezone.now()
        self.save(update_fields=["status", "responded_at", "updated_at"])

    def decline(self, reason=""):
        self.status = self.Status.DECLINED
        self.decline_reason = reason
        self.responded_at = timezone.now()
        self.save(update_fields=["status", "decline_reason", "responded_at", "updated_at"])

    def cancel(self):
        self.status = self.Status.CANCELLED
        self.save(update_fields=["status", "updated_at"])

    def complete(self):
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        self.save(update_fields=["status", "completed_at", "updated_at"])
