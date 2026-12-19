from rest_framework import serializers

from .models import Document, DocumentShare, Folder, FolderType


class FolderTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = FolderType
        fields = ["id", "slug", "name", "description", "icon", "is_system"]


class FolderSerializer(serializers.ModelSerializer):
    folder_type = FolderTypeSerializer(read_only=True)
    is_custom = serializers.BooleanField(read_only=True)
    parent_id = serializers.PrimaryKeyRelatedField(
        source="parent", queryset=Folder.objects.none(), required=False, allow_null=True
    )
    case_id = serializers.IntegerField(required=False, allow_null=True)
    document_count = serializers.IntegerField(read_only=True, default=0)
    hidden = serializers.SerializerMethodField()

    class Meta:
        model = Folder
        fields = ["id", "name", "folder_type", "is_custom", "parent_id", "case_id", "document_count", "hidden", "created_at"]
        read_only_fields = ["id", "created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request is not None and request.user.is_authenticated:
            self.fields["parent_id"].queryset = Folder.objects.filter(owner=request.user)

    def get_hidden(self, obj):
        return obj.hidden_at is not None

    def validate_name(self, value):
        value = value.replace("/", " ").strip()
        if not value:
            raise serializers.ValidationError("A folder needs a name.")
        return value

    def validate_case_id(self, value):
        if value is None:
            return None
        user = self.context["request"].user
        from apps.bookings.views import cases_for

        if not cases_for(user).filter(pk=value).exists():
            raise serializers.ValidationError("That case was not found.")
        return value

    def validate(self, attrs):
        user = self.context["request"].user
        parent = attrs.get("parent", getattr(self.instance, "parent", None))
        name = attrs.get("name", getattr(self.instance, "name", None))
        depth, node = 1, parent
        while node is not None:
            if self.instance is not None and node.pk == self.instance.pk:
                raise serializers.ValidationError({"parent_id": ["A folder can't go inside itself."]})
            depth += 1
            node = node.parent
        if depth > 5:
            raise serializers.ValidationError({"parent_id": ["Folders can be nested at most 5 deep."]})
        clash = Folder.objects.filter(owner=user, parent=parent, name__iexact=name, hidden_at__isnull=True)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError({"name": ["You already have a folder with this name here."]})
        return attrs


class PersonSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()


def download_url(document):
    return f"/api/documents/{document.pk}/download/"


class ShareSerializer(serializers.ModelSerializer):
    shared_with = PersonSerializer(read_only=True)
    case_subject = serializers.CharField(source="case.subject", read_only=True)

    class Meta:
        model = DocumentShare
        fields = ["id", "document_id", "case_id", "case_subject", "shared_with", "message_id", "created_at"]


class DocumentSerializer(serializers.ModelSerializer):
    folder_id = serializers.IntegerField(read_only=True)
    is_owner = serializers.SerializerMethodField()
    shared_with = serializers.SerializerMethodField()
    owner = PersonSerializer(read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "name", "folder_id", "content_type", "size_bytes", "is_owner", "owner", "shared_with",
            "download_url", "created_at", "updated_at",
        ]

    def get_is_owner(self, obj):
        return obj.owner_id == self.context["request"].user.pk

    def get_shared_with(self, obj):
        if obj.owner_id != self.context["request"].user.pk:
            return []
        active = [s for s in obj.shares.all() if s.revoked_at is None]
        return ShareSerializer(active, many=True).data

    def get_download_url(self, obj):
        return download_url(obj)


def attachment_payload(document, case_id):
    """How a file shows inside a chat message. `available` is false once deleted or unshared."""
    if document is None:
        return None
    available = document.deleted_at is None and document.shares.filter(case_id=case_id, revoked_at__isnull=True).exists()
    return {
        "id": document.pk,
        "name": document.name,
        "content_type": document.content_type,
        "size_bytes": document.size_bytes,
        "download_url": download_url(document) if available else None,
        "available": available,
    }
