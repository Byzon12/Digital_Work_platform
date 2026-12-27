from datetime import timedelta

from django.contrib.auth import get_user_model
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tokens import EmailOrUsernameTokenSerializer
from .models import AdminAccountSecurityState, AdminAuditEvent, AdminAuthAttempt
from .totp import verify_code


class AdminTokenSerializer(EmailOrUsernameTokenSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        state, _ = AdminAccountSecurityState.objects.get_or_create(user=user)
        token["admin_session_version"] = state.session_version
        return token

    def validate(self, attrs):
        identifier = attrs.get(self.username_field, "")
        user = get_user_model().objects.filter(username__iexact=identifier).first()
        if user is None:
            user = get_user_model().objects.filter(email__iexact=identifier).first()
        if user is None or not user.is_active or not user.is_staff:
            _record_attempt(user if user and user.is_staff else None, identifier, "failed",
                            "unknown_or_unavailable_account")
            raise AuthenticationFailed("Authorized administrator access is required.")
        attrs[self.username_field] = user.get_username()
        try:
            tokens = super().validate(attrs)
        except AuthenticationFailed:
            _record_attempt(user, identifier, "failed", "credentials_rejected")
            raise
        if not verify_code(user.username, self.initial_data.get("otp", "")):
            _record_attempt(user, identifier, "failed", "mfa_rejected")
            raise AuthenticationFailed("A valid six-digit administrator MFA code is required.")
        access_token = AccessToken(tokens["access"])
        state, _ = AdminAccountSecurityState.objects.get_or_create(user=user)
        access_token["admin_session_version"] = state.session_version
        access_token.set_exp(lifetime=timedelta(hours=1))
        tokens["access"] = str(access_token)
        AdminAuditEvent.objects.create(actor=user, action="auth.login", target_type="admin_session")
        _record_attempt(user, identifier, "success", "mfa_verified")
        return tokens


def _record_attempt(actor, identifier, outcome, reason):
    identifier = str(identifier or "").strip()
    if "@" in identifier:
        local, domain = identifier.rsplit("@", 1)
        hint = f"{local[:1]}***@{domain}" if local else f"***@{domain}"
    else:
        hint = f"{identifier[:1]}***" if identifier else "unknown"
    AdminAuthAttempt.objects.create(actor=actor, identifier_hint=hint[:254], outcome=outcome, reason=reason)
