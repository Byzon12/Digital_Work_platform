from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from apps.administration.totp import verify_code
from apps.administration.models import AdminAccountSecurityState
from .serializers import RegistrationSerializer, UserSerializer
from .serializers import PasswordChangeSerializer

class RegisterView(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [permissions.AllowAny]

class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_object(self):
        return self.request.user


class PasswordChangeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account_password"

    def post(self, request):
        if request.user.is_staff and not verify_code(request.user.username, str(request.data.get("otp", ""))):
            return Response({"detail": "Enter a valid administrator authenticator code."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        if request.user.is_staff:
            session_state, _ = AdminAccountSecurityState.objects.get_or_create(user=request.user)
            session_state.session_version += 1
            session_state.save(update_fields=["session_version", "updated_at"])
        outstanding_tokens = OutstandingToken.objects.filter(user=request.user, expires_at__gt=timezone.now())
        for outstanding in outstanding_tokens.iterator():
            BlacklistedToken.objects.get_or_create(token=outstanding)
        return Response({"detail": "Password changed. Sign in again on your devices."}, status=status.HTTP_200_OK)

