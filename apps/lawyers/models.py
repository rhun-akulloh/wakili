from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from .counties import COUNTY_CHOICES


class LegalField(models.Model):
    """A field of law (e.g. Family Law). Managed in Django admin.

    Used both for a lawyer's specialities and their wider areas of practice.
    """

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


def current_year():
    return timezone.now().year


class LawyerProfile(models.Model):
    class Verification(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lawyer_profile")
    lsk_number = models.CharField(
        "LSK / practising certificate number",
        max_length=50,
        blank=True,
        help_text="Used by admins to look the advocate up on the Law Society of Kenya portal.",
    )
    admission_year = models.PositiveIntegerField(
        "year of admission to the bar",
        null=True,
        blank=True,
        validators=[MinValueValidator(1950)],
    )
    bio = models.TextField(blank=True)
    specialities = models.ManyToManyField(LegalField, blank=True, related_name="specialist_lawyers")
    practice_areas = models.ManyToManyField(LegalField, blank=True, related_name="practising_lawyers")
    offers_pro_bono = models.BooleanField(default=False)
    pro_bono_details = models.TextField(blank=True)
    county = models.CharField(max_length=50, choices=COUNTY_CHOICES, blank=True)
    town = models.CharField(max_length=100, blank=True)
    office_address = models.CharField(max_length=255, blank=True)

    verification_status = models.CharField(
        max_length=10, choices=Verification.choices, default=Verification.PENDING, db_index=True
    )
    verification_note = models.TextField(
        blank=True, help_text="Internal note, or the reason shown to the lawyer if rejected."
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.full_name} ({self.get_verification_status_display()})"

    @property
    def is_verified(self):
        return self.verification_status == self.Verification.VERIFIED

    @property
    def years_of_practice(self):
        if not self.admission_year:
            return None
        return max(current_year() - self.admission_year, 0)

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.admission_year and self.admission_year > current_year():
            raise ValidationError({"admission_year": "Admission year cannot be in the future."})
