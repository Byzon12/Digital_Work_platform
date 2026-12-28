from django.conf import settings
from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework.throttling import ScopedRateThrottle

from .auth import AdminTokenSerializer
from .views import (
    AdminAuditListView,
    AdminAccountRoleView,
    AdminDashboardAuditView,
    AdminHealthView,
    AdminAuditIntegrityView,
    AdminIAMAccountsView,
    AdminExportView,
    AdminListingActionView,
    AdminListingListView,
    AdminMeView,
    AdminOrganizationActionView,
    AdminOrganizationListView,
    AdminOverviewView,
    AdminRoleChangeDecisionView,
    AdminRoleChangeRequestsView,
    AdminRolePermissionsView,
    AdminSystemOperationsView,
    AdminTaskListView,
    AdminTransactionListView,
    AdminUserActionView,
    AdminUserDetailView,
    AdminUserListView,
    AdminUserSecurityView,
)


class AdminTokenView(TokenObtainPairView):
    serializer_class = AdminTokenSerializer
    throttle_classes = [ScopedRateThrottle] if settings.API_THROTTLING_ENABLED else []
    throttle_scope = "admin_login"


urlpatterns = [
    path("auth/token/", AdminTokenView.as_view(), name="admin-token"),
    path("me/", AdminMeView.as_view(), name="admin-me"),
    path("overview/", AdminOverviewView.as_view(), name="admin-overview"),
    path("users/", AdminUserListView.as_view(), name="admin-users"),
    path("users/<int:pk>/action/", AdminUserActionView.as_view(), name="admin-user-action"),
    path("users/<int:pk>/security/", AdminUserSecurityView.as_view(), name="admin-user-security"),
    path("users/<int:pk>/", AdminUserDetailView.as_view(), name="admin-user-detail"),
    path("organizations/", AdminOrganizationListView.as_view(), name="admin-organizations"),
    path("organizations/<int:pk>/action/", AdminOrganizationActionView.as_view(), name="admin-organization-action"),
    path("listings/", AdminListingListView.as_view(), name="admin-listings"),
    path("listings/<int:pk>/action/", AdminListingActionView.as_view(), name="admin-listing-action"),
    path("tasks/", AdminTaskListView.as_view(), name="admin-tasks"),
    path("transactions/", AdminTransactionListView.as_view(), name="admin-transactions"),
    path("audit-logs/", AdminAuditListView.as_view(), name="admin-audit-logs"),
    path("audit-logs/recent/", AdminDashboardAuditView.as_view(), name="admin-recent-audit"),
    path("system-health/", AdminHealthView.as_view(), name="admin-system-health"),
    path("system-operations/", AdminSystemOperationsView.as_view(), name="admin-system-operations"),
    path("iam/accounts/", AdminIAMAccountsView.as_view(), name="admin-iam-accounts"),
    path("iam/accounts/<int:pk>/role/", AdminAccountRoleView.as_view(), name="admin-account-role"),
    path("iam/role-changes/", AdminRoleChangeRequestsView.as_view(), name="admin-role-change-requests"),
    path("iam/role-changes/<int:pk>/decision/", AdminRoleChangeDecisionView.as_view(), name="admin-role-change-decision"),
    path("iam/permissions/", AdminRolePermissionsView.as_view(), name="admin-role-permissions"),
    path("audit-logs/integrity/", AdminAuditIntegrityView.as_view(), name="admin-audit-integrity"),
    path("exports/<str:resource>/", AdminExportView.as_view(), name="admin-export"),
]
