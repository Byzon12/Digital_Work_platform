from django.contrib import admin
from .models import LedgerAccount, LedgerEntry, LedgerTransaction

@admin.register(LedgerAccount)
class LedgerAccountAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "organization", "currency", "created_at"]
    readonly_fields = ["user", "organization", "currency", "created_at"]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(LedgerTransaction)
class LedgerTransactionAdmin(admin.ModelAdmin):
    list_display = ["reference", "kind", "currency", "created_at"]
    readonly_fields = ["reference", "kind", "currency", "memo", "created_at"]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = ["transaction", "account", "debit_minor", "credit_minor", "created_at"]
    readonly_fields = ["transaction", "account", "debit_minor", "credit_minor", "created_at"]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
