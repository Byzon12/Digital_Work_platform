from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from apps.organizations.models import Organization

class LedgerAccount(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_accounts")
    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_accounts")
    currency = models.CharField(max_length=3)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [
            models.CheckConstraint(condition=(Q(user__isnull=False, organization__isnull=True) | Q(user__isnull=True, organization__isnull=False)), name="ledger_account_has_one_owner"),
            models.UniqueConstraint(fields=["user", "currency"], condition=Q(user__isnull=False), name="unique_user_ledger_currency"),
            models.UniqueConstraint(fields=["organization", "currency"], condition=Q(organization__isnull=False), name="unique_org_ledger_currency"),
        ]

class LedgerTransaction(models.Model):
    class Kind(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        WORK_PAYMENT = "work_payment", "Work payment"
        PLATFORM_FEE = "platform_fee", "Platform fee"
        WITHDRAWAL = "withdrawal", "Withdrawal"
        REFUND = "refund", "Refund"
        ADJUSTMENT = "adjustment", "Adjustment"
    reference = models.CharField(max_length=160, unique=True)
    kind = models.CharField(max_length=24, choices=Kind.choices)
    currency = models.CharField(max_length=3)
    memo = models.CharField(max_length=240, blank=True)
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
