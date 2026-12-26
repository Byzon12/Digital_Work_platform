import uuid

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.marketplace.models import WorkListing
from apps.work.models import Assignment, AssignmentEvent
from . import daraja
from .models import LedgerAccount, LedgerEntry, LedgerTransaction, ListingEscrow, ProviderEvent


def _account(*, currency, user=None, organization=None, system_code=""):
    filters = {"currency": currency}
    if user is not None:
        filters["user"] = user
    elif organization is not None:
        filters["organization"] = organization
    else:
        filters["system_code"] = system_code
    account, _ = LedgerAccount.objects.get_or_create(**filters)
    return account


def _post(reference, kind, currency, memo, entries, *, is_mock=False):
    existing = LedgerTransaction.objects.filter(reference=reference).first()
    if existing:
        return existing
    item = LedgerTransaction.objects.create(reference=reference, kind=kind, currency=currency, memo=memo[:240], is_mock=is_mock)
    for account, debit, credit in entries:
        LedgerEntry.objects.create(transaction=item, account=account, debit_minor=debit, credit_minor=credit)
    return item


def record_funding(escrow, receipt, *, is_mock=False):
    listing = escrow.listing
    org = _account(currency=escrow.currency, organization=listing.organization)
    clearing = _account(currency=escrow.currency, system_code="mpesa_clearing")
    _post(
        f"DWP-FUND-{escrow.pk}", LedgerTransaction.Kind.DEPOSIT, escrow.currency,
        f"{'MOCK simulation: ' if is_mock else ''}Prefunding for listing {listing.pk}; receipt {receipt}",
        [(clearing, escrow.amount_minor, 0), (org, 0, escrow.amount_minor)],
        is_mock=is_mock,
    )


def _record_settlement(escrow, assignment, receipt, *, is_mock=False):
    listing = escrow.listing
    organization = _account(currency=escrow.currency, organization=listing.organization)
    worker = _account(currency=escrow.currency, user=assignment.worker)
    revenue = _account(currency=escrow.currency, system_code="platform_revenue")
    _post(
        f"DWP-WORK-{escrow.pk}", LedgerTransaction.Kind.WORK_PAYMENT, escrow.currency,
        f"{'MOCK simulation: ' if is_mock else ''}75% worker payout for listing {listing.pk}; receipt {receipt}",
        [(organization, escrow.worker_amount_minor, 0), (worker, 0, escrow.worker_amount_minor)],
        is_mock=is_mock,
    )
    _post(
        f"DWP-FEE-{escrow.pk}", LedgerTransaction.Kind.PLATFORM_FEE, escrow.currency,
        f"{'MOCK simulation: ' if is_mock else ''}25% DWP platform fee for listing {listing.pk}",
        [(organization, escrow.platform_fee_minor, 0), (revenue, 0, escrow.platform_fee_minor)],
        is_mock=is_mock,
    )


def _record_refund(escrow, receipt, *, is_mock=False):
    organization = _account(currency=escrow.currency, organization=escrow.listing.organization)
    clearing = _account(currency=escrow.currency, system_code="mpesa_clearing")
    _post(
        f"DWP-REFUND-{escrow.pk}", LedgerTransaction.Kind.REFUND, escrow.currency,
        f"{'MOCK simulation: ' if is_mock else ''}Refund for rejected listing {escrow.listing_id}; receipt {receipt}",
        [(organization, escrow.amount_minor, 0), (clearing, 0, escrow.amount_minor)],
        is_mock=is_mock,
    )


def complete_mock_funding(escrow):
    with transaction.atomic():
        escrow = ListingEscrow.objects.select_for_update().select_related("listing").get(pk=escrow.pk)
        if escrow.payment_mode != ListingEscrow.PaymentMode.MOCK:
            return False, "This escrow is not configured for mock funding."
        if escrow.status == ListingEscrow.Status.HELD:
            if escrow.listing.status == WorkListing.Status.DRAFT:
                escrow.listing.status = WorkListing.Status.PENDING_REVIEW
                escrow.listing.save(update_fields=["status", "updated_at"])
            return True, "Mock funding was already recorded; no money was moved."
        if escrow.status not in [ListingEscrow.Status.FUNDING_PENDING, ListingEscrow.Status.FUNDING_FAILED]:
            return False, "This escrow cannot be mock-funded in its current state."
        receipt = f"MOCK-FUND-{escrow.pk}"
        record_funding(escrow, receipt, is_mock=True)
        escrow.status = ListingEscrow.Status.HELD
        escrow.funding_receipt = receipt
        escrow.last_error = ""
        escrow.save(update_fields=["status", "funding_receipt", "last_error", "updated_at"])
        escrow.listing.status = WorkListing.Status.PENDING_REVIEW
        escrow.listing.save(update_fields=["status", "updated_at"])
    return True, "Mock funding recorded. No money moved. Work is waiting for DWP admin review."


def ensure_mock_funding(listing):
    try:
        mode = daraja.payment_mode()
    except daraja.DarajaError as exc:
        return False, str(exc)
    if mode != ListingEscrow.PaymentMode.MOCK:
        return False, "Mock funding is disabled because DWP_PAYMENT_MODE is not mock."
    if listing.currency != "KES" or listing.compensation_minor < 400 or listing.compensation_minor % 100:
        return False, "Mock escrow requires a budget of at least KES 4 in whole shillings."
    escrow, _ = ListingEscrow.objects.get_or_create(
        listing=listing,
        defaults={
            "amount_minor": listing.compensation_minor,
            "currency": listing.currency,
            "payment_mode": ListingEscrow.PaymentMode.MOCK,
            "status": ListingEscrow.Status.FUNDING_PENDING,
        },
    )
    if escrow.payment_mode != ListingEscrow.PaymentMode.MOCK:
        return False, "This listing already has escrow in a different payment mode. It cannot be switched safely."
    if escrow.amount_minor != listing.compensation_minor or escrow.currency != listing.currency:
        return False, "The saved escrow budget no longer matches this listing. Update or replace the work post before continuing."
    return complete_mock_funding(escrow)


def begin_worker_payout(assignment):
    escrow = ListingEscrow.objects.select_related("listing__organization").get(listing=assignment.listing)
    phone = assignment.payout_phone or (assignment.application.payout_phone if assignment.application_id else "")
    try:
        if escrow.payment_mode == ListingEscrow.PaymentMode.DARAJA:
            phone = daraja.normalize_msisdn(phone)
        else:
            phone = ""
        fee = ((escrow.amount_minor * 25 + 5000) // 10000) * 100
        worker_amount = escrow.amount_minor - fee
        if fee <= 0 or worker_amount <= 0:
            raise daraja.DarajaError("The budget is too small to split into a positive worker payment and platform fee.")
        if escrow.currency != "KES" or escrow.amount_minor % 100:
            raise daraja.DarajaError("Automated M-Pesa settlement currently requires a whole-KES budget.")
    except (ValueError, daraja.DarajaError) as exc:
        Assignment.objects.filter(pk=assignment.pk).update(payment_status=Assignment.PaymentStatus.FAILED)
        ListingEscrow.objects.filter(pk=escrow.pk).update(status=ListingEscrow.Status.PAYOUT_FAILED, last_error=str(exc), updated_at=timezone.now())
        return False, str(exc)

    if escrow.payment_mode == ListingEscrow.PaymentMode.MOCK:
        try:
            if daraja.payment_mode() != ListingEscrow.PaymentMode.MOCK:
                return False, "Mock payouts are disabled because DWP_PAYMENT_MODE is not mock."
        except daraja.DarajaError as exc:
            return False, str(exc)
        with transaction.atomic():
            escrow = ListingEscrow.objects.select_for_update().select_related("listing__organization").get(pk=escrow.pk)
            if escrow.status != ListingEscrow.Status.HELD:
                return False, "The funded budget is not available for mock payout."
            reference = f"MOCK-PAYOUT-{escrow.pk}"
            escrow.status = ListingEscrow.Status.PAID
            escrow.payout_phone = phone
            escrow.platform_fee_minor = fee
            escrow.worker_amount_minor = worker_amount
            escrow.payout_reference = reference
            escrow.last_error = ""
            escrow.save(update_fields=["status", "payout_phone", "platform_fee_minor", "worker_amount_minor", "payout_reference", "last_error", "updated_at"])
            assignment.payment_status = Assignment.PaymentStatus.PAID
            assignment.payment_reference = reference
            assignment.payment_updated_at = timezone.now()
            assignment.save(update_fields=["payment_status", "payment_reference", "payment_updated_at", "updated_at"])
            _record_settlement(escrow, assignment, reference, is_mock=True)
            if escrow.listing.status != WorkListing.Status.CLOSED:
                escrow.listing.status = WorkListing.Status.CLOSED
                escrow.listing.save(update_fields=["status", "updated_at"])
            AssignmentEvent.objects.create(assignment=assignment, actor=assignment.assigned_by, from_status=assignment.status, to_status=assignment.status, note="Mock payout recorded. No money was transferred; ledger split is simulated.")
        return True, "Mock payout recorded: 75% worker / 25% DWP. No money was transferred."

    request_reference = f"DWP-PAYOUT-{escrow.pk}-{uuid.uuid4().hex[:12]}"
    with transaction.atomic():
        escrow = ListingEscrow.objects.select_for_update().get(pk=escrow.pk)
        if escrow.status != ListingEscrow.Status.HELD:
            return False, "The funded budget is not available for payout."
        escrow.status = ListingEscrow.Status.PAYOUT_PENDING
        escrow.payout_phone = phone
        escrow.platform_fee_minor = fee
        escrow.worker_amount_minor = worker_amount
        escrow.payout_reference = request_reference
        escrow.last_error = ""
        escrow.save(update_fields=["status", "payout_phone", "platform_fee_minor", "worker_amount_minor", "payout_reference", "last_error", "updated_at"])
        Assignment.objects.filter(pk=assignment.pk).update(payment_status=Assignment.PaymentStatus.PENDING)

    try:
        response, conversation_id = daraja.b2c_payment(phone, worker_amount, request_reference, "worker payment")
    except daraja.DarajaError as exc:
        state = ListingEscrow.Status.REVIEW_REQUIRED if getattr(exc, "may_have_succeeded", False) else ListingEscrow.Status.PAYOUT_FAILED
        ListingEscrow.objects.filter(pk=escrow.pk).update(status=state, last_error=str(exc), updated_at=timezone.now())
        Assignment.objects.filter(pk=assignment.pk).update(payment_status=Assignment.PaymentStatus.FAILED)
        return False, str(exc)

    ListingEscrow.objects.filter(pk=escrow.pk).update(payout_conversation_id=conversation_id, updated_at=timezone.now())
    return True, response.get("ResponseDescription", "M-Pesa payout accepted for processing.")


def begin_refund(escrow):
    if escrow.payment_mode == ListingEscrow.PaymentMode.MOCK:
        try:
            if daraja.payment_mode() != ListingEscrow.PaymentMode.MOCK:
                return False, "Mock refunds are disabled because DWP_PAYMENT_MODE is not mock."
        except daraja.DarajaError as exc:
            return False, str(exc)
        with transaction.atomic():
            escrow = ListingEscrow.objects.select_for_update().select_related("listing__organization").get(pk=escrow.pk)
            if escrow.status == ListingEscrow.Status.REFUNDED:
                return True, "Mock refund was already recorded. No money moved."
            if escrow.status != ListingEscrow.Status.HELD:
                return False, "This mock refund cannot be recorded from the current escrow state."
            reference = f"MOCK-REFUND-{escrow.pk}"
            _record_refund(escrow, reference, is_mock=True)
            escrow.status = ListingEscrow.Status.REFUNDED
            escrow.payout_reference = reference
            escrow.last_error = ""
            escrow.save(update_fields=["status", "payout_reference", "last_error", "updated_at"])
        return True, "Mock refund recorded. No money was transferred."

    reference = f"DWP-REFUND-{escrow.pk}-{uuid.uuid4().hex[:12]}"
    ListingEscrow.objects.filter(pk=escrow.pk).update(status=ListingEscrow.Status.REFUND_PENDING, payout_reference=reference, last_error="", updated_at=timezone.now())
    try:
        response, conversation_id = daraja.b2c_payment(escrow.employer_phone, escrow.amount_minor, reference, "employer refund")
    except daraja.DarajaError as exc:
        state = ListingEscrow.Status.REVIEW_REQUIRED if getattr(exc, "may_have_succeeded", False) else ListingEscrow.Status.REFUND_FAILED
        ListingEscrow.objects.filter(pk=escrow.pk).update(status=state, last_error=str(exc), updated_at=timezone.now())
        return False, str(exc)
    ListingEscrow.objects.filter(pk=escrow.pk).update(payout_conversation_id=conversation_id, updated_at=timezone.now())
    return True, response.get("ResponseDescription", "M-Pesa refund accepted for processing.")


def _callback_event(event_key, event_type, payload):
    event, created = ProviderEvent.objects.get_or_create(event_key=event_key, defaults={"event_type": event_type, "payload": payload})
    return event, created


def process_stk_callback(payload):
    callback = payload.get("Body", {}).get("stkCallback", {})
    checkout_id = callback.get("CheckoutRequestID")
    if not checkout_id:
        raise ValueError("The M-Pesa funding callback has no checkout ID.")
    try:
        target = ListingEscrow.objects.get(checkout_request_id=checkout_id)
    except ListingEscrow.DoesNotExist as exc:
        raise ValueError("The M-Pesa funding callback does not match a funding request.") from exc
    event, created = _callback_event(f"stk:{checkout_id}", "stk_callback", payload)
    if not created:
        return
    with transaction.atomic():
        escrow = ListingEscrow.objects.select_for_update().select_related("listing").get(pk=target.pk)
        result_code = int(callback.get("ResultCode", -1))
        if result_code != 0:
            escrow.status = ListingEscrow.Status.FUNDING_FAILED
            escrow.last_error = callback.get("ResultDesc", "M-Pesa funding was not completed.")
        else:
            metadata = {item.get("Name"): item.get("Value") for item in callback.get("CallbackMetadata", {}).get("Item", [])}
            received_minor = int(round(float(metadata.get("Amount", 0)) * 100))
            receipt = str(metadata.get("MpesaReceiptNumber", ""))
            if received_minor != escrow.amount_minor or not receipt:
                escrow.status = ListingEscrow.Status.REVIEW_REQUIRED
                escrow.last_error = "M-Pesa callback amount or receipt did not match the reserved work budget."
            else:
                record_funding(escrow, receipt)
                escrow.status = ListingEscrow.Status.HELD
                escrow.funding_receipt = receipt
                escrow.last_error = ""
                escrow.listing.status = WorkListing.Status.PENDING_REVIEW
                escrow.listing.save(update_fields=["status", "updated_at"])
        escrow.save(update_fields=["status", "funding_receipt", "last_error", "updated_at"])
        event.processed_at = timezone.now()
        event.save(update_fields=["processed_at"])


def process_b2c_result(payload, timed_out=False):
    result = payload.get("Result", {})
    conversation_id = result.get("ConversationID") or result.get("OriginatorConversationID")
    originator_id = result.get("OriginatorConversationID")
    if not conversation_id:
        raise ValueError("The M-Pesa payout callback has no conversation ID.")
    match = Q(payout_conversation_id=conversation_id)
    if originator_id:
        match |= Q(payout_reference=originator_id)
    target = ListingEscrow.objects.filter(match).first()
    if target is None:
        raise ValueError("The M-Pesa payout callback does not match a payout request.")
    event_type = "b2c_timeout" if timed_out else "b2c_result"
    event, created = _callback_event(f"{event_type}:{conversation_id}", event_type, payload)
    if not created:
        return
    with transaction.atomic():
        escrow = ListingEscrow.objects.select_for_update().select_related("listing__organization").get(pk=target.pk)
        if timed_out:
            if escrow.status in [ListingEscrow.Status.PAYOUT_PENDING, ListingEscrow.Status.REFUND_PENDING]:
                escrow.status = ListingEscrow.Status.REVIEW_REQUIRED
                escrow.last_error = result.get("ResultDesc", "M-Pesa payout timed out; provider reconciliation is required before retry.")
        elif int(result.get("ResultCode", -1)) == 0:
            params = {item.get("Key"): item.get("Value") for item in result.get("ResultParameters", {}).get("ResultParameter", [])}
            receipt = str(params.get("TransactionReceipt", ""))
            if escrow.status == ListingEscrow.Status.PAYOUT_PENDING or (escrow.status == ListingEscrow.Status.REVIEW_REQUIRED and escrow.payout_reference.startswith("DWP-PAYOUT-")):
                assignment = Assignment.objects.select_related("worker", "listing").get(listing=escrow.listing)
                _record_settlement(escrow, assignment, receipt or conversation_id)
                assignment.payment_status = Assignment.PaymentStatus.PAID
                assignment.payment_reference = receipt or conversation_id
                assignment.payment_updated_at = timezone.now()
                assignment.save(update_fields=["payment_status", "payment_reference", "payment_updated_at", "updated_at"])
                AssignmentEvent.objects.create(assignment=assignment, actor=assignment.assigned_by, from_status=assignment.status, to_status=assignment.status, note=f"Daraja confirmed worker payout {receipt or conversation_id}; 75% worker, 25% platform fee.")
                escrow.status = ListingEscrow.Status.PAID
                escrow.last_error = ""
            elif escrow.status == ListingEscrow.Status.REFUND_PENDING or (escrow.status == ListingEscrow.Status.REVIEW_REQUIRED and escrow.payout_reference.startswith("DWP-REFUND-")):
                _record_refund(escrow, receipt or conversation_id)
                escrow.status = ListingEscrow.Status.REFUNDED
                escrow.last_error = ""
        else:
            desc = result.get("ResultDesc", "Daraja reported that the payment failed.")
            if escrow.status in [ListingEscrow.Status.PAYOUT_PENDING, ListingEscrow.Status.REVIEW_REQUIRED] and escrow.payout_reference.startswith("DWP-PAYOUT-"):
                escrow.status = ListingEscrow.Status.PAYOUT_FAILED
                Assignment.objects.filter(listing=escrow.listing).update(payment_status=Assignment.PaymentStatus.FAILED)
            elif escrow.status in [ListingEscrow.Status.REFUND_PENDING, ListingEscrow.Status.REVIEW_REQUIRED] and escrow.payout_reference.startswith("DWP-REFUND-"):
                escrow.status = ListingEscrow.Status.REFUND_FAILED
            escrow.last_error = desc
        escrow.save(update_fields=["status", "last_error", "updated_at"])
        event.processed_at = timezone.now()
        event.save(update_fields=["processed_at"])
