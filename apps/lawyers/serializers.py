from rest_framework import serializers

from .models import LawyerProfile, LegalField, current_year


class LegalFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = LegalField
        fields = ["id", "name", "slug"]


class LawyerPublicSerializer(serializers.ModelSerializer):
    """Public lawyer profile, shown in search and on the profile page."""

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

    class Meta(LawyerPublicSerializer.Meta):
        fields = LawyerPublicSerializer.Meta.fields + [
            "lsk_number",
            "verification_status",
            "rejection_reason",
            "verified_at",
        ]
        read_only_fields = ["verification_status", "verified_at"]

    def get_rejection_reason(self, obj):
        if obj.verification_status == LawyerProfile.Verification.REJECTED:
            return obj.verification_note
        return None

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
        instance = super().update(instance, validated_data)
        # A rejected lawyer who corrects their details goes back into the review queue.
        if instance.verification_status == LawyerProfile.Verification.REJECTED and (
            {"lsk_number", "admission_year"} & set(validated_data)
        ):
            instance.verification_status = LawyerProfile.Verification.PENDING
            instance.save(update_fields=["verification_status"])
        return instance
