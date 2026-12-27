from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

class User(AbstractUser):
    class AccountType(models.TextChoices):
        WORKER = "worker", "Worker"
        EMPLOYER = "employer", "Employer"

    display_name = models.CharField(max_length=160, blank=True)
    email = models.EmailField(unique=True)
    account_type = models.CharField(max_length=12, choices=AccountType.choices, default=AccountType.WORKER)
    phone_number = models.CharField(max_length=32, blank=True)
    preferences = models.JSONField(default=dict, blank=True)
    account_session_version = models.PositiveIntegerField(default=1)
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)

    def save(self, *args, **kwargs):
        if not self.display_name:
            self.display_name = self.get_full_name() or self.username
        super().save(*args, **kwargs)


class AccountLoginEvent(models.Model):
    class Outcome(models.TextChoices):
        SUCCESS = "success", "Successful sign in"
        FAILED = "failed", "Failed sign in"

    user = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="account_login_events",
    )
    account_id = models.PositiveBigIntegerField(db_index=True)
    account_type = models.CharField(max_length=12, choices=User.AccountType.choices)
    outcome = models.CharField(max_length=12, choices=Outcome.choices, default=Outcome.SUCCESS)
    remote_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["account_id", "created_at"], name="acct_login_id_created")]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValueError("Account login history is immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Account login history cannot be deleted.")

