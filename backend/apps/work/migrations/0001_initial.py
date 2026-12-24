from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [("marketplace", "0001_initial"), ("accounts", "0001_initial")]
    operations = [
        migrations.CreateModel(name="Application", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("proposal", models.TextField(blank=True)), ("status", models.CharField(choices=[("pending", "Pending"), ("accepted", "Accepted"), ("declined", "Declined"), ("withdrawn", "Withdrawn")], default="pending", max_length=12)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("listing", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="applications", to="marketplace.worklisting")),
            ("worker", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="work_applications", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-created_at"]}),
        migrations.AddConstraint(model_name="application", constraint=models.UniqueConstraint(fields=("listing", "worker"), name="unique_worker_application")),
        migrations.CreateModel(name="Assignment", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("status", models.CharField(choices=[("active", "Active"), ("submitted", "Submitted"), ("revision", "Revision requested"), ("approved", "Approved"), ("cancelled", "Cancelled"), ("disputed", "Disputed")], default="active", max_length=12)),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("application", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="assignment", to="work.application")),
            ("assigned_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="made_assignments", to=settings.AUTH_USER_MODEL)),
            ("listing", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="marketplace.worklisting")),
            ("worker", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.AddConstraint(model_name="assignment", constraint=models.UniqueConstraint(fields=("listing", "worker"), name="unique_listing_assignment_worker")),
        migrations.CreateModel(name="Submission", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("message", models.TextField()), ("deliverable_url", models.URLField(blank=True)), ("revision_number", models.PositiveIntegerField(default=1)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="submissions", to="work.assignment")),
            ("worker", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="submissions", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-created_at"]}),
        migrations.AddConstraint(model_name="submission", constraint=models.UniqueConstraint(fields=("assignment", "revision_number"), name="unique_assignment_revision")),
        migrations.CreateModel(name="AssignmentEvent", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("from_status", models.CharField(blank=True, max_length=12)), ("to_status", models.CharField(max_length=12)),
            ("note", models.TextField(blank=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="work.assignment")),
        ], options={"ordering": ["created_at"]}),
    ]
