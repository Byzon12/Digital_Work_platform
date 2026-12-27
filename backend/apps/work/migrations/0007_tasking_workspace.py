# Generated for assignment task consent, draft recovery, work sessions and deliverables.
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("work", "0006_alter_application_worker_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="assignment",
            name="status",
            field=models.CharField(choices=[("active", "Active"), ("submitted", "Submitted"), ("revision", "Revision requested"), ("approved", "Approved"), ("returned", "Returned by worker"), ("cancelled", "Cancelled"), ("disputed", "Disputed")], default="active", max_length=12),
        ),
        migrations.CreateModel(
            name="TaskingWorkspace",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("consent_status", models.CharField(choices=[("pending", "Pending consent"), ("accepted", "Accepted"), ("declined", "Declined")], default="pending", max_length=12)),
                ("consent_version", models.CharField(default="worker-tasking-v1", max_length=24)),
                ("consent_at", models.DateTimeField(blank=True, null=True)),
                ("draft", models.JSONField(blank=True, default=dict)),
                ("active_time_seconds", models.PositiveIntegerField(default=0)),
                ("tracking_state", models.CharField(choices=[("stopped", "Stopped"), ("paused", "Paused"), ("running", "Running")], default="stopped", max_length=12)),
                ("session_id", models.UUIDField(blank=True, null=True, unique=True)),
                ("last_heartbeat_at", models.DateTimeField(blank=True, null=True)),
                ("last_heartbeat_visible", models.BooleanField(default=False)),
                ("last_heartbeat_focused", models.BooleanField(default=False)),
                ("return_reason", models.TextField(blank=True)),
                ("returned_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assignment", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="tasking", to="work.assignment")),
            ],
        ),
        migrations.CreateModel(
            name="TaskingActivityEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(max_length=32)),
                ("details", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="tasking_events", to="work.assignment")),
            ],
            options={"ordering": ["created_at"]},
        ),
        migrations.CreateModel(
            name="TaskingAttachment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file", models.FileField(upload_to="tasking/%Y/%m/")),
                ("file_name", models.CharField(max_length=255)),
                ("content_type", models.CharField(blank=True, max_length=120)),
                ("size_bytes", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="tasking_attachments", to="work.assignment")),
                ("uploaded_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddField(
            model_name="submission",
            name="attachments",
            field=models.ManyToManyField(blank=True, related_name="submissions", to="work.taskingattachment"),
        ),
    ]
