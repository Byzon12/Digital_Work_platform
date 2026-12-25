from rest_framework import serializers

from .models import AdminAuditEvent


class AdminAuditEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", read_only=True)

    class Meta:
        model = AdminAuditEvent
        fields = ["id", "actor", "actor_name", "action", "target_type", "target_id", "reason", "details", "created_at"]
