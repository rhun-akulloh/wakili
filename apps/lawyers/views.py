from rest_framework import filters, generics
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLawyer
from apps.reviews.models import Review
from apps.reviews.serializers import ReviewSerializer

from .counties import KENYA_COUNTIES
from .filters import LawyerFilter
from .models import LegalField
from .queries import annotated_lawyers, verified_lawyers
from .serializers import LawyerOwnProfileSerializer, LawyerPublicSerializer, LegalFieldSerializer


class LawyerListView(generics.ListAPIView):
    """Search verified lawyers. Filters: speciality, practice_area, county, town, location, pro_bono, q."""

    serializer_class = LawyerPublicSerializer
    permission_classes = [AllowAny]
    filterset_class = LawyerFilter
    filter_backends = generics.ListAPIView.filter_backends + [filters.OrderingFilter]
    ordering_fields = ["average_rating", "admission_year", "review_count"]
    ordering = ["-verified_at"]

    def get_queryset(self):
        return verified_lawyers()


class LawyerDetailView(generics.RetrieveAPIView):
    serializer_class = LawyerPublicSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return verified_lawyers()


class LawyerReviewListView(generics.ListAPIView):
    serializer_class = ReviewSerializer
    permission_classes = [AllowAny]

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


class LegalFieldListView(generics.ListAPIView):
    queryset = LegalField.objects.all()
    serializer_class = LegalFieldSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class CountyListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(KENYA_COUNTIES)
