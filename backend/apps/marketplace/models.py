from django.conf import settings
from django.db import models
from apps.organizations.models import Organization

class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name

class WorkListing(models.Model):
    class PaymentModel(models.TextChoices):
        HOURLY = "hourly", "Hourly"
        FIXED = "fixed", "Fixed price"

    class TrackingMethod(models.TextChoices):
        ACTIVE_TIME = "active_time", "DWP active-time tracking"
        AGREED_DURATION = "agreed_duration", "Agreed task duration"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_REVIEW = "pending_review", "Pending admin review"
        OPEN = "open", "Open"
        REJECTED = "rejected", "Rejected"
        PAUSED = "paused", "Paused"
        CLOSED = "closed", "Closed"
    class CloseReason(models.TextChoices):
        CAPACITY = "capacity", "Applicant capacity reached"
        HEADCOUNT = "headcount", "Required worker headcount reached"
        EMPLOYER = "employer", "Closed by employer"
    class AccessMode(models.TextChoices):
        APPLICATION = "application", "Open applications"
        MANAGED = "managed", "Managed assignment"
        HYBRID = "hybrid", "Applications and managed assignment"
    class WorkMode(models.TextChoices):
        REMOTE = "remote", "Remote"
        ONSITE = "onsite", "On site"
        HYBRID = "hybrid", "Hybrid"
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="listings")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="created_listings")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="listings")
    title = models.CharField(max_length=200)
    description = models.TextField()
    requirements = models.TextField(blank=True)
    task_guidelines = models.TextField(blank=True)
    compensation_minor = models.PositiveBigIntegerField(help_text="Amount in the currency's minor unit")
    per_worker_budget_minor = models.PositiveBigIntegerField(null=True, blank=True)
    performance_bonus_budget_minor = models.PositiveBigIntegerField(default=0, help_text="Optional funded error-free performance bonus per worker")
    max_applicants = models.PositiveIntegerField(null=True, blank=True)
    required_workers = models.PositiveIntegerField(default=1)
    device_requirements = models.JSONField(default=dict, blank=True)
    payment_model = models.CharField(max_length=12, choices=PaymentModel.choices, default=PaymentModel.FIXED)
    hourly_rate_minor = models.PositiveBigIntegerField(null=True, blank=True)
    estimated_duration_hours = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    max_payable_hours = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    tracking_method = models.CharField(max_length=20, choices=TrackingMethod.choices, default=TrackingMethod.ACTIVE_TIME)
    allow_copy = models.BooleanField(default=True)
    allow_paste = models.BooleanField(default=True)
    currency = models.CharField(max_length=3, default="KES")
    access_mode = models.CharField(max_length=20, choices=AccessMode.choices, default=AccessMode.HYBRID)
    work_mode = models.CharField(max_length=12, choices=WorkMode.choices, default=WorkMode.REMOTE)
    address = models.CharField(max_length=400, blank=True)
    building = models.CharField(max_length=180, blank=True)
    instructions = models.CharField(max_length=800, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    location = models.CharField(max_length=180, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    close_reason = models.CharField(max_length=16, choices=CloseReason.choices, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "category", "created_at"], name="marketplace_status_a251af_idx")]
    def __str__(self): return self.title

