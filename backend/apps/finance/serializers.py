from rest_framework import serializers
from .models import LedgerEntry

class LedgerEntrySerializer(serializers.ModelSerializer):
    currency = serializers.CharField(source="transaction.currency", read_only=True)
    kind = serializers.CharField(source="transaction.kind", read_only=True)
    reference = serializers.CharField(source="transaction.reference", read_only=True)
    memo = serializers.CharField(source="transaction.memo", read_only=True)
    class Meta:
        model = LedgerEntry
        fields = ["id", "reference", "kind", "currency", "memo", "debit_minor", "credit_minor", "created_at"]

