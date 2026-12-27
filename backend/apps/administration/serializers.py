from rest_framework import serializers

from .models import AdminAuditEvent, ClientTelemetrySession


class AdminAuditEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", read_only=True)

    class Meta:
        model = AdminAuditEvent
        fields = ["id", "actor", "actor_name", "action", "target_type", "target_id", "reason", "details",
                  "previous_hash", "event_hash", "created_at"]


class ClientTelemetryReportSerializer(serializers.Serializer):
    session_id = serializers.UUIDField()
    platform = serializers.ChoiceField(choices=ClientTelemetrySession.Platform.choices)
    app_version = serializers.RegexField(r"^[A-Za-z0-9.+_-]{1,40}$")
    event_type = serializers.ChoiceField(choices=["heartbeat", "error", "crash"], default="heartbeat")
    uptime_seconds = serializers.IntegerField(min_value=0, max_value=2_678_400, default=0)
    api_latency_ms = serializers.IntegerField(min_value=0, max_value=300_000, required=False, allow_null=True)
    error_type = serializers.RegexField(r"^[A-Za-z][A-Za-z0-9_.-]{0,99}$", required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["event_type"] != "heartbeat" and not attrs.get("error_type"):
            raise serializers.ValidationError({"error_type": "Provide the error class name, without an error message or stack trace."})
        return attrs
