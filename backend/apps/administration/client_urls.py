from django.urls import path

from .views import ClientTelemetryView

urlpatterns = [path("client-telemetry/", ClientTelemetryView.as_view(), name="client-telemetry")]
