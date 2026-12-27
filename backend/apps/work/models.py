from django.conf import settings
from django.db import models
from apps.marketplace.models import WorkListing

class Application(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
    listing = models.ForeignKey(WorkListing, on_delete=models.PROTECT, related_name="applications")
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="work_applications")
    proposal = models.TextField(blank=True)
    payout_phone = models.CharField(max_length=20, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["listing", "worker"], name="unique_worker_application")]
        ordering = ["-created_at"]

class Assignment(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUBMITTED = "submitted", "Submitted"
        REVISION = "revision", "Revision requested"
        APPROVED = "approved", "Approved"
        RETURNED = "returned", "Returned by worker"
        CANCELLED = "cancelled", "Cancelled"
        DISPUTED = "disputed", "Disputed"
    class PaymentStatus(models.TextChoices):
        NOT_DUE = "not_due", "Not due"
        PENDING = "pending", "Awaiting payment"
        FAILED = "failed", "Payment failed; reconciliation needed"
        PAID = "paid", "Payment recorded"
    listing = models.ForeignKey(WorkListing, on_delete=models.PROTECT, related_name="assignments")
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="assignments")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="made_assignments")
    application = models.OneToOneField(Application, null=True, blank=True, on_delete=models.PROTECT, related_name="assignment")
    payout_phone = models.CharField(max_length=20, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    payment_status = models.CharField(max_length=12, choices=PaymentStatus.choices, default=PaymentStatus.NOT_DUE)
    payment_reference = models.CharField(max_length=160, blank=True)
    payment_updated_at = models.DateTimeField(null=True, blank=True)
    payment_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                           related_name="recorded_work_payments")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["listing", "worker"], name="unique_listing_assignment_worker")]
        ordering = ["-created_at"]


class TaskingWorkspace(models.Model):
    class ConsentStatus(models.TextChoices):
        PENDING = "pending", "Pending consent"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    class TrackingState(models.TextChoices):
        STOPPED = "stopped", "Stopped"
        PAUSED = "paused", "Paused"
        RUNNING = "running", "Running"

    assignment = models.OneToOneField(Assignment, on_delete=models.PROTECT, related_name="tasking")
    consent_status = models.CharField(max_length=12, choices=ConsentStatus.choices, default=ConsentStatus.PENDING)
    consent_version = models.CharField(max_length=24, default="worker-tasking-v1")
    consent_at = models.DateTimeField(null=True, blank=True)
    draft = models.JSONField(default=dict, blank=True)
    active_time_seconds = models.PositiveIntegerField(default=0)
    tracking_state = models.CharField(max_length=12, choices=TrackingState.choices, default=TrackingState.STOPPED)
    session_id = models.UUIDField(null=True, blank=True, unique=True)
    last_heartbeat_at = models.DateTimeField(null=True, blank=True)
    last_heartbeat_visible = models.BooleanField(default=False)
    last_heartbeat_focused = models.BooleanField(default=False)
    return_reason = models.TextField(blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class TaskingAttachment(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="tasking_attachments")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    file = models.FileField(upload_to="tasking/%Y/%m/")
    file_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True)
    size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class TaskingActivityEvent(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="tasking_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    event_type = models.CharField(max_length=32)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

class Submission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="submissions")
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="submissions")
    message = models.TextField()
    deliverable_url = models.URLField(blank=True)
    attachments = models.ManyToManyField(TaskingAttachment, blank=True, related_name="submissions")
    revision_number = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["assignment", "revision_number"], name="unique_assignment_revision")]

class AssignmentEvent(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    from_status = models.CharField(max_length=12, blank=True)
    to_status = models.CharField(max_length=12)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["created_at"]

