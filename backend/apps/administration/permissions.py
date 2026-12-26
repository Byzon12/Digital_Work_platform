from rest_framework.permissions import BasePermission

ROLE_GROUPS = {
    "support_admin": "DWP Support Admin",
    "finance_admin": "DWP Finance Admin",
    "security_admin": "DWP Security Admin",
    "system_admin": "DWP System Administrator",
    "super_admin": "DWP Super Admin",
}

ALL_ADMIN_ROLES = frozenset(ROLE_GROUPS)


class IsStaffAccount(BasePermission):
    message = "An authorized platform administrator account is required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class IsPlatformAdmin(BasePermission):
    message = "Your administrator role does not have access to this module."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_staff:
            return False
        if user.is_superuser:
            return True
        allowed_roles = getattr(view, "admin_roles", frozenset())
        if not allowed_roles:
            return False
        return user.groups.filter(name__in=[ROLE_GROUPS[role] for role in allowed_roles if role in ROLE_GROUPS]).exists()


class IsSuperAdmin(BasePermission):
    message = "Super administrator access is required for system operations and security data."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff and request.user.is_superuser)
