from rest_framework.permissions import BasePermission

ROLE_GROUPS = {
    "support_admin": "DWP Support Admin",
    "finance_admin": "DWP Finance Admin",
    "security_admin": "DWP Security Admin",
    "system_admin": "DWP System Administrator",
    "super_admin": "DWP Super Admin",
}
ALL_ADMIN_ROLES = frozenset(ROLE_GROUPS)
ADMIN_ACTIONS = ("view", "create", "update", "delete", "approve", "export")

ADMIN_RESOURCES = {
    "dashboard": "Dashboard",
    "analytics": "Analytics",
    "workers": "Worker accounts",
    "employers": "Employer accounts",
    "account_profiles": "Account profile data",
    "account_security": "Account security controls",
    "account_verification": "Account verification",
    "organizations": "Organizations",
    "listings": "Work listings",
    "tasks": "Work submissions",
    "transactions": "Transactions",
    "payouts": "Payouts",
    "revenue": "Revenue",
    "reconciliation": "Reconciliation",
    "disputes": "Disputes",
    "system_health": "System health",
    "live_monitoring": "Live monitoring",
    "infrastructure": "Infrastructure monitoring",
    "database": "Database management",
    "backups": "Backup and recovery",
    "security_operations": "Security operations",
    "authentication_logs": "Authentication logs",
    "audit_logs": "Audit logs",
    "role_management": "Roles and permissions",
    "account_settings": "Administrator account settings",
    "system_settings": "System settings",
    "my_attendance": "My attendance",
    "my_payments": "My payments",
    "hr_staff": "Administrative staff",
    "hr_attendance": "Staff attendance",
    "pay_rates": "Staff pay rates",
    "payroll": "Staff payroll",
    "staff_payments": "Staff payments",
    "financial_reports": "Financial reports",
    "operational_expenses": "Operational expenses",
}


def _grant(*resource_actions):
    return frozenset(resource_actions)


# The migration seeds these defaults. Missing rows are denied, so permission
# changes made in IAM are effective immediately and remain role-scoped.
DEFAULT_ROLE_GRANTS = {
    "super_admin": _grant(
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
        "hr_staff.view", "hr_staff.update", "hr_staff.export",
        "hr_attendance.view", "hr_attendance.create", "hr_attendance.update", "hr_attendance.approve", "hr_attendance.export",
        "pay_rates.view", "pay_rates.create", "pay_rates.update", "pay_rates.approve", "pay_rates.export",
        "payroll.view", "payroll.create", "payroll.update", "payroll.approve", "payroll.export",
        "staff_payments.view", "staff_payments.create", "staff_payments.approve", "staff_payments.export",
        "financial_reports.view", "financial_reports.export",
        "operational_expenses.view", "operational_expenses.create", "operational_expenses.approve", "operational_expenses.export",
    ),
    "support_admin": _grant(
        "dashboard.view", "analytics.view", "workers.view", "workers.update",
        "employers.view", "employers.update", "organizations.view", "organizations.update",
        "organizations.approve", "account_profiles.view", "account_profiles.update",
        "account_security.view", "account_security.update", "account_verification.view",
        "account_verification.approve", "listings.view", "listings.update", "listings.approve",
        "tasks.view",
        "account_settings.view", "account_settings.update",
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
    ),
    "finance_admin": _grant(
        "dashboard.view", "analytics.view", "workers.view", "employers.view",
        "transactions.view", "transactions.export",
        "revenue.view", "revenue.export",
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
        "hr_staff.view", "hr_staff.update", "hr_staff.export",
        "hr_attendance.view", "hr_attendance.create", "hr_attendance.update", "hr_attendance.approve", "hr_attendance.export",
        "pay_rates.view", "pay_rates.create", "pay_rates.update", "pay_rates.approve", "pay_rates.export",
        "payroll.view", "payroll.create", "payroll.update", "payroll.approve", "payroll.export",
        "staff_payments.view", "staff_payments.create", "staff_payments.approve", "staff_payments.export",
        "financial_reports.view", "financial_reports.export",
        "operational_expenses.view", "operational_expenses.create", "operational_expenses.approve", "operational_expenses.export",
        "account_settings.view", "account_settings.update",
    ),
    "security_admin": _grant(
        "dashboard.view", "analytics.view", "workers.view", "employers.view",
        "account_security.view", "account_security.update", "system_health.view", "live_monitoring.view",
        "security_operations.view",
        "authentication_logs.view", "authentication_logs.export", "audit_logs.view", "audit_logs.export",
        "account_settings.view", "account_settings.update",
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
    ),
    "system_admin": _grant(
        "dashboard.view", "analytics.view", "system_health.view", "live_monitoring.view",
        "infrastructure.view", "database.view", "backups.view",
        "account_settings.view", "account_settings.update",
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
    ),
}


def admin_role_for(user):
    if user.is_superuser:
        return "super_admin"
    group_names = set(user.groups.values_list("name", flat=True))
    return next((role for role, group_name in ROLE_GROUPS.items() if group_name in group_names), None)


def has_admin_permission(user, resource, action):
    if not user or not user.is_authenticated or not user.is_active or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    role = admin_role_for(user)
    if role is None:
        return False
    from .models import AdminRolePermission
    return AdminRolePermission.objects.filter(role=role, resource=resource, action=action, granted=True).exists()


def permissions_for_user(user):
    if not user or not user.is_authenticated or not user.is_active or not user.is_staff:
        return frozenset()
    if user.is_superuser:
        return frozenset(f"{resource}.{action}" for resource in ADMIN_RESOURCES for action in ADMIN_ACTIONS)
    role = admin_role_for(user)
    if role is None:
        return frozenset()
    from .models import AdminRolePermission
    return frozenset(
        f"{resource}.{action}"
        for resource, action in AdminRolePermission.objects.filter(role=role, granted=True).values_list("resource", "action")
    )


def permission_for_view(view, request):
    resolver = getattr(view, "get_admin_permission", None)
    if callable(resolver):
        return resolver(request)
    resource = getattr(view, "permission_resource", None)
    action = getattr(view, "permission_action", None)
    return (resource, action) if resource and action else (None, None)


class IsStaffAccount(BasePermission):
    message = "An authorized platform administrator account is required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_active and request.user.is_staff)


class IsPlatformAdmin(BasePermission):
    message = "Your administrator role does not have access to this module or action."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active or not user.is_staff:
            return False
        alternatives = getattr(view, "admin_permission_any", None)
        if alternatives:
            return any(has_admin_permission(user, resource, action) for resource, action in alternatives)
        resource, action = permission_for_view(view, request)
        if resource and action:
            return has_admin_permission(user, resource, action)
        allowed_roles = getattr(view, "admin_roles", frozenset())
        if not allowed_roles:
            return False
        role = admin_role_for(user)
        return bool(user.is_superuser or role in allowed_roles)

    def has_object_permission(self, request, view, obj):
        resource, action = permission_for_view(view, request)
        if not resource or not action:
            return self.has_permission(request, view)
        if not has_admin_permission(request.user, resource, action):
            return False
        object_check = getattr(view, "has_admin_object_permission", None)
        return object_check(request.user, obj, action) if callable(object_check) else True


class IsSuperAdmin(BasePermission):
    message = "Super administrator access is required for identity and access management."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_active
                    and request.user.is_staff and request.user.is_superuser)
