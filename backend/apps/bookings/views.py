from django.db import IntegrityError, transaction
from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.accounts.permissions import IsClient
from apps.messaging.models import Message
from apps.notifications import service as notifications
from apps.notifications.models import Notification

from .models import CaseRequest
from .serializers import CaseRequestSerializer, DeclineSerializer, StatusNoteSerializer


def cases_for(user):
    return (
        CaseRequest.objects.filter(Q(client=user) | Q(lawyer=user))
        .select_related("client", "lawyer", "lawyer__lawyer_profile")
        .prefetch_related("lawyer__lawyer_profile__specialities")
    )


def get_case_for_participant(user, pk):
    """Return the case if `user` is the client or lawyer on it. Anyone else gets a 404."""
    try:
        return cases_for(user).get(pk=pk)
    except CaseRequest.DoesNotExist:
        raise Http404


class CaseRequestViewSet(mixins.ListModelMixin, GenericViewSet):
    """Booking requests and cases.

    list:     your cases, as client or lawyer (?status=pending|accepted|...; ?role=client|lawyer)
    create:   client sends a request to a verified lawyer
    retrieve: case details (participants only)
    partial_update: lawyer updates the status note on an active case
    accept / decline: lawyer responds to a pending request
    cancel:   client withdraws a pending request
    complete: lawyer marks an active case complete (this unlocks reviews)
    """

    serializer_class = CaseRequestSerializer
    filterset_fields = ["status"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        latest = Message.objects.filter(case=OuterRef("pk")).order_by("-id")
        qs = cases_for(user).annotate(
            unread_messages=Count("messages", filter=Q(messages__read_at__isnull=True) & ~Q(messages__sender=user)),
            last_message_body=Subquery(latest.values("body")[:1]),
            last_message_sender=Subquery(latest.values("sender")[:1]),
            last_message_at=Subquery(latest.values("created_at")[:1]),
        )
        # ?ordering=recent: the inbox, most recent conversation first.
        if self.request.query_params.get("ordering") == "recent":
            qs = qs.order_by(Coalesce("last_message_at", "updated_at").desc(), "-id")
        else:
            qs = qs.order_by("-created_at")
        role = self.request.query_params.get("role")
        if role == "client":
            qs = qs.filter(client=self.request.user)
        elif role == "lawyer":
            qs = qs.filter(lawyer=self.request.user)
        return qs

    def get_permissions(self):
        if self.action == "create":
            return [IsClient()]
        return super().get_permissions()

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                case = serializer.save(client=request.user)
                notifications.case_event(case, Notification.Kind.REQUEST, request.user)
        except IntegrityError:
            raise ValidationError({"lawyer_profile_id": "You already have a pending request with this lawyer."})
        return Response(self.get_serializer(case).data, status=status.HTTP_201_CREATED)

    def retrieve(self, request, pk=None):
        return Response(self.get_serializer(self.get_object()).data)

    def partial_update(self, request, pk=None):
        case = self._as_lawyer(self.get_object())
        if case.status != CaseRequest.Status.ACCEPTED:
            raise ValidationError({"detail": "You can only update the status note on an active case."})
        serializer = StatusNoteSerializer(case, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        case = self._as_lawyer(self.get_object())
        self._require_status(case, CaseRequest.Status.PENDING)
        profile = getattr(request.user, "lawyer_profile", None)
        if profile is None or not profile.is_verified:
            raise PermissionDenied("Your account must be verified before you can accept cases.")
        case.accept()
        notifications.case_event(case, Notification.Kind.ACCEPTED, request.user)
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def decline(self, request, pk=None):
        case = self._as_lawyer(self.get_object())
        self._require_status(case, CaseRequest.Status.PENDING)
        serializer = DeclineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        case.decline(serializer.validated_data.get("reason", ""))
        notifications.case_event(case, Notification.Kind.DECLINED, request.user)
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        case = self.get_object()
        if case.client_id != request.user.pk:
            raise PermissionDenied("Only the client who sent this request can cancel it.")
        self._require_status(case, CaseRequest.Status.PENDING)
        case.cancel()
        notifications.case_event(case, Notification.Kind.CANCELLED, request.user)
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        case = self._as_lawyer(self.get_object())
        self._require_status(case, CaseRequest.Status.ACCEPTED)
        case.complete()
        notifications.case_event(case, Notification.Kind.COMPLETED, request.user)
        return Response(self.get_serializer(case).data)

    def _as_lawyer(self, case):
        if case.lawyer_id != self.request.user.pk:
            raise PermissionDenied("Only the lawyer on this case can do this.")
        return case

    @staticmethod
    def _require_status(case, expected):
        if case.status != expected:
            raise ValidationError(
                {"detail": f"This case is {case.get_status_display().lower()}, so this action is not allowed."}
            )
