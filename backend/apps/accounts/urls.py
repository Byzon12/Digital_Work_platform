from django.urls import path
from .views import MeView, PasswordChangeView, RegisterView

urlpatterns = [
    path("auth/register/", RegisterView.as_view()),
    path("me/", MeView.as_view()),
    path("account/password/", PasswordChangeView.as_view(), name="account-password"),
]

