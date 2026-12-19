from rest_framework import serializers

from apps.documents.serializers import attachment_payload

from .models import Message


class MessageSerializer(serializers.ModelSerializer):
    document = serializers.SerializerMethodField()
    document_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Message
        fields = ["id", "case", "sender", "body", "document", "document_id", "created_at", "read_at"]
        read_only_fields = ["id", "case", "sender", "created_at", "read_at"]
        extra_kwargs = {"body": {"required": False, "allow_blank": True}}

    def get_document(self, obj):
        return attachment_payload(obj.document, obj.case_id)

    def validate(self, attrs):
        request = self.context.get("request")
        has_file = bool(request and request.FILES.get("file")) or attrs.get("document_id")
        attrs["body"] = (attrs.get("body") or "").strip()
        if not attrs["body"] and not has_file:
            raise serializers.ValidationError({"body": ["Message cannot be empty."]})
        return attrs


def message_payload(message):
    """Plain dict used by the event stream (no request context needed)."""
    return {
        "id": message.id,
        "case": message.case_id,
        "sender": message.sender_id,
        "body": message.body,
        "document": attachment_payload(message.document, message.case_id),
        "created_at": message.created_at.isoformat(),
        "read_at": message.read_at.isoformat() if message.read_at else None,
    }
