from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.administration.totp import provisioning_secret


class Command(BaseCommand):
    help = "Print an administrator's TOTP enrollment secret for an authorized staff account."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        username = options["username"]
        user = get_user_model().objects.filter(username__iexact=username, is_staff=True, is_active=True).first()
        if not user:
            raise CommandError("An active staff user with that username was not found.")
        if not settings.ADMIN_MFA_MASTER_KEY:
            raise CommandError("Set ADMIN_MFA_MASTER_KEY in the environment before provisioning MFA.")
        secret = provisioning_secret(user.username)
        self.stdout.write(f"Account: {user.email or user.username}")
        self.stdout.write(f"TOTP secret: {secret}")
        self.stdout.write(f"otpauth://totp/Digital%20Work%20Platform:{user.username}?secret={secret}&issuer=Digital%20Work%20Platform&algorithm=SHA1&digits=6&period=30")
