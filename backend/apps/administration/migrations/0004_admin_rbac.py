import hashlib
import json

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


DEFAULTS = {
    "support_admin": {
        "dashboard.view", "analytics.view", "workers.view", "workers.update",
        "employers.view", "employers.update", "organizations.view", "organizations.update",
        "organizations.approve", "listings.view", "listings.update", "listings.approve",
        "tasks.view",
        "account_settings.view", "account_settings.update",
    },
    "finance_admin": {
        "dashboard.view", "analytics.view", "transactions.view", "transactions.export",
        "revenue.view", "revenue.export",
        "account_settings.view", "account_settings.update",
    },
    "security_admin": {
        "dashboard.view", "analytics.view", "system_health.view", "live_monitoring.view",
        "security_operations.view",
        "authentication_logs.view", "authentication_logs.export", "audit_logs.view", "audit_logs.export",
        "account_settings.view", "account_settings.update",
    },
    "system_admin": {
        "dashboard.view", "analytics.view", "system_health.view", "live_monitoring.view",
        "infrastructure.view", "database.view", "backups.view",
        "account_settings.view", "account_settings.update",
    },
}


def seed_permissions_and_hash_audit(apps, schema_editor):
    Permission = apps.get_model("administration", "AdminRolePermission")
    for role, grants in DEFAULTS.items():
        for key in grants:
            resource, action = key.split(".", 1)
            Permission.objects.using(schema_editor.connection.alias).get_or_create(
                role=role, resource=resource, action=action, defaults={"granted": True}
            )

    Audit = apps.get_model("administration", "AdminAuditEvent")
    Chain = apps.get_model("administration", "AdminAuditChainState")
    previous = ""
    for item in Audit.objects.using(schema_editor.connection.alias).order_by("pk").iterator():
        event = {
            "actor_id": item.actor_id,
            "action": item.action,
            "target_type": item.target_type,
            "target_id": item.target_id,
            "reason": item.reason,
            "details": item.details,
            "created_at": item.created_at.isoformat(),
            "previous_hash": previous,
        }
        payload = json.dumps(event, sort_keys=True, separators=(",", ":"), default=str)
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        Audit.objects.using(schema_editor.connection.alias).filter(pk=item.pk).update(
            previous_hash=previous, event_hash=digest
        )
        previous = digest
    Chain.objects.using(schema_editor.connection.alias).update_or_create(pk=1, defaults={"last_hash": previous})


class Migration(migrations.Migration):
    dependencies = [
        ("administration", "0003_clienttelemetrysession_clienttelemetryevent"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AdminAuditChainState",
            fields=[
                ("id", models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ("last_hash", models.CharField(blank=True, max_length=64)),
            ],
        ),
        migrations.AddField(
            model_name="adminauditevent",
            name="previous_hash",
            field=models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            model_name="adminauditevent",
            name="event_hash",
            field=models.CharField(blank=True, db_index=True, max_length=64),
        ),
        migrations.AlterField(
            model_name="adminauditevent",
            name="created_at",
            field=models.DateTimeField(db_index=True, default=django.utils.timezone.now),
        ),
        migrations.CreateModel(
            name="AdminRolePermission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("support_admin", "Support Admin"), ("finance_admin", "Finance Admin"), ("security_admin", "Security Admin"), ("system_admin", "System Administrator")], db_index=True, max_length=32)),
                ("resource", models.CharField(max_length=48)),
                ("action", models.CharField(choices=[("view", "View"), ("create", "Create"), ("update", "Update"), ("delete", "Delete"), ("approve", "Approve"), ("export", "Export")], max_length=12)),
                ("granted", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["role", "resource", "action"]},
        ),
        migrations.AddConstraint(
            model_name="adminrolepermission",
            constraint=models.UniqueConstraint(fields=("role", "resource", "action"), name="admin_role_perm_unique"),
        ),
        migrations.CreateModel(
            name="AdminAccountSecurityState",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("session_version", models.PositiveIntegerField(default=1)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="admin_security_state", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="AdminRoleChangeRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("previous_role", models.CharField(max_length=32)),
                ("requested_role", models.CharField(max_length=32)),
                ("reason", models.TextField()),
                ("status", models.CharField(choices=[("pending", "Pending approval"), ("approved", "Approved"), ("rejected", "Rejected")], db_index=True, default="pending", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_admin_role_changes", to=settings.AUTH_USER_MODEL)),
                ("requested_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="requested_admin_role_changes", to=settings.AUTH_USER_MODEL)),
                ("target", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="admin_role_change_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.RunPython(seed_permissions_and_hash_audit, migrations.RunPython.noop),
    ]
