from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenBlacklistView, TokenObtainPairView, TokenRefreshView
from apps.accounts.tokens import EmailOrUsernameTokenSerializer, EmployerTokenSerializer, WorkerTokenSerializer
from .health import healthz

class EmailOrUsernameTokenView(TokenObtainPairView):
    serializer_class = EmailOrUsernameTokenSerializer

class WorkerTokenView(TokenObtainPairView):
    serializer_class = WorkerTokenSerializer

class EmployerTokenView(TokenObtainPairView):
    serializer_class = EmployerTokenSerializer

urlpatterns = [
    path("healthz", healthz, name="healthz"),
    path("healthz/", healthz, name="healthz-slash"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    # Compatibility for clients predating role selection; account_type remains fixed.
    path("api/v1/auth/token/", EmailOrUsernameTokenView.as_view(), name="token_obtain_pair"),
    path("api/v1/auth/worker/token/", WorkerTokenView.as_view(), name="worker_token"),
    path("api/v1/auth/employer/token/", EmployerTokenView.as_view(), name="employer_token"),
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/v1/auth/token/blacklist/", TokenBlacklistView.as_view(), name="token_blacklist"),
    path("api/v1/", include("apps.administration.client_urls")),
    path("api/v1/admin/", include("apps.administration.urls")),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.organizations.urls")),
    path("api/v1/", include("apps.marketplace.urls")),
    path("api/v1/", include("apps.work.urls")),
    path("api/v1/", include("apps.finance.urls")),
]
