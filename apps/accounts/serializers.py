from django.conf import settings
from django.contrib.auth import password_validation
from django.db import transaction
from rest_framework import serializers

from apps.lawyers.models import LawyerProfile

from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    role = serializers.ChoiceField(choices=[User.Role.CLIENT, User.Role.LAWYER])

    class Meta:
        model = User
        fields = ["email", "password", "first_name", "last_name", "phone_number", "role"]

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists. Please log in.")
        return value

    def validate(self, attrs):
        user = User(**{k: v for k, v in attrs.items() if k != "password"})
        password_validation.validate_password(attrs["password"], user)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        user = User.objects.create_user(**validated_data)
        if user.is_lawyer:
            LawyerProfile.objects.create(user=user)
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
