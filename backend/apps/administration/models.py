from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError


class AdminAuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="admin_audit_events")
    action = models.CharField(max_length=80)
    target_type = models.CharField(max_length=80)
    target_id = models.CharField(max_length=80, blank=True)
    reason = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Administrative audit events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Administrative audit events cannot be deleted.")


class AdminAuthAttempt(models.Model):
    class Outcome(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="admin_auth_attempts")
    identifier_hint = models.CharField(max_length=254)
    outcome = models.CharField(max_length=12, choices=Outcome.choices, db_index=True)
    reason = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Authentication events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Authentication events cannot be deleted.")


class ClientTelemetrySession(models.Model):
    class Platform(models.TextChoices):
        WEB = "web", "Web"
        ANDROID = "android", "Android"
        IOS = "ios", "iOS"

    class AccountType(models.TextChoices):
        WORKER = "worker", "Worker"
        EMPLOYER = "employer", "Employer"

    session_id = models.UUIDField(primary_key=True, editable=False)
    platform = models.CharField(max_length=12, choices=Platform.choices)
    account_type = models.CharField(max_length=12, choices=AccountType.choices)
    app_version = models.CharField(max_length=40)
    started_at = models.DateTimeField()
    last_seen_at = models.DateTimeField(db_index=True)
    uptime_seconds = models.PositiveIntegerField(default=0)
    api_latency_ms = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["platform", "account_type", "last_seen_at"], name="ct_platform_role_seen"),
        ]


class ClientTelemetryEvent(models.Model):
    class EventType(models.TextChoices):
        ERROR = "error", "Client error"
        CRASH = "crash", "Client crash"

    session = models.ForeignKey(ClientTelemetrySession, on_delete=models.CASCADE, related_name="events")
    platform = models.CharField(max_length=12, choices=ClientTelemetrySession.Platform.choices)
    account_type = models.CharField(max_length=12, choices=ClientTelemetrySession.AccountType.choices)
    app_version = models.CharField(max_length=40)
    event_type = models.CharField(max_length=12, choices=EventType.choices, db_index=True)
    error_type = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
