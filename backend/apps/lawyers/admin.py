from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from .lsk_check import queue_check
from .models import LawyerProfile, LegalField
from .notifications import notify_verification_result


@admin.register(LegalField)
class LegalFieldAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}


LSK_PORTAL_URL = "https://online.lsk.or.ke/"


@admin.register(LawyerProfile)
class LawyerProfileAdmin(admin.ModelAdmin):
    list_display = [
        "full_name",
        "email",
        "lsk_number",
        "admission_year",
        "county",
        "verification_status",
        "lsk_check_result",
        "verification_requested_at",
        "created_at",
    ]
    list_filter = ["verification_status", "lsk_check_result", "county", "offers_pro_bono", "specialities"]
    search_fields = ["user__email", "user__first_name", "user__last_name", "lsk_number"]
    filter_horizontal = ["specialities", "practice_areas"]
    readonly_fields = ["lsk_portal", "lsk_check_result", "lsk_check_note", "lsk_checked_at", "verification_requested_at", "verified_at", "verified_by", "created_at", "updated_at"]
    actions = ["check_lsk_register", "mark_verified", "mark_rejected"]
    fieldsets = (
        (
            "Verification",
            {
                "description": (
                    "The LSK register check runs by itself when a lawyer requests verification, and its "
                    "evidence is shown below. When it could not decide, check the advocate's name and LSK "
                    "number on the Law Society of Kenya portal before approving. Write a note before "
                    "rejecting: it is emailed to the lawyer."
                ),
                "fields": ("user", "lsk_number", "lsk_portal", "admission_year", "verification_status", "verification_note",
                           "verification_requested_at", "lsk_check_result", "lsk_check_note", "lsk_checked_at",
                           "verified_at", "verified_by"),
            },
        ),
        ("Profile", {"fields": ("bio", "specialities", "practice_areas", "offers_pro_bono", "pro_bono_details")}),
        ("Location", {"fields": ("county", "town", "office_address")}),
        ("Dates", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="LSK portal")
    def lsk_portal(self, obj):
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">Open the LSK advocate search</a> and look up {}',
            LSK_PORTAL_URL,
            obj.lsk_number or "the advocate's name",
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
            notify_verification_result(obj)

    @admin.action(description="Check selected lawyers on the LSK register")
    def check_lsk_register(self, request, queryset):
        count = 0
        for profile in queryset.exclude(lsk_number=""):
            queue_check(profile)
            count += 1
        self.message_user(
            request,
            f"{count} lawyer(s) queued for the LSK check. Results appear here in a minute or two.",
            messages.INFO,
        )

    @admin.action(description="Mark selected lawyers as verified")
    def mark_verified(self, request, queryset):
        count = 0
        skipped = []
        for profile in queryset.exclude(verification_status=LawyerProfile.Verification.VERIFIED):
            if not profile.lsk_number:
                skipped.append(profile.user.full_name)
                continue
            self._set_status(request, profile, LawyerProfile.Verification.VERIFIED)
            profile.save()
            notify_verification_result(profile)
            count += 1
        self.message_user(request, f"{count} lawyer(s) verified.", messages.SUCCESS)
        if skipped:
            self.message_user(
                request,
                f"Not verified, no LSK number on file: {', '.join(skipped)}.",
                messages.ERROR,
            )

    @admin.action(description="Mark selected lawyers as rejected")
    def mark_rejected(self, request, queryset):
        count = 0
        for profile in queryset.exclude(verification_status=LawyerProfile.Verification.REJECTED):
            self._set_status(request, profile, LawyerProfile.Verification.REJECTED)
            profile.save()
            notify_verification_result(profile)
            count += 1
        self.message_user(request, f"{count} lawyer(s) rejected. Add a note on each so they know why.", messages.WARNING)
