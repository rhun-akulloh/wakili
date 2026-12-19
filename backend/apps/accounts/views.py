from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.db import transaction
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.lawyers.lsk_check import start_check_for

from .models import OTPChallenge
from .otp import EmailNotSent, issue_challenge, resend_challenge
from .serializers import (
    LoginSerializer,
    LogoutSerializer,
    OTPResendSerializer,
    OTPVerifySerializer,
    RegisterSerializer,
    UserSerializer,
)


def challenge_response(challenge, http_status=status.HTTP_200_OK):
    return Response(
        {
            "detail": "We sent a verification code to your email.",
            "challenge_id": str(challenge.id),
            "expires_at": challenge.expires_at,
            "resend_available_in": settings.OTP_RESEND_COOLDOWN_SECONDS,
        },
        status=http_status,
    )


def email_failed_response():
    return Response(
        {"detail": "We could not send the verification email just now. Please try again in a few minutes."},
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


class AuthThrottleMixin:
    throttle_scope = "auth"

    def get_throttles(self):
        from rest_framework.throttling import ScopedRateThrottle

        return [ScopedRateThrottle()]


class RegisterView(AuthThrottleMixin, APIView):
    """Step 1 for new users: create the account and email an OTP."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            # If the code cannot be emailed the new account is rolled back, so the person
            # can simply sign up again instead of being told the email is taken.
            with transaction.atomic():
                user = serializer.save()
                challenge = issue_challenge(user, OTPChallenge.Purpose.REGISTER)
        except EmailNotSent:
            return email_failed_response()
        return challenge_response(challenge, status.HTTP_201_CREATED)


class LoginView(AuthThrottleMixin, APIView):
    """Step 1 for returning users: check email and password, then email an OTP."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            email=serializer.validated_data["email"].strip().lower(),
            password=serializer.validated_data["password"],
        )
        if user is None:
            return Response({"detail": "Incorrect email or password."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            challenge = issue_challenge(user, OTPChallenge.Purpose.LOGIN)
        except EmailNotSent:
            return email_failed_response()
        return challenge_response(challenge)


class OTPVerifyView(AuthThrottleMixin, APIView):
    """Step 2: exchange a correct OTP for JWT access and refresh tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        challenge = (
            OTPChallenge.objects.select_related("user")
            .filter(pk=serializer.validated_data["challenge_id"])
            .first()
        )
        if challenge is None or not challenge.user.is_active:
            return Response({"detail": "This code is not valid. Please log in again."}, status=400)
        if not challenge.is_usable:
            return Response(
                {"detail": "This code has expired or was used too many times. Request a new one."},
                status=400,
            )

        if not challenge.check_code(serializer.validated_data["code"]):
            challenge.attempts += 1
            challenge.save(update_fields=["attempts"])
            remaining = max(settings.OTP_MAX_ATTEMPTS - challenge.attempts, 0)
            return Response({"detail": "Incorrect code.", "attempts_remaining": remaining}, status=400)

        challenge.consumed_at = timezone.now()
        challenge.save(update_fields=["consumed_at"])

        user = challenge.user
        if not user.email_verified:
            user.email_verified = True
            user.save(update_fields=["email_verified"])
            # First sign-in of a new lawyer: start the LSK register check straight away.
            profile = getattr(user, "lawyer_profile", None) if user.is_lawyer else None
            if profile is not None and not profile.lsk_check_result:
                start_check_for(profile)
        update_last_login(None, user)

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user, context={"request": request}).data,
            }
        )


class OTPResendView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = OTPResendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        challenge = (
            OTPChallenge.objects.select_related("user")
            .filter(pk=serializer.validated_data["challenge_id"], consumed_at__isnull=True)
            .first()
        )
        if challenge is None or not challenge.user.is_active:
            return Response({"detail": "Please log in again to get a new code."}, status=400)
        if challenge.resend_count >= settings.OTP_MAX_RESENDS:
            return Response({"detail": "Too many codes requested. Please log in again."}, status=400)
        wait = settings.OTP_RESEND_COOLDOWN_SECONDS - (timezone.now() - challenge.sent_at).total_seconds()
        if wait > 0:
            return Response(
                {"detail": "Please wait before requesting another code.", "retry_after": int(wait) + 1},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        try:
            resend_challenge(challenge)
        except EmailNotSent:
            return email_failed_response()
        return challenge_response(challenge)


class LogoutView(APIView):
    """Blacklist the refresh token so it cannot be used again."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            if str(token.get("user_id")) != str(request.user.pk):
                raise TokenError("Token does not belong to this user.")
            token.blacklist()
        except TokenError:
            return Response({"detail": "Invalid refresh token."}, status=400)
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    """View or update your own account. Send multipart form data to upload a photo."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user
