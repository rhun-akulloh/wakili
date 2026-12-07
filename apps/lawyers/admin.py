from django.conf import settings
from django.contrib import admin, messages
from django.core.mail import send_mail
from django.utils import timezone

from .models import LawyerProfile, LegalField


@admin.register(LegalField)
class LegalFieldAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}


def _notify(profile):
    user = profile.user
    if profile.verification_status == LawyerProfile.Verification.VERIFIED:
        subject = "Your Wakili profile is verified"
        body = "Good news: your advocate profile has been verified and now appears in search."
    else:
        subject = "Your Wakili verification needs attention"
        body = "We could not verify your advocate profile."
        if profile.verification_note:
            body += f"\n\nReason: {profile.verification_note}"
        body += "\n\nPlease update your details in the app and we will check again."
    send_mail(subject, f"Hello {user.first_name},\n\n{body}\n", settings.DEFAULT_FROM_EMAIL, [user.email])


@admin.register(LawyerProfile)
class LawyerProfileAdmin(admin.ModelAdmin):
    list_display = [
        "full_name",
        "email",
        "lsk_number",
        "admission_year",
        "county",
        "verification_status",
        "created_at",
    ]
    list_filter = ["verification_status", "county", "offers_pro_bono", "specialities"]
    search_fields = ["user__email", "user__first_name", "user__last_name", "lsk_number"]
    filter_horizontal = ["specialities", "practice_areas"]
    readonly_fields = ["verified_at", "verified_by", "created_at", "updated_at"]
    actions = ["mark_verified", "mark_rejected"]
    fieldsets = (
        (
            "Verification",
            {
                "description": (
                    "Check the advocate's name and LSK number on the Law Society of Kenya online portal "
                    "before approving. Write a note before rejecting: it is emailed to the lawyer."
                ),
                "fields": ("user", "lsk_number", "admission_year", "verification_status", "verification_note",
                           "verified_at", "verified_by"),
            },
        ),
        ("Profile", {"fields": ("bio", "specialities", "practice_areas", "offers_pro_bono", "pro_bono_details")}),
        ("Location", {"fields": ("county", "town", "office_address")}),
        ("Dates", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="Name", ordering="user__last_name")
    def full_name(self, obj):
        return obj.user.full_name

    @admin.display(description="Email", ordering="user__email")
    def email(self, obj):
        return obj.user.email

    def _set_status(self, request, profile, status):
        profile.verification_status = status
        if status == LawyerProfile.Verification.VERIFIED:
            profile.verified_at = timezone.now()
            profile.verified_by = request.user
        else:
            profile.verified_at = None
            profile.verified_by = None

    def save_model(self, request, obj, form, change):
        status_changed = "verification_status" in form.changed_data
        if status_changed:
            self._set_status(request, obj, obj.verification_status)
        super().save_model(request, obj, form, change)
        if status_changed and obj.verification_status != LawyerProfile.Verification.PENDING:
            _notify(obj)

    @admin.action(description="Mark selected lawyers as verified")
    def mark_verified(self, request, queryset):
        count = 0
        for profile in queryset.exclude(verification_status=LawyerProfile.Verification.VERIFIED):
            self._set_status(request, profile, LawyerProfile.Verification.VERIFIED)
            profile.save()
            _notify(profile)
            count += 1
        self.message_user(request, f"{count} lawyer(s) verified.", messages.SUCCESS)

    @admin.action(description="Mark selected lawyers as rejected")
    def mark_rejected(self, request, queryset):
        count = 0
        for profile in queryset.exclude(verification_status=LawyerProfile.Verification.REJECTED):
            self._set_status(request, profile, LawyerProfile.Verification.REJECTED)
            profile.save()
            _notify(profile)
            count += 1
        self.message_user(request, f"{count} lawyer(s) rejected. Add a note on each so they know why.", messages.WARNING)
