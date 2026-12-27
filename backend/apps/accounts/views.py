from django.contrib.auth.views import PasswordResetConfirmView
from django.urls import reverse_lazy
from django.views.generic import TemplateView
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from .serializers import RegistrationSerializer, UserSerializer
from .serializers import PasswordChangeSerializer
from .session_security import revoke_all_user_sessions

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
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        revoke_all_user_sessions(request.user)
        return Response({"detail": "Password changed. Sign in again on your devices."}, status=status.HTTP_200_OK)


class DWPPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("account-password-reset-complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        revoke_all_user_sessions(self.user)
        return response


class DWPPasswordResetCompleteView(TemplateView):
    template_name = "accounts/password_reset_complete.html"

