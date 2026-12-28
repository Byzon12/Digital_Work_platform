from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from apps.organizations.models import Organization

class LedgerAccount(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="ledger_accounts")
    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_accounts")
    system_code = models.CharField(max_length=48, blank=True)
    retained_owner_reference = models.CharField(max_length=80, blank=True)
    currency = models.CharField(max_length=3)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [
            models.CheckConstraint(condition=(
                Q(user__isnull=False, organization__isnull=True, system_code="", retained_owner_reference="") |
                Q(user__isnull=True, organization__isnull=False, system_code="", retained_owner_reference="") |
                Q(user__isnull=True, organization__isnull=True, retained_owner_reference="") & ~Q(system_code="") |
                Q(user__isnull=True, organization__isnull=True, system_code="") & ~Q(retained_owner_reference="")
            ), name="ledger_account_has_one_owner"),
            models.UniqueConstraint(fields=["user", "currency"], condition=Q(user__isnull=False), name="unique_user_ledger_currency"),
            models.UniqueConstraint(fields=["organization", "currency"], condition=Q(organization__isnull=False), name="unique_org_ledger_currency"),
            models.UniqueConstraint(fields=["system_code", "currency"], condition=~Q(system_code=""), name="unique_system_ledger_currency"),
            models.UniqueConstraint(fields=["retained_owner_reference", "currency"], condition=~Q(retained_owner_reference=""), name="unique_retained_owner_ledger_currency"),
        ]


class ListingEscrow(models.Model):
    class PaymentMode(models.TextChoices):
        DARAJA = "daraja", "Daraja"
        MOCK = "mock", "Mock simulation"

    class Status(models.TextChoices):
        FUNDING_PENDING = "funding_pending", "Waiting for employer payment"
        FUNDING_FAILED = "funding_failed", "Employer funding failed"
        HELD = "held", "Funded and held"
        PAYOUT_PENDING = "payout_pending", "Worker payout processing"
        PAID = "paid", "Worker paid"
        PAYOUT_FAILED = "payout_failed", "Worker payout failed"
        REFUND_PENDING = "refund_pending", "Employer refund processing"
        REFUNDED = "refunded", "Employer refunded"
        REFUND_FAILED = "refund_failed", "Employer refund failed"
        REVIEW_REQUIRED = "review_required", "Provider reconciliation required"

    listing = models.OneToOneField("marketplace.WorkListing", on_delete=models.PROTECT, related_name="escrow")
    amount_minor = models.PositiveBigIntegerField()
    currency = models.CharField(max_length=3, default="KES")
    employer_phone = models.CharField(max_length=20, blank=True)
    payment_mode = models.CharField(max_length=12, choices=PaymentMode.choices, default=PaymentMode.DARAJA)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.FUNDING_PENDING)
    checkout_request_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    merchant_request_id = models.CharField(max_length=100, blank=True)
    funding_receipt = models.CharField(max_length=100, blank=True)
    payout_conversation_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    payout_reference = models.CharField(max_length=100, blank=True)
    payout_phone = models.CharField(max_length=20, blank=True)
    platform_fee_minor = models.PositiveBigIntegerField(default=0)
    worker_amount_minor = models.PositiveBigIntegerField(default=0)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class ProviderEvent(models.Model):
    provider = models.CharField(max_length=24, default="daraja")
    event_key = models.CharField(max_length=160, unique=True)
    event_type = models.CharField(max_length=48)
    payload = models.JSONField(default=dict)
    processed_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]

class LedgerTransaction(models.Model):
    class Kind(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        WORK_PAYMENT = "work_payment", "Work payment"
        PLATFORM_FEE = "platform_fee", "Platform fee"
        PERFORMANCE_BONUS = "performance_bonus", "Performance bonus"
        WITHDRAWAL = "withdrawal", "Withdrawal"
        REFUND = "refund", "Refund"
        ADJUSTMENT = "adjustment", "Adjustment"
        STAFF_PAYROLL = "staff_payroll", "Administrative staff payroll"
        OPERATIONAL_EXPENSE = "operational_expense", "Operational expense"
    reference = models.CharField(max_length=160, unique=True)
    kind = models.CharField(max_length=24, choices=Kind.choices)
    currency = models.CharField(max_length=3)
    memo = models.CharField(max_length=240, blank=True)
    is_mock = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-created_at"]
    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Ledger transactions are immutable; create a compensating entry.")
        super().save(*args, **kwargs)
    def delete(self, *args, **kwargs):
        raise ValidationError("Ledger transactions cannot be deleted.")

class LedgerEntry(models.Model):
    transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="entries")
    account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="entries")
    debit_minor = models.PositiveBigIntegerField(default=0)
    credit_minor = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=(Q(debit_minor__gt=0, credit_minor=0) | Q(credit_minor__gt=0, debit_minor=0)), name="ledger_entry_is_debit_or_credit")]
        ordering = ["created_at"]
    def clean(self):
        if self.account_id and self.transaction_id and self.account.currency != self.transaction.currency:
            raise ValidationError("Ledger account and transaction currency must match.")
    def save(self, *args, **kwargs):
        self.full_clean()
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Ledger entries are immutable.")
        super().save(*args, **kwargs)
    def delete(self, *args, **kwargs):
        raise ValidationError("Ledger entries cannot be deleted.")


class PerformanceBonusPayment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Processing"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REVIEW_REQUIRED = "review_required", "Needs reconciliation"

    review = models.OneToOneField("work.SubmissionReview", on_delete=models.PROTECT, related_name="bonus_payment")
    assignment = models.OneToOneField("work.Assignment", on_delete=models.PROTECT, related_name="bonus_payment")
    gross_amount_minor = models.PositiveBigIntegerField()
    platform_fee_minor = models.PositiveBigIntegerField(default=0)
    worker_amount_minor = models.PositiveBigIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    payment_reference = models.CharField(max_length=160, blank=True)
    request_reference = models.CharField(max_length=160, unique=True)
    conversation_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
