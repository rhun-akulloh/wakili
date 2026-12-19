from collections import OrderedDict

from django.db.models import Avg, Count, Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.viewsets import GenericViewSet

from apps.accounts.serializers import PublicUserSerializer
from apps.bookings.views import cases_for, get_case_for_participant

from . import filetypes, services
from .models import Document, DocumentEvent, DocumentShare, Folder
from .serializers import DocumentSerializer, FolderSerializer, FolderTypeSerializer, ShareSerializer, download_url


def person_details(user):
    """The same limited facts the chat details panel shows. Never contact details."""
    profile = getattr(user, "lawyer_profile", None) if user.role == "lawyer" else None
    if profile is not None:
        return {
            "is_verified": profile.is_verified,
            "specialities": [f.name for f in profile.specialities.all()],
            "county": profile.county,
            "town": profile.town,
            "profile_id": profile.pk,
        }
    stats = user.reviews_received.aggregate(avg=Avg("rating"), count=Count("id"))
    return {"rating": {"average": round(stats["avg"], 2) if stats["avg"] else None, "count": stats["count"]}}


def quota_response():
    mb = services.settings.DOCUMENT_QUOTA_BYTES // (1024 * 1024)
    return Response(
        {"detail": f"Your storage is full ({mb} MB). Delete some files first."},
        status=status.HTTP_507_INSUFFICIENT_STORAGE,
    )


class FolderTypeListView(generics.ListAPIView):
    """The ready-made folder types for the signed-in person's role. Read-only."""

    serializer_class = FolderTypeSerializer
    pagination_class = None

    def get_queryset(self):
        return services.types_for(self.request.user)


class FolderViewSet(mixins.CreateModelMixin, mixins.UpdateModelMixin, GenericViewSet):
    serializer_class = FolderSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return (
            Folder.objects.filter(owner=self.request.user)
            .select_related("folder_type")
            .annotate(document_count=Count("documents", filter=Q(documents__deleted_at__isnull=True)))
        )

    def list(self, request):
        """My folders as a tree: ready-made copies first, then custom folders."""
        services.ensure_folders(request.user)
        folders = list(self.get_queryset())
        if request.query_params.get("include_hidden") != "1":
            folders = [f for f in folders if f.hidden_at is None]
        folders.sort(key=lambda f: (f.is_custom, f.folder_type.sort_order if f.folder_type else 0, f.name.lower()))
        data = {f.pk: dict(FolderSerializer(f, context={"request": request}).data, children=[]) for f in folders}
        roots = []
        for f in folders:
            if f.parent_id in data:
                data[f.parent_id]["children"].append(data[f.pk])
            else:
                roots.append(data[f.pk])
        return Response(roots)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user, folder_type=None)

    def destroy(self, request, pk=None):
        folder = self.get_object()
        if folder.folder_type_id:
            if folder.folder_type.is_system:
                return Response({"detail": "This folder can be renamed but not removed."}, status=400)
            folder.hidden_at = timezone.now()
            folder.save(update_fields=["hidden_at", "updated_at"])
            return Response({"hidden": True})
        if folder.documents.filter(deleted_at__isnull=True).exists() or folder.children.exists():
            return Response({"detail": "Move or delete the files in this folder first."}, status=status.HTTP_409_CONFLICT)
        folder.documents.all().update(folder=services.folder_of_type(request.user, services.OTHER))
        folder.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        folder = self.get_object()
        folder.hidden_at = None
        folder.save(update_fields=["hidden_at", "updated_at"])
        return Response(FolderSerializer(self.get_queryset().get(pk=folder.pk), context={"request": request}).data)


class DocumentViewSet(mixins.RetrieveModelMixin, GenericViewSet):
    serializer_class = DocumentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    pagination_class = None

    def get_throttles(self):
        if self.action in ("create", "save_copy"):
            self.throttle_scope = "document_upload"
            return [ScopedRateThrottle()]
        return super().get_throttles()

    def get_queryset(self):
        return (
            Document.objects.filter(owner=self.request.user, deleted_at__isnull=True)
            .select_related("owner")
            .prefetch_related(Prefetch("shares", queryset=DocumentShare.objects.select_related("case", "shared_with")))
        )

    def list(self, request):
        qs = self.get_queryset()
        folder = request.query_params.get("folder")
        if folder:
            qs = qs.filter(folder_id=folder)
        return Response(self.get_serializer(qs, many=True).data)

    def create(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": ["Choose a file to upload."]})
        folder_id = request.data.get("folder_id")
        if folder_id:
            folder = get_object_or_404(Folder, pk=folder_id, owner=request.user)
        else:
            folder = services.folder_of_type(request.user, services.OTHER)
        try:
            document = services.create_document(request.user, upload, folder, request.data.get("name"), request)
        except services.QuotaExceeded:
            return quota_response()
        return Response(self.get_serializer(self.get_queryset().get(pk=document.pk)).data, status=201)

    def partial_update(self, request, pk=None):
        document = self.get_object()
        changed = []
        if "name" in request.data:
            document.name = services.clean_name(request.data["name"])
            changed.append(DocumentEvent.Action.RENAME)
        if "folder_id" in request.data:
            document.folder = get_object_or_404(Folder, pk=request.data["folder_id"], owner=request.user)
            changed.append(DocumentEvent.Action.MOVE)
        document.save()
        for item in changed:
            services.record(document, request.user, item, request=request)
        return Response(self.get_serializer(document).data)

    def destroy(self, request, pk=None):
        services.soft_delete(self.get_object(), request.user, request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        document = Document.objects.filter(pk=pk).first()
        if document is None or not services.can_open(request.user, document):
            raise Http404  # never say whether someone else's file exists
        services.record(document, request.user, DocumentEvent.Action.DOWNLOAD, request=request)
        services.mark_opened(request.user, document)
        inline = request.query_params.get("inline") == "1" and document.content_type in filetypes.INLINE_TYPES
        response = FileResponse(
            document.file.open("rb"), as_attachment=not inline, filename=document.name, content_type=document.content_type
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
        return response

    @action(detail=False, methods=["get"])
    def shared(self, request):
        """Files other people shared with me, grouped by person, then by case. Newest first."""
        shares = (
            DocumentShare.objects.filter(shared_with=request.user, revoked_at__isnull=True, document__deleted_at__isnull=True)
            .select_related("case", "shared_by", "document")
            .order_by("-created_at")
        )
        people = OrderedDict()
        for s in shares:
            if s.shared_by_id not in people:
                people[s.shared_by_id] = {
                    "person": PublicUserSerializer(s.shared_by, context={"request": request}).data,
                    "details": person_details(s.shared_by),
                    "new_count": 0,
                    "cases": OrderedDict(),
                }
            person = people[s.shared_by_id]
            case = person["cases"].setdefault(s.case_id, {"id": s.case_id, "subject": s.case.subject, "documents": []})
            d = s.document
            is_new = s.opened_at is None
            person["new_count"] += is_new
            case["documents"].append(
                {
                    "id": d.pk, "name": d.name, "content_type": d.content_type, "size_bytes": d.size_bytes,
                    "shared_at": s.created_at, "is_new": is_new, "download_url": download_url(d),
                }
            )
        return Response([{**p, "cases": list(p["cases"].values())} for p in people.values()])

    @action(detail=True, methods=["post"], url_path="save-copy")
    def save_copy(self, request, pk=None):
        """Save a file someone shared with me into one of my folders."""
        document = Document.objects.filter(pk=pk).first()
        if document is None or document.owner_id == request.user.pk or not services.can_open(request.user, document):
            raise Http404
        folder_id = request.data.get("folder_id")
        if folder_id:
            folder = get_object_or_404(Folder, pk=folder_id, owner=request.user, hidden_at__isnull=True)
        else:
            folder = services.folder_of_type(request.user, services.OTHER)
        try:
            copy = services.save_copy(request.user, document, folder, request=request)
        except services.QuotaExceeded:
            return quota_response()
        return Response(self.get_serializer(self.get_queryset().get(pk=copy.pk)).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="shares")
    def add_share(self, request, pk=None):
        from apps.messaging.views import post_file_message

        document = self.get_object()
        case_id = request.data.get("case_id")
        case = cases_for(request.user).filter(pk=case_id).first() if str(case_id or "").isdigit() else None
        services.check_case_for_sharing(request.user, case)
        if not case.messaging_open:
            raise ValidationError({"case_id": ["Files can only be shared on an active case."]})
        if services.active_share(document, case):
            return Response({"detail": "This file is already shared on that case."}, status=status.HTTP_409_CONFLICT)
        message = post_file_message(case, request.user, document, request.data.get("note", ""), request)
        item = services.active_share(document, case)
        item.message = message
        item.save(update_fields=["message"])
        return Response(ShareSerializer(item).data, status=201)

    @action(detail=True, methods=["delete"], url_path=r"shares/(?P<share_id>\d+)")
    def remove_share(self, request, pk=None, share_id=None):
        document = self.get_object()
        item = get_object_or_404(DocumentShare, pk=share_id, document=document, revoked_at__isnull=True)
        services.revoke(item, request.user, request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CaseDocumentsView(generics.GenericAPIView):
    """Every file shared on a case, by either person."""

    def get(self, request, case_pk):
        case = get_case_for_participant(request.user, case_pk)
        docs = services.documents_on_case(case)
        return Response(
            [
                {
                    "id": d.pk, "name": d.name, "content_type": d.content_type, "size_bytes": d.size_bytes,
                    "shared_by": {"id": d.owner.pk, "first_name": d.owner.first_name, "last_name": d.owner.last_name},
                    "is_owner": d.owner_id == request.user.pk, "download_url": download_url(d), "created_at": d.created_at,
                }
                for d in docs
            ]
        )
