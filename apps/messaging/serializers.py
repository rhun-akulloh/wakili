from rest_framework import serializers

from .models import Message


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["id", "case", "sender", "body", "created_at", "read_at"]
        read_only_fields = ["id", "case", "sender", "created_at", "read_at"]

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Message cannot be empty.")
        return value


def message_payload(message):
    """Plain dict used by the event stream (no request context needed)."""
    return {
        "id": message.id,
        "case": message.case_id,
        "sender": message.sender_id,
        "body": message.body,
        "created_at": message.created_at.isoformat(),
        "read_at": message.read_at.isoformat() if message.read_at else None,
    }
