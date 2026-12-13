from django.db.models import Avg, Count
from rest_framework import serializers

from apps.accounts.serializers import PublicUserSerializer
from apps.lawyers.models import LawyerProfile, LegalField

from .models import CaseRequest


class CaseRequestSerializer(serializers.ModelSerializer):
    client = PublicUserSerializer(read_only=True)
    lawyer = PublicUserSerializer(read_only=True)
    lawyer_profile_id = serializers.PrimaryKeyRelatedField(
        queryset=LawyerProfile.objects.filter(verification_status=LawyerProfile.Verification.VERIFIED),
        write_only=True,
        help_text="The id from the lawyer search results.",
    )
    legal_field = serializers.PrimaryKeyRelatedField(
        queryset=LegalField.objects.all(), required=False, allow_null=True
    )
    client_rating = serializers.SerializerMethodField()
    messaging_open = serializers.BooleanField(read_only=True)
    my_review_submitted = serializers.SerializerMethodField()
    unread_messages = serializers.SerializerMethodField()

    class Meta:
        model = CaseRequest
        fields = [
            "id",
            "client",
            "lawyer",
            "lawyer_profile_id",
            "subject",
            "description",
            "legal_field",
            "status",
            "status_note",
            "decline_reason",
            "messaging_open",
            "client_rating",
            "my_review_submitted",
            "unread_messages",
            "created_at",
            "updated_at",
            "responded_at",
            "completed_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "status_note",
            "decline_reason",
            "created_at",
            "updated_at",
            "responded_at",
            "completed_at",
        ]

    def validate_lawyer_profile_id(self, profile):
        if not profile.user.is_active:
            raise serializers.ValidationError("This lawyer is not available.")
        request = self.context["request"]
        if profile.user_id == request.user.pk:
            raise serializers.ValidationError("You cannot send a request to yourself.")
        return profile

    def validate(self, attrs):
        request = self.context["request"]
        profile = attrs.get("lawyer_profile_id")
        if profile and CaseRequest.objects.filter(
            client=request.user, lawyer=profile.user, status=CaseRequest.Status.PENDING
        ).exists():
            raise serializers.ValidationError(
                {"lawyer_profile_id": "You already have a pending request with this lawyer."}
            )
        return attrs

    def create(self, validated_data):
        profile = validated_data.pop("lawyer_profile_id")
        return CaseRequest.objects.create(lawyer=profile.user, **validated_data)

    def get_client_rating(self, obj):
        """The client's rating from other lawyers, shown to the lawyer deciding on a request."""
        request = self.context.get("request")
        if not request or request.user.pk != obj.lawyer_id:
            return None
        stats = obj.client.reviews_received.aggregate(avg=Avg("rating"), count=Count("id"))
        return {"average": round(stats["avg"], 2) if stats["avg"] else None, "count": stats["count"]}

    def get_unread_messages(self, obj):
        """Messages from the other person you have not read yet."""
        if hasattr(obj, "unread_messages"):
            return obj.unread_messages
        request = self.context.get("request")
        if not request:
            return 0
        return obj.messages.filter(read_at__isnull=True).exclude(sender=request.user).count()

    def get_my_review_submitted(self, obj):
        request = self.context.get("request")
        if not request:
            return False
        return obj.reviews.filter(reviewer=request.user).exists()


class StatusNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = CaseRequest
        fields = ["status_note"]


class DeclineSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)
