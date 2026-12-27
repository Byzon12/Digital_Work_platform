from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import AdminAccountSecurityState


class AdminAwareJWTAuthentication(JWTAuthentication):
    """Validate versioned administrator tokens and reject revoked sessions."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        account_version = validated_token.get("account_session_version")
        if account_version is None or account_version != user.account_session_version:
            raise AuthenticationFailed("This account session was revoked. Sign in again.")
        token_version = validated_token.get("admin_session_version")
        if user.is_staff:
            if token_version is None:
                raise AuthenticationFailed("Administrator sessions must be created through the Admin Portal sign-in.")
            current_version = AdminAccountSecurityState.objects.filter(user_id=user.pk).values_list(
                "session_version", flat=True
            ).first()
            if current_version is None or token_version != current_version:
                raise AuthenticationFailed("This administrator session was revoked. Sign in again.")
        elif token_version is not None:
            raise AuthenticationFailed("This administrator account no longer has portal access.")
        return user
