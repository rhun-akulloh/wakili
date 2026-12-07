from rest_framework import serializers

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()
    reviewer_role = serializers.CharField(source="reviewer.role", read_only=True)

    class Meta:
        model = Review
        fields = ["id", "case", "reviewer", "reviewer_name", "reviewer_role", "reviewee", "rating", "comment", "created_at"]
        read_only_fields = ["id", "case", "reviewer", "reviewee", "created_at"]

    def get_reviewer_name(self, obj):
        # Show first name and last initial only, to protect clients' privacy.
        last = obj.reviewer.last_name[:1]
        return f"{obj.reviewer.first_name} {last}.".strip() if last else obj.reviewer.first_name
