from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    class AccountType(models.TextChoices):
        WORKER = "worker", "Worker"
        EMPLOYER = "employer", "Employer"

    display_name = models.CharField(max_length=160, blank=True)
    email = models.EmailField(unique=True)
    account_type = models.CharField(max_length=12, choices=AccountType.choices, default=AccountType.WORKER)
    phone_number = models.CharField(max_length=32, blank=True)
    preferences = models.JSONField(default=dict, blank=True)

    def save(self, *args, **kwargs):
        if not self.display_name:
            self.display_name = self.get_full_name() or self.username
        super().save(*args, **kwargs)

