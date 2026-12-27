from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import AccountLoginEvent

class EmailOrUsernameTokenSerializer(TokenObtainPairSerializer):
    expected_account_type = None

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["account_session_version"] = user.account_session_version
        return token

    def validate(self, attrs):
        identifier = attrs.get(self.username_field, "")
        user = get_user_model().objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier)).first()
        if user is None:
            raise AuthenticationFailed("No active account found with the given credentials")
        if self.expected_account_type and user.account_type != self.expected_account_type:
            if not user.is_staff and user.account_type in {"worker", "employer"}:
                self._record_account_login(user, "failed")
            raise AuthenticationFailed("This account belongs to the other portal. Choose the matching account type.")
        attrs[self.username_field] = user.get_username()
        if not user.is_staff and user.account_type in {"worker", "employer"}:
            try:
                tokens = super().validate(attrs)
            except AuthenticationFailed:
                self._record_account_login(user, "failed")
                raise
            self._record_account_login(user, "success")
            return tokens
        tokens = super().validate(attrs)
        return tokens

    def _record_account_login(self, user, outcome):
        request = self.context.get("request")
        remote_address = request.META.get("REMOTE_ADDR") if request else None
        try:
            import ipaddress
            if remote_address:
                remote_address = str(ipaddress.ip_address(remote_address))
        except ValueError:
            remote_address = None
        AccountLoginEvent.objects.create(
            user=user,
            account_id=user.pk,
            account_type=user.account_type,
            outcome=outcome,
            remote_address=remote_address,
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request else ""),
        )

class WorkerTokenSerializer(EmailOrUsernameTokenSerializer):
    expected_account_type = "worker"

class EmployerTokenSerializer(EmailOrUsernameTokenSerializer):
    expected_account_type = "employer"
