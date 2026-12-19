from django.conf import settings
from django.contrib.auth import password_validation
from django.db import transaction
from rest_framework import serializers

from apps.lawyers.models import LawyerProfile, current_year
from apps.lawyers.serializers import clean_lsk_number

from .models import User


def is_unfinished_signup(user):
    """An account whose owner never entered the emailed code and never signed in.

    Nobody could have used such an account, so signing up again with the same email
    replaces it. This lets people retry when the first code email never arrived.
    """
    return not user.email_verified and user.last_login is None and not user.is_staff and not user.is_superuser


class RegisterSerializer(serializers.ModelSerializer):
    # Uniqueness is checked in validate_email, which lets an unfinished signup be replaced.
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    role = serializers.ChoiceField(choices=[User.Role.CLIENT, User.Role.LAWYER])
    # Lawyers may send their bar details now or later from their profile. Either way they stay
    # pending until an admin has checked them against the LSK portal.
    lsk_number = serializers.CharField(max_length=50, required=False, allow_blank=True, write_only=True)
    admission_year = serializers.IntegerField(required=False, allow_null=True, min_value=1950, write_only=True)

    class Meta:
        model = User
        fields = ["email", "password", "first_name", "last_name", "phone_number", "role", "lsk_number", "admission_year"]

    def validate_lsk_number(self, value):
        return clean_lsk_number(value, required=False)

    def validate_admission_year(self, value):
        if value is not None and value > current_year():
            raise serializers.ValidationError("Admission year cannot be in the future.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        existing = User.objects.filter(email__iexact=value).first()
        if existing is not None and not is_unfinished_signup(existing):
            raise serializers.ValidationError("An account with this email already exists. Please log in.")
        return value

    def validate(self, attrs):
        user = User(**{k: v for k, v in attrs.items() if k not in ("password", "lsk_number", "admission_year")})
        password_validation.validate_password(attrs["password"], user)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        bar = {
            "lsk_number": validated_data.pop("lsk_number", ""),
            "admission_year": validated_data.pop("admission_year", None),
        }
        # A signup that never got past the email code is replaced by the new one.
        stale = User.objects.filter(email__iexact=validated_data["email"]).first()
        if stale is not None and is_unfinished_signup(stale):
            stale.delete()
        user = User.objects.create_user(**validated_data)
        if user.is_lawyer:
            LawyerProfile.objects.create(user=user, **bar)
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(style={"input_type": "password"})


class OTPVerifySerializer(serializers.Serializer):
    challenge_id = serializers.UUIDField()
    code = serializers.RegexField(r"^\d+$", max_length=10)


class OTPResendSerializer(serializers.Serializer):
    challenge_id = serializers.UUIDField()


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class UserSerializer(serializers.ModelSerializer):
    lawyer_profile_id = serializers.SerializerMethodField()
    verification_status = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "role",
            "photo",
            "email_verified",
            "date_joined",
            "lawyer_profile_id",
            "verification_status",
        ]
        read_only_fields = ["id", "email", "role", "email_verified", "date_joined"]

    def get_lawyer_profile_id(self, obj):
        profile = getattr(obj, "lawyer_profile", None) if obj.is_lawyer else None
        return profile.pk if profile else None

    def get_verification_status(self, obj):
        profile = getattr(obj, "lawyer_profile", None) if obj.is_lawyer else None
        return profile.verification_status if profile else None

    def validate_photo(self, value):
        if value and value.size > settings.MAX_PHOTO_UPLOAD_BYTES:
            limit_mb = settings.MAX_PHOTO_UPLOAD_BYTES // (1024 * 1024)
            raise serializers.ValidationError(f"Photo must be {limit_mb} MB or smaller.")
        return value


class PublicUserSerializer(serializers.ModelSerializer):
    """What one party of a case can see about the other."""

    class Meta:
        model = User
        fields = ["id", "first_name", "last_name", "photo", "role"]
