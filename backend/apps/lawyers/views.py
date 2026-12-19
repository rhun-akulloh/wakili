import asyncio
import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework import filters, generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLawyer
from apps.core.email import send_email
from apps.reviews.models import Review
from apps.reviews.serializers import ReviewSerializer

from .counties import KENYA_COUNTIES
from .filters import LawyerFilter
from .lsk_check import lookup_number, queue_check
from .lsk_register import LookupFailed
from .models import LawyerProfile, LegalField
from .queries import annotated_lawyers, verified_lawyers
from .serializers import (
    LawyerOwnProfileSerializer,
    LawyerPreviewSerializer,
    LawyerPublicSerializer,
    LegalFieldSerializer,
)
from .validators import ADMISSION_RE, normalize_lsk_number


class PreviewForVisitorsMixin:
    """Signed-out visitors get a short preview of each advocate; signed-in users get the full profile."""

    def get_serializer_class(self):
        if self.request.user.is_authenticated:
            return LawyerPublicSerializer
        return LawyerPreviewSerializer


class LawyerListView(PreviewForVisitorsMixin, generics.ListAPIView):
    """Search verified lawyers. Filters: speciality, practice_area, county, town, location, pro_bono, q."""

    serializer_class = LawyerPublicSerializer
    permission_classes = [AllowAny]
    filterset_class = LawyerFilter
    filter_backends = generics.ListAPIView.filter_backends + [filters.OrderingFilter]
    ordering_fields = ["average_rating", "admission_year", "review_count"]
    ordering = ["-verified_at"]

    def get_queryset(self):
        return verified_lawyers()


class LawyerDetailView(PreviewForVisitorsMixin, generics.RetrieveAPIView):
    serializer_class = LawyerPublicSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return verified_lawyers()


class LawyerReviewListView(generics.ListAPIView):
    serializer_class = ReviewSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        profile = generics.get_object_or_404(verified_lawyers(), pk=self.kwargs["pk"])
        return Review.objects.filter(reviewee=profile.user).select_related("reviewer")


class MyLawyerProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = LawyerOwnProfileSerializer
    permission_classes = [IsLawyer]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return annotated_lawyers().get(user=self.request.user)

    def update(self, request, *args, **kwargs):
        super().update(request, *args, **kwargs)
        # Re-read so annotated stats are present in the response.
        return Response(self.get_serializer(self.get_object()).data)


REQUEST_COOLDOWN = timedelta(hours=24)


def _notify_staff(profile):
    staff = list(
        get_user_model().objects.filter(is_staff=True, is_active=True).exclude(email="").values_list("email", flat=True)
    )
    if not staff:
        return
    user = profile.user
    send_email(
        f"Verification requested: {user.full_name}",
        (
            f"{user.full_name} ({user.email}) asked for their LSK details to be checked.\n\n"
            f"LSK number: {profile.lsk_number}\nYear admitted: {profile.admission_year}\n\n"
            "Check them on the LSK portal, then verify or reject the profile in the admin."
        ),
        staff,
    )


class RequestVerificationView(APIView):
    """POST: a lawyer submits their saved LSK details for an admin to check.

    The request queues a background check on the LSK register (see lsk_check.py), which
    can verify a clean match by itself. Anything it cannot decide waits for an admin. A
    request can be repeated once a day while it is waiting, so admins are not spammed.
    """

    permission_classes = [IsLawyer]

    def post(self, request):
        profile = annotated_lawyers().get(user=request.user)
        if profile.is_verified:
            return Response({"detail": "Your profile is already verified."}, status=status.HTTP_400_BAD_REQUEST)

        missing = {}
        if not profile.lsk_number:
            missing["lsk_number"] = ["Add your LSK number and save before requesting verification."]
        if not profile.admission_year:
            missing["admission_year"] = ["Add the year you were admitted and save before requesting verification."]
        if missing:
            return Response(missing, status=status.HTTP_400_BAD_REQUEST)

        now = timezone.now()
        last = profile.verification_requested_at
        if profile.verification_status == LawyerProfile.Verification.PENDING and last and now - last < REQUEST_COOLDOWN:
            return Response(
                {"detail": "Your request is already with our team. You can send a reminder 24 hours after your last request."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        profile.verification_status = LawyerProfile.Verification.PENDING
        profile.verification_requested_at = now
        profile.save(update_fields=["verification_status", "verification_requested_at", "updated_at"])
        queue_check(profile)
        _notify_staff(profile)
        return Response(LawyerOwnProfileSerializer(profile, context={"request": request}).data)


LOOKUP_RATE_WINDOW = 3600


def _lookup_allowed(request):
    """At most LSK_LOOKUP_PER_HOUR lookups per address, so the form cannot hammer the LSK site."""
    ip = (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()
    key = f"lsk-lookup-count:{ip}"
    cache.add(key, 0, LOOKUP_RATE_WINDOW)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, LOOKUP_RATE_WINDOW)
        count = 1
    return count <= settings.LSK_LOOKUP_PER_HOUR


def _lookup_result(number):
    try:
        entry = lookup_number(number)
    except LookupFailed as exc:
        return {"result": "unavailable", "detail": str(exc)}
    if entry is None:
        return {"result": "not_found", "lsk_number": number}
    return {
        "result": "found",
        "lsk_number": number,
        "name": entry.name,
        "status": entry.status,
        "practising_year": entry.practising_year,
    }


@csrf_exempt
@require_POST
async def lsk_lookup(request):
    """POST {"lsk_number": "P.105/1234/15"}: look the number up on the LSK register now.

    Used by the signup and profile forms to show the lawyer whether the number exists and
    whose it is. It only reads the public register and changes nothing. Results are cached
    and requests are limited per address.

    It is an async view so the slow browser lookup runs in its own thread and does not hold
    up other requests while it waits for the LSK site.
    """
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        body = {}
    number = normalize_lsk_number(body.get("lsk_number", ""))
    if not ADMISSION_RE.match(number):
        return JsonResponse({"lsk_number": ["Use the form P.105/1234/15."]}, status=400)
    if not settings.LSK_AUTO_CHECK:
        return JsonResponse({"result": "unavailable", "detail": "The LSK register check is switched off."})
    if not await asyncio.to_thread(_lookup_allowed, request):
        return JsonResponse({"result": "unavailable", "detail": "Too many lookups. Try again later."}, status=429)
    return JsonResponse(await asyncio.to_thread(_lookup_result, number))


class LegalFieldListView(generics.ListAPIView):
    queryset = LegalField.objects.all()
    serializer_class = LegalFieldSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class CountyListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(KENYA_COUNTIES)
