from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import LawyerProfile, LegalField, current_year
from .validators import normalize_lsk_number, validate_lsk_number


def clean_lsk_number(value, instance=None, required=True):
    """Normalize, check the format and make sure no other advocate has claimed the number."""
    value = normalize_lsk_number(value)
    if not value:
        if required:
            raise serializers.ValidationError("Your LSK number is required for verification.")
        return value
    try:
        validate_lsk_number(value)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.messages)
    taken = LawyerProfile.objects.filter(lsk_number=value)
    if instance is not None:
        taken = taken.exclude(pk=instance.pk)
    if taken.exists():
        raise serializers.ValidationError("Another advocate has already registered this LSK number.")
    return value


class LegalFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = LegalField
        fields = ["id", "name", "slug"]


class LawyerPreviewSerializer(serializers.ModelSerializer):
    """What signed-out visitors see in search: who the advocate is and where, nothing more.

    The full profile (bio, office address, admission year, ratings, reviews) needs sign-in.
    """

    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    photo = serializers.ImageField(source="user.photo", read_only=True)
    specialities = LegalFieldSerializer(many=True, read_only=True)
    is_verified = serializers.BooleanField(read_only=True)
    preview = serializers.SerializerMethodField()

    class Meta:
        model = LawyerProfile
        fields = ["id", "first_name", "last_name", "photo", "specialities", "county", "town", "is_verified", "preview"]

    def get_preview(self, obj):
        return True


class LawyerPublicSerializer(serializers.ModelSerializer):
    """Full lawyer profile for signed-in users, shown in search and on the profile page."""

    user_id = serializers.IntegerField(source="user.id", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    photo = serializers.ImageField(source="user.photo", read_only=True)
    specialities = LegalFieldSerializer(many=True, read_only=True)
    practice_areas = LegalFieldSerializer(many=True, read_only=True)
    years_of_practice = serializers.IntegerField(read_only=True)
    active_cases_count = serializers.IntegerField(read_only=True)
    average_rating = serializers.SerializerMethodField()
    review_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = LawyerProfile
        fields = [
            "id",
            "user_id",
            "first_name",
            "last_name",
            "photo",
            "bio",
            "admission_year",
            "years_of_practice",
            "specialities",
            "practice_areas",
            "offers_pro_bono",
            "pro_bono_details",
            "county",
            "town",
            "office_address",
            "active_cases_count",
            "average_rating",
            "review_count",
        ]

    def get_average_rating(self, obj):
        value = getattr(obj, "average_rating", None)
        return round(float(value), 2) if value is not None else None


class LawyerOwnProfileSerializer(LawyerPublicSerializer):
    """The lawyer's own editable profile. Includes verification fields."""

    specialities = serializers.PrimaryKeyRelatedField(
        many=True, queryset=LegalField.objects.all(), required=False
    )
    practice_areas = serializers.PrimaryKeyRelatedField(
        many=True, queryset=LegalField.objects.all(), required=False
    )
    rejection_reason = serializers.SerializerMethodField()
    lsk_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    is_verified = serializers.BooleanField(read_only=True)

    class Meta(LawyerPublicSerializer.Meta):
        fields = LawyerPublicSerializer.Meta.fields + [
            "lsk_number",
            "verification_status",
            "is_verified",
            "rejection_reason",
            "verification_requested_at",
            "lsk_check_result",
            "verified_at",
        ]
        read_only_fields = ["verification_status", "verification_requested_at", "lsk_check_result", "verified_at"]

    def get_rejection_reason(self, obj):
        if obj.verification_status == LawyerProfile.Verification.REJECTED:
            return obj.verification_note
        return None

    def validate_lsk_number(self, value):
        instance = self.instance
        if instance and instance.is_verified and normalize_lsk_number(value) == instance.lsk_number:
            return instance.lsk_number
        return clean_lsk_number(value, instance=instance)

    def validate_admission_year(self, value):
        if value is not None and value > current_year():
            raise serializers.ValidationError("Admission year cannot be in the future.")
        return value

    def validate(self, attrs):
        instance = self.instance
        if instance and instance.is_verified:
            locked = [f for f in ("lsk_number", "admission_year") if f in attrs and attrs[f] != getattr(instance, f)]
            if locked:
                raise serializers.ValidationError(
                    {f: "This was checked during verification. Contact support to change it." for f in locked}
                )
        return attrs

    def update(self, instance, validated_data):
        from .lsk_check import start_check_for

        before = (instance.lsk_number, instance.admission_year)
        instance = super().update(instance, validated_data)
        # New or corrected bar details are checked on the LSK register straight away. This
        # also moves a rejected lawyer back to pending.
        if (instance.lsk_number, instance.admission_year) != before:
            start_check_for(instance)
        return instance
