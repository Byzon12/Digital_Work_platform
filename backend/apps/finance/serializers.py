from rest_framework import serializers
from .models import LedgerEntry

class LedgerEntrySerializer(serializers.ModelSerializer):
    currency = serializers.CharField(source="transaction.currency", read_only=True)
    kind = serializers.CharField(source="transaction.kind", read_only=True)
    reference = serializers.CharField(source="transaction.reference", read_only=True)
    memo = serializers.CharField(source="transaction.memo", read_only=True)
    is_mock = serializers.BooleanField(source="transaction.is_mock", read_only=True)
    organization_id = serializers.IntegerField(source="account.organization_id", read_only=True, allow_null=True)
    class Meta:
        model = LedgerEntry
        fields = ["id", "reference", "kind", "currency", "memo", "is_mock", "debit_minor", "credit_minor", "organization_id", "created_at"]

