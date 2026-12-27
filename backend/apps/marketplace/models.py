from django.conf import settings
from django.db import models
from apps.organizations.models import Organization

class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name

class WorkListing(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_REVIEW = "pending_review", "Pending admin review"
        OPEN = "open", "Open"
        REJECTED = "rejected", "Rejected"
        PAUSED = "paused", "Paused"
        CLOSED = "closed", "Closed"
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
    compensation_minor = models.PositiveBigIntegerField(help_text="Amount in the currency's minor unit")
    currency = models.CharField(max_length=3, default="KES")
    access_mode = models.CharField(max_length=20, choices=AccessMode.choices, default=AccessMode.HYBRID)
    work_mode = models.CharField(max_length=12, choices=WorkMode.choices, default=WorkMode.REMOTE)
    location = models.CharField(max_length=180, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "category", "created_at"], name="marketplace_status_a251af_idx")]
    def __str__(self): return self.title

