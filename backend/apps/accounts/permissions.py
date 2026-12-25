from rest_framework.permissions import BasePermission, SAFE_METHODS


class AccountTypePermission(BasePermission):
    account_type = None

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.account_type == self.account_type)


class IsWorkerAccount(AccountTypePermission):
    account_type = "worker"


class IsEmployerAccount(AccountTypePermission):
    account_type = "employer"


class WorkerWritesOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or IsWorkerAccount().has_permission(request, view)


class EmployerWritesOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or IsEmployerAccount().has_permission(request, view)
