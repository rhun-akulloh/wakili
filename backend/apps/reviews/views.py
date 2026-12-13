from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.bookings.views import get_case_for_participant
from apps.bookings.models import CaseRequest

from apps.notifications import service as notifications

from .models import Review
from .serializers import ReviewSerializer


class CaseReviewView(generics.GenericAPIView):
    """POST: review the other party of a completed case. GET: reviews on this case."""

    serializer_class = ReviewSerializer

    def get(self, request, case_pk):
        case = get_case_for_participant(request.user, case_pk)
        reviews = case.reviews.select_related("reviewer")
        return Response(self.get_serializer(reviews, many=True).data)

    def post(self, request, case_pk):
        case = get_case_for_participant(request.user, case_pk)
        if case.status != CaseRequest.Status.COMPLETED:
            raise ValidationError({"detail": "You can only leave a review once the case is marked complete."})
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                review = serializer.save(case=case, reviewer=request.user, reviewee=case.other_party(request.user))
                notifications.review_event(review)
        except IntegrityError:
            raise ValidationError({"detail": "You have already reviewed this case."})
        return Response(self.get_serializer(review).data, status=status.HTTP_201_CREATED)


class MyReviewsView(generics.ListAPIView):
    """Reviews you wrote or received. Filter with ?direction=written or ?direction=received."""

    serializer_class = ReviewSerializer

    def get_queryset(self):
        user = self.request.user
        direction = self.request.query_params.get("direction")
        if direction == "written":
            q = Q(reviewer=user)
        elif direction == "received":
            q = Q(reviewee=user)
        else:
            q = Q(reviewer=user) | Q(reviewee=user)
        return Review.objects.filter(q).select_related("reviewer")
