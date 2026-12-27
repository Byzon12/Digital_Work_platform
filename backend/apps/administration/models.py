import hashlib
import json

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone


ADMIN_ROLE_CHOICES = [
    ("support_admin", "Support Admin"),
    ("finance_admin", "Finance Admin"),
    ("security_admin", "Security Admin"),
    ("system_admin", "System Administrator"),
]
ADMIN_PERMISSION_ACTIONS = [(action, action.title()) for action in ("view", "create", "update", "delete", "approve", "export")]


class AdminAuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="admin_audit_events")
    action = models.CharField(max_length=80)
    target_type = models.CharField(max_length=80)
    target_id = models.CharField(max_length=80, blank=True)
    reason = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)
    previous_hash = models.CharField(max_length=64, blank=True)
    event_hash = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Administrative audit events are immutable.")
        with transaction.atomic():
            chain, _ = AdminAuditChainState.objects.select_for_update().get_or_create(pk=1)
            self.previous_hash = chain.last_hash
            self.created_at = self.created_at or timezone.now()
            event = {
                "actor_id": self.actor_id,
                "action": self.action,
                "target_type": self.target_type,
                "target_id": self.target_id,
                "reason": self.reason,
                "details": self.details,
                "created_at": self.created_at.isoformat(),
                "previous_hash": self.previous_hash,
            }
            canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), default=str)
            self.event_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            super().save(*args, **kwargs)
            chain.last_hash = self.event_hash
            chain.save(update_fields=["last_hash"])

    def delete(self, *args, **kwargs):
        raise ValidationError("Administrative audit events cannot be deleted.")


class AdminAuditChainState(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    last_hash = models.CharField(max_length=64, blank=True)


class AdminRolePermission(models.Model):
    role = models.CharField(max_length=32, choices=ADMIN_ROLE_CHOICES, db_index=True)
    resource = models.CharField(max_length=48)
    action = models.CharField(max_length=12, choices=ADMIN_PERMISSION_ACTIONS)
    granted = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("role", "resource", "action"), name="admin_role_perm_unique")]
        ordering = ["role", "resource", "action"]


class AdminAccountSecurityState(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="admin_security_state")
    session_version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)


class AdminRoleChangeRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    target = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="admin_role_change_requests")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requested_admin_role_changes")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="approved_admin_role_changes")
    previous_role = models.CharField(max_length=32)
    requested_role = models.CharField(max_length=32)
    reason = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


def verify_admin_audit_chain():
    previous = ""
    checked = 0
    for item in AdminAuditEvent.objects.order_by("pk").iterator():
        event = {
            "actor_id": item.actor_id,
            "action": item.action,
            "target_type": item.target_type,
            "target_id": item.target_id,
            "reason": item.reason,
            "details": item.details,
            "created_at": item.created_at.isoformat(),
            "previous_hash": item.previous_hash,
        }
        canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), default=str)
        expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if item.previous_hash != previous or item.event_hash != expected:
            return {"valid": False, "checked_events": checked, "invalid_event_id": item.pk}
        previous = item.event_hash
        checked += 1
    chain = AdminAuditChainState.objects.filter(pk=1).values_list("last_hash", flat=True).first() or ""
    return {"valid": chain == previous, "checked_events": checked, "invalid_event_id": None if chain == previous else "chain_state"}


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
