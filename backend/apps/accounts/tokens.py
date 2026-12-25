from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

class EmailOrUsernameTokenSerializer(TokenObtainPairSerializer):
    expected_account_type = None

    def validate(self, attrs):
        identifier = attrs.get(self.username_field, "")
        user = get_user_model().objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier)).first()
        if user is None:
            raise AuthenticationFailed("No active account found with the given credentials")
        if self.expected_account_type and user.account_type != self.expected_account_type:
            raise AuthenticationFailed("This account belongs to the other portal. Choose the matching account type.")
        attrs[self.username_field] = user.get_username()
        return super().validate(attrs)

class WorkerTokenSerializer(EmailOrUsernameTokenSerializer):
    expected_account_type = "worker"

class EmployerTokenSerializer(EmailOrUsernameTokenSerializer):
    expected_account_type = "employer"
