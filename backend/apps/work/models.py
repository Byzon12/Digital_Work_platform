from django.conf import settings
from django.core.exceptions import ValidationError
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
    available_devices = models.JSONField(default=list, blank=True)
    payout_phone = models.CharField(max_length=20, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["listing", "worker"], name="unique_worker_application")]
        ordering = ["-created_at"]

class TaskVisibility(models.Model):
    worker = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    hide_completed = models.BooleanField(default=False)
    hidden = models.ManyToManyField("Assignment", blank=True, related_name="+")
    restored = models.ManyToManyField("Assignment", blank=True, related_name="+")


class Assignment(models.Model):
    travel_state = models.CharField(max_length=16, default="assigned")
    arrived_at = models.DateTimeField(null=True, blank=True)
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUBMITTED = "submitted", "Submitted"
        REVISION = "revision", "Revision requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        RETURNED = "returned", "Returned by worker"
        CANCELLED = "cancelled", "Cancelled"
        DISPUTED = "disputed", "Disputed"
    class PaymentStatus(models.TextChoices):
        NOT_DUE = "not_due", "Not due"
        PENDING = "pending", "Awaiting payment"
        FAILED = "failed", "Payment failed; reconciliation needed"
        PAID = "paid", "Payment recorded"
        REVIEW_REQUIRED = "review_required", "Payment reconciliation required"
    listing = models.ForeignKey(WorkListing, on_delete=models.PROTECT, related_name="assignments")
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="assignments")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="made_assignments")
    application = models.OneToOneField(Application, null=True, blank=True, on_delete=models.PROTECT, related_name="assignment")
    payout_phone = models.CharField(max_length=20, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.NOT_DUE)
    payment_reference = models.CharField(max_length=160, blank=True)
    payout_request_reference = models.CharField(max_length=160, blank=True)
    payout_conversation_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    payout_amount_minor = models.PositiveBigIntegerField(default=0)
    platform_fee_minor = models.PositiveBigIntegerField(default=0)
    worker_amount_minor = models.PositiveBigIntegerField(default=0)
    payment_updated_at = models.DateTimeField(null=True, blank=True)
    payment_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                           related_name="recorded_work_payments")
    terms_snapshot = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["listing", "worker"], name="unique_listing_assignment_worker")]
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values_list("terms_snapshot", flat=True).first()
            if previous and self.terms_snapshot != previous:
                raise ValidationError("Accepted assignment terms are immutable.")
        super().save(*args, **kwargs)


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


class SubmissionReview(models.Model):
    class Classification(models.TextChoices):
        NO_ERRORS = "no_errors", "No errors"
        HUMAN_ERROR = "human_error", "Human errors"
        MINOR = "minor", "Minor errors"
        SIMPLE = "simple", "Simple errors"
        MODERATE = "moderate", "Moderate errors"
        MAJOR = "major", "Major errors"

    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        REVISION = "revision", "Revision requested"
        REJECTED = "rejected", "Rejected"

    submission = models.OneToOneField(Submission, on_delete=models.PROTECT, related_name="review")
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="quality_reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="work_reviews")
    classification = models.CharField(max_length=16, choices=Classification.choices)
    quality_score = models.PositiveSmallIntegerField()
    decision = models.CharField(max_length=12, choices=Decision.choices)
    feedback = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def clean(self):
        if self.submission_id and self.assignment_id and self.submission.assignment_id != self.assignment_id:
            raise ValidationError({"assignment": "The reviewed submission must belong to this assignment."})
        fixed_scores = {
            self.Classification.NO_ERRORS: (100, 100),
            self.Classification.MINOR: (75, 75),
            self.Classification.SIMPLE: (65, 65),
            self.Classification.MODERATE: (40, 40),
        }
        if self.classification in fixed_scores and self.quality_score != fixed_scores[self.classification][0]:
            raise ValidationError({"quality_score": "This error classification has a standardized quality score."})
        if self.classification == self.Classification.HUMAN_ERROR and not 90 <= self.quality_score <= 99:
            raise ValidationError({"quality_score": "Human errors must be rated from 90% through 99%."})
        if self.classification == self.Classification.MAJOR and not 0 <= self.quality_score < 20:
            raise ValidationError({"quality_score": "Major errors must be rated below 20%."})

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Submission reviews are immutable; create a review for the next submission revision.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Submission reviews cannot be deleted.")


class ReturnedWorkCase(models.Model):
    class Status(models.TextChoices):
        UNRESOLVED = "unresolved", "Unresolved"
        OFFERED = "offered", "Offered to original worker"
        RESOLVED = "resolved", "Resolved"
        REASSIGNED = "reassigned", "Reassigned"
        ESCALATED = "escalated", "Escalated to DWP"

    assignment = models.OneToOneField(Assignment, on_delete=models.PROTECT, related_name="return_case")
    reason = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.UNRESOLVED)
    employer_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]


class ReturnedWorkEvent(models.Model):
    case = models.ForeignKey(ReturnedWorkCase, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=24)
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Returned-work history is immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Returned-work history cannot be deleted.")

class AssignmentMessage(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    body = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)


class AssignmentEvent(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    from_status = models.CharField(max_length=12, blank=True)
    to_status = models.CharField(max_length=12)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["created_at"]



class Attendance(models.Model):
    assignment = models.ForeignKey(Assignment, related_name="attendance", on_delete=models.PROTECT)
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["started_at"]
        constraints = [
            models.UniqueConstraint(fields=["worker"], condition=models.Q(ended_at=None),
                                    name="one_open_attendance_per_worker"),
        ]
