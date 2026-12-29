from django.conf import settings
from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework.throttling import ScopedRateThrottle

from .auth import AdminTokenSerializer
from .views import AdminDisputeListView
from .hr_views import (
    AdminAttendanceAdjustmentDecisionView, AdminAttendanceAdjustmentView,
    AdminAttendanceDecisionView, AdminAttendanceListView, AdminFinancialReportsView, AdminHROverviewView,
    AdminHRStaffView, AdminMyAttendanceActionView, AdminMyAttendanceView,
    AdminMyPaymentsView, AdminStaffPaymentsView, AdminPayRateDecisionView, AdminPayRateView,
    AdminOperationalExpenseDecisionView, AdminOperationalExpenseView,
    AdminPayrollBonusDecisionView, AdminPayrollBonusView,
    AdminPayrollPeriodActionView, AdminPayrollPeriodListView,
)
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
    path("disputes/", AdminDisputeListView.as_view(), name="admin-disputes"),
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
    path("hr/overview/", AdminHROverviewView.as_view(), name="admin-hr-overview"),
    path("hr/staff/", AdminHRStaffView.as_view(), name="admin-hr-staff"),
    path("hr/my-attendance/", AdminMyAttendanceView.as_view(), name="admin-my-attendance"),
    path("hr/my-attendance/action/", AdminMyAttendanceActionView.as_view(), name="admin-my-attendance-action"),
    path("hr/attendance/", AdminAttendanceListView.as_view(), name="admin-hr-attendance"),
    path("hr/attendance/<int:pk>/decision/", AdminAttendanceDecisionView.as_view(), name="admin-hr-attendance-decision"),
    path("hr/attendance/adjustments/", AdminAttendanceAdjustmentView.as_view(), name="admin-hr-attendance-adjustment"),
    path("hr/attendance/adjustments/<int:pk>/decision/", AdminAttendanceAdjustmentDecisionView.as_view(), name="admin-hr-attendance-adjustment-decision"),
    path("hr/pay-rates/", AdminPayRateView.as_view(), name="admin-hr-pay-rates"),
    path("hr/pay-rates/<int:pk>/approve/", AdminPayRateDecisionView.as_view(), name="admin-hr-pay-rate-approve"),
    path("hr/payroll/periods/", AdminPayrollPeriodListView.as_view(), name="admin-hr-payroll-periods"),
    path("hr/payroll/periods/<int:pk>/<str:action>/", AdminPayrollPeriodActionView.as_view(), name="admin-hr-payroll-period-action"),
    path("hr/payroll/bonuses/", AdminPayrollBonusView.as_view(), name="admin-hr-payroll-bonuses"),
    path("hr/payroll/bonuses/<int:pk>/decision/", AdminPayrollBonusDecisionView.as_view(), name="admin-hr-payroll-bonus-decision"),
    path("hr/my-payments/", AdminMyPaymentsView.as_view(), name="admin-my-payments"),
    path("hr/staff-payments/", AdminStaffPaymentsView.as_view(), name="admin-hr-staff-payments"),
    path("hr/financial-reports/", AdminFinancialReportsView.as_view(), name="admin-hr-financial-reports"),
    path("hr/operational-expenses/", AdminOperationalExpenseView.as_view(), name="admin-hr-operational-expenses"),
    path("hr/operational-expenses/<int:pk>/decision/", AdminOperationalExpenseDecisionView.as_view(), name="admin-hr-operational-expense-decision"),
]
