from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView

from .auth import AdminTokenSerializer
from .views import (
    AdminAuditListView,
    AdminAccountRoleView,
    AdminDashboardAuditView,
    AdminHealthView,
    AdminIAMAccountsView,
    AdminListingActionView,
    AdminListingListView,
    AdminMeView,
    AdminOrganizationActionView,
    AdminOrganizationListView,
    AdminOverviewView,
    AdminSystemOperationsView,
    AdminTaskListView,
    AdminTransactionListView,
    AdminUserActionView,
    AdminUserListView,
)


class AdminTokenView(TokenObtainPairView):
    serializer_class = AdminTokenSerializer


urlpatterns = [
    path("auth/token/", AdminTokenView.as_view(), name="admin-token"),
    path("me/", AdminMeView.as_view(), name="admin-me"),
    path("overview/", AdminOverviewView.as_view(), name="admin-overview"),
    path("users/", AdminUserListView.as_view(), name="admin-users"),
    path("users/<int:pk>/action/", AdminUserActionView.as_view(), name="admin-user-action"),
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
]
