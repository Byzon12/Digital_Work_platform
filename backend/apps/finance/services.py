from django.core.exceptions import ValidationError
from django.db import transaction
from .models import LedgerEntry, LedgerTransaction

@transaction.atomic
def post_transaction(*, reference, kind, currency, memo, entries):
    """Post balanced rows; each entry has account, debit_minor, and credit_minor."""
    if len(entries) < 2:
        raise ValidationError("A ledger transaction needs at least two entries.")
    debit = sum(row.get("debit_minor", 0) for row in entries)
    credit = sum(row.get("credit_minor", 0) for row in entries)
    if debit <= 0 or debit != credit:
        raise ValidationError("Ledger debits and credits must be equal and positive.")
    if any(row["account"].currency != currency for row in entries):
        raise ValidationError("All ledger accounts must use the transaction currency.")
    item = LedgerTransaction.objects.create(reference=reference, kind=kind, currency=currency, memo=memo)
    LedgerEntry.objects.bulk_create([LedgerEntry(transaction=item, **row) for row in entries])
    return item
