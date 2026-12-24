from django.urls import path
from .views import MeView, RegisterView

urlpatterns = [path("auth/register/", RegisterView.as_view()), path("me/", MeView.as_view())]

