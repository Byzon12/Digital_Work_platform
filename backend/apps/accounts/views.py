from django.contrib.auth.views import PasswordResetConfirmView
from django.conf import settings
from django.urls import reverse_lazy
from django.views.generic import TemplateView
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from .serializers import InAppNotificationSerializer, RegistrationSerializer, UserSerializer
from .serializers import PasswordChangeSerializer
from .session_security import revoke_all_user_sessions
from .models import InAppNotification
from django.utils import timezone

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
    throttle_classes = [ScopedRateThrottle] if settings.API_THROTTLING_ENABLED else []
    throttle_scope = "account_password"

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        revoke_all_user_sessions(request.user)
        return Response({"detail": "Password changed. Sign in again on your devices."}, status=status.HTTP_200_OK)


class NotificationListView(generics.ListAPIView):
    serializer_class = InAppNotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return InAppNotification.objects.filter(recipient=self.request.user)


class NotificationReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        notification = InAppNotification.objects.filter(recipient=request.user, pk=pk).first()
        if notification is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=["is_read", "read_at"])
        return Response(InAppNotificationSerializer(notification).data)


class DWPPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("account-password-reset-complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        revoke_all_user_sessions(self.user)
        return response


class DWPPasswordResetCompleteView(TemplateView):
    template_name = "accounts/password_reset_complete.html"

