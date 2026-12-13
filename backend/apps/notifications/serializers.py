from rest_framework import serializers

from .models import Notification


def notification_payload(n):
    """Plain dict, shared by the list endpoint and the event stream."""
    actor = n.actor
    return {
        "id": n.id,
        "kind": n.kind,
        "title": n.title,
        "preview": n.preview,
        "count": n.count,
        "case": n.case_id,
        "message": n.message_id,
        "actor": (
            {
                "id": actor.id,
                "first_name": actor.first_name,
                "last_name": actor.last_name,
                "photo": actor.photo.url if actor.photo else None,
            }
            if actor
            else None
        ),
        "created_at": n.created_at.isoformat(),
        "read_at": n.read_at.isoformat() if n.read_at else None,
    }


class MarkReadSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), required=False, max_length=500)
    case = serializers.IntegerField(required=False)

