from django.urls import path
from .views import DWPPasswordResetCompleteView, DWPPasswordResetConfirmView, MeView, PasswordChangeView, RegisterView

urlpatterns = [
    path("auth/register/", RegisterView.as_view()),
    path("me/", MeView.as_view()),
    path("account/password/", PasswordChangeView.as_view(), name="account-password"),
    path("account/password-reset/<uidb64>/<token>/", DWPPasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("account/password-reset/complete/", DWPPasswordResetCompleteView.as_view(), name="account-password-reset-complete"),
]

