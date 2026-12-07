from django.db.models import Avg, Count, IntegerField, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce

from apps.bookings.models import CaseRequest
from apps.reviews.models import Review

from .models import LawyerProfile


def _rating_subquery(aggregate):
    return Subquery(
        Review.objects.filter(reviewee=OuterRef("user_id"))
        .order_by()
        .values("reviewee")
        .annotate(value=aggregate)
        .values("value")[:1]
    )


def annotated_lawyers():
    """LawyerProfile queryset with public stats: active cases, rating, review count."""
    active_cases = (
        CaseRequest.objects.filter(lawyer=OuterRef("user_id"), status=CaseRequest.Status.ACCEPTED)
        .order_by()
        .values("lawyer")
        .annotate(c=Count("id"))
        .values("c")[:1]
    )
    return (
        LawyerProfile.objects.select_related("user")
        .prefetch_related("specialities", "practice_areas")
        .annotate(
            active_cases_count=Coalesce(Subquery(active_cases, output_field=IntegerField()), Value(0)),
            average_rating=_rating_subquery(Avg("rating")),
            review_count=Coalesce(
                Subquery(
                    Review.objects.filter(reviewee=OuterRef("user_id"))
                    .order_by()
                    .values("reviewee")
                    .annotate(c=Count("id"))
                    .values("c")[:1],
                    output_field=IntegerField(),
                ),
                Value(0),
            ),
        )
    )


def verified_lawyers():
    return annotated_lawyers().filter(
        verification_status=LawyerProfile.Verification.VERIFIED, user__is_active=True
    )
