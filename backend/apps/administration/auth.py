from django.contrib.auth import get_user_model
from rest_framework.exceptions import AuthenticationFailed

from apps.accounts.tokens import EmailOrUsernameTokenSerializer
from .models import AdminAuditEvent
from .totp import verify_code


class AdminTokenSerializer(EmailOrUsernameTokenSerializer):
    def validate(self, attrs):
        identifier = attrs.get(self.username_field, "")
        user = get_user_model().objects.filter(username__iexact=identifier).first()
        if user is None:
            user = get_user_model().objects.filter(email__iexact=identifier).first()
        if user is None or not user.is_active or not user.is_staff:
            raise AuthenticationFailed("Authorized administrator access is required.")
        attrs[self.username_field] = user.get_username()
        tokens = super().validate(attrs)
        if not verify_code(user.username, self.initial_data.get("otp", "")):
            raise AuthenticationFailed("A valid six-digit administrator MFA code is required.")
        AdminAuditEvent.objects.create(actor=user, action="auth.login", target_type="admin_session")
        return tokens
