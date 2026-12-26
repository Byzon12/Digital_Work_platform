from rest_framework.permissions import BasePermission


class IsPlatformAdmin(BasePermission):
    message = "An authorized platform administrator account is required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class IsSuperAdmin(BasePermission):
    message = "Super administrator access is required for system operations and security data."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff and request.user.is_superuser)
