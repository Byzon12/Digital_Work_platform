import os
import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from apps.marketplace.models import WorkListing
from apps.work.models import Assignment, AssignmentEvent
from . import daraja
from .models import LedgerAccount, LedgerEntry, LedgerTransaction, ListingEscrow, PerformanceBonusPayment, ProviderEvent
from apps.work.terms import PLATFORM_FEE_RATE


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
    gross_minor = assignment.payout_amount_minor or escrow.worker_amount_minor + escrow.platform_fee_minor
    fee_minor = assignment.platform_fee_minor or escrow.platform_fee_minor
    worker_minor = assignment.worker_amount_minor or escrow.worker_amount_minor
    suffix = f"-{assignment.pk}" if listing.required_workers > 1 else ""
    _post(
        f"DWP-WORK-{escrow.pk}{suffix}", LedgerTransaction.Kind.WORK_PAYMENT, escrow.currency,
        f"{'MOCK simulation: ' if is_mock else ''}Worker earnings for listing {listing.pk}; receipt {receipt}",
        [(organization, worker_minor, 0), (worker, 0, worker_minor)],
        is_mock=is_mock,
    )
    if fee_minor:
        revenue = _account(currency=escrow.currency, system_code="platform_revenue")
        _post(
            f"DWP-FEE-{escrow.pk}{suffix}", LedgerTransaction.Kind.PLATFORM_FEE, escrow.currency,
            f"{'MOCK simulation: ' if is_mock else ''}DWP platform fee for listing {listing.pk}; receipt {receipt}",
            [(organization, fee_minor, 0), (revenue, 0, fee_minor)],
            is_mock=is_mock,
        )


def _bonus_fee_amount(gross_amount_minor):
    try:
        percent = Decimal(os.getenv("DWP_BONUS_PLATFORM_FEE_PERCENT", "0"))
    except Exception as exc:
        raise daraja.DarajaError("DWP_BONUS_PLATFORM_FEE_PERCENT must be a decimal from 0 to 100.") from exc
    if percent < 0 or percent > 100:
        raise daraja.DarajaError("DWP_BONUS_PLATFORM_FEE_PERCENT must be between 0 and 100.")
    raw = Decimal(gross_amount_minor) * percent / Decimal(100)
    fee = int((raw / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 100)
    return fee, gross_amount_minor - fee


def _record_performance_bonus(payment, receipt, *, is_mock=False):
    assignment = payment.assignment
    organization = _account(currency=assignment.listing.currency, organization=assignment.listing.organization)
    worker = _account(currency=assignment.listing.currency, user=assignment.worker)
    entries = [(organization, payment.gross_amount_minor, 0)]
    entries.append((worker, 0, payment.worker_amount_minor))
    if payment.platform_fee_minor:
        revenue = _account(currency=assignment.listing.currency, system_code="platform_revenue")
        entries.append((revenue, 0, payment.platform_fee_minor))
    return _post(
        f"DWP-BONUS-{payment.pk}",
        LedgerTransaction.Kind.PERFORMANCE_BONUS,
        assignment.listing.currency,
        f"{'MOCK simulation: ' if is_mock else ''}Error-free performance bonus for assignment {assignment.pk}; receipt {receipt}",
        entries,
        is_mock=is_mock,
    )


def record_admin_payroll(payment, receipt, *, is_mock=False):
    """Post a confirmed staff payroll disbursement as an immutable balanced journal."""
    from apps.accounts.models import InAppNotification
    from apps.accounts.notifications import send_in_app_notification

    item = payment.item
    expense = _account(currency=item.currency, system_code="staff_payroll_expense")
    clearing = _account(currency=item.currency, system_code="mpesa_clearing")
    ledger = _post(
        f"DWP-ADMIN-PAY-{payment.pk}",
        LedgerTransaction.Kind.STAFF_PAYROLL,
        item.currency,
        f"{'MOCK simulation: ' if is_mock else ''}Staff payroll for {item.user.username}; period {item.period.start_date} to {item.period.end_date}; provider reference {receipt}",
        [(expense, item.gross_amount_minor, 0), (clearing, 0, item.gross_amount_minor)],
        is_mock=is_mock,
    )
    send_in_app_notification(
        item.user,
        category=InAppNotification.Category.PAYMENTS,
        title="Staff payment completed",
        message=f"Your {item.currency} {Decimal(item.gross_amount_minor) / Decimal(100):,.2f} staff payment for {item.period.start_date} to {item.period.end_date} was confirmed."
                + (" This was recorded in mock mode; no money was transferred." if is_mock else f" Provider reference: {receipt}."),
        source_key=f"admin-payroll-payment:{payment.pk}:paid",
    )
    return ledger


def record_operational_expense(expense):
    """Post an independently approved operational expense to the shared ledger."""
    expense_account = _account(currency=expense.currency, system_code="operational_expense")
    clearing = _account(currency=expense.currency, system_code="mpesa_clearing")
    return _post(
        f"DWP-ADMIN-EXPENSE-{expense.pk}",
        LedgerTransaction.Kind.OPERATIONAL_EXPENSE,
        expense.currency,
        f"{expense.category}: {expense.description[:140]}" + (f"; ref {expense.external_reference}" if expense.external_reference else ""),
        [(expense_account, expense.amount_minor, 0), (clearing, 0, expense.amount_minor)],
    )


def begin_performance_bonus_payment(review, gross_amount_minor):
    """Pay a funded 100%-quality bonus once, independently from base earnings."""
    from apps.work.models import Assignment, SubmissionReview

    try:
        amount = int(gross_amount_minor)
    except (TypeError, ValueError):
        return False, "Enter a whole-number bonus amount."
    if amount <= 0 or amount % 100:
        return False, "Performance bonuses must be positive whole-KES amounts."
    if review.decision != SubmissionReview.Decision.APPROVED or review.classification != SubmissionReview.Classification.NO_ERRORS or review.quality_score != 100:
        return False, "A bonus is only available for approved work rated 100% with no errors."

    with transaction.atomic():
        escrow = ListingEscrow.objects.select_for_update().select_related("listing__organization").get(listing=review.assignment.listing)
        assignment = Assignment.objects.select_for_update().get(pk=review.assignment_id)
        review = SubmissionReview.objects.select_for_update().get(pk=review.pk)
        existing = PerformanceBonusPayment.objects.filter(assignment=assignment).first()
        if existing:
            return existing.status in [PerformanceBonusPayment.Status.PENDING, PerformanceBonusPayment.Status.PAID, PerformanceBonusPayment.Status.REVIEW_REQUIRED], "A bonus payment already exists for this assignment; no duplicate payment was created."
        if assignment.payment_status not in [Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.PAID]:
            return False, "The base assignment payout must be funded and accepted for processing before a bonus can be paid."
        if escrow.payment_mode not in [ListingEscrow.PaymentMode.MOCK, ListingEscrow.PaymentMode.DARAJA] or escrow.status not in [ListingEscrow.Status.HELD, ListingEscrow.Status.PAID]:
            return False, "The work escrow is not available for a bonus payout."
        terms = assignment.terms_snapshot or {}
        cap = int(terms.get("performance_bonus_budget_minor", assignment.listing.performance_bonus_budget_minor) or 0)
        if amount > cap:
            return False, "The bonus exceeds this worker's funded bonus reserve."
        fee, worker_amount = _bonus_fee_amount(amount)
        if fee < 0 or worker_amount <= 0:
            return False, "The bonus fee policy leaves no positive worker payment."

        active_assignments = Assignment.objects.filter(listing_id=assignment.listing_id).exclude(
            status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED]
        )
        reserved_statuses = [Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.PAID, Assignment.PaymentStatus.REVIEW_REQUIRED]
        base_reserved = active_assignments.filter(payment_status__in=reserved_statuses).aggregate(total=Sum("payout_amount_minor"))["total"] or 0
        unreserved_base_count = active_assignments.exclude(payment_status__in=reserved_statuses).count()
        unfilled_worker_slots = max(0, assignment.listing.required_workers - active_assignments.count())
        base_reserved += (unreserved_base_count + unfilled_worker_slots) * int(assignment.listing.per_worker_budget_minor or assignment.listing.compensation_minor)

        bonus_payments = PerformanceBonusPayment.objects.filter(assignment__listing_id=assignment.listing_id)
        bonus_reserved_statuses = [PerformanceBonusPayment.Status.PENDING, PerformanceBonusPayment.Status.PAID, PerformanceBonusPayment.Status.REVIEW_REQUIRED]
        bonus_reserved = bonus_payments.filter(status__in=bonus_reserved_statuses).aggregate(total=Sum("gross_amount_minor"))["total"] or 0
        unawarded_assigned = active_assignments.exclude(bonus_payment__status__in=bonus_reserved_statuses).exclude(pk=assignment.pk).count()
        unfilled_bonus_reserve = unfilled_worker_slots * int(assignment.listing.performance_bonus_budget_minor or 0)
        total_reserved = base_reserved + bonus_reserved + (unawarded_assigned * int(assignment.listing.performance_bonus_budget_minor or 0)) + unfilled_bonus_reserve + amount
        if total_reserved > escrow.amount_minor:
            return False, "This bonus would exceed the listing's funded budget after protecting other worker earnings and bonus reserves."

        reference = f"DWP-BONUS-{assignment.pk}-{uuid.uuid4().hex[:12]}"
        payment = PerformanceBonusPayment.objects.create(
            review=review,
            assignment=assignment,
            gross_amount_minor=amount,
            platform_fee_minor=fee,
            worker_amount_minor=worker_amount,
            status=PerformanceBonusPayment.Status.PENDING,
            request_reference=reference,
        )

    if escrow.payment_mode == ListingEscrow.PaymentMode.MOCK:
        try:
            if daraja.payment_mode() != ListingEscrow.PaymentMode.MOCK:
                PerformanceBonusPayment.objects.filter(pk=payment.pk).update(status=PerformanceBonusPayment.Status.FAILED)
                return False, "Mock bonuses are disabled because DWP_PAYMENT_MODE is not mock."
        except daraja.DarajaError as exc:
            PerformanceBonusPayment.objects.filter(pk=payment.pk).update(status=PerformanceBonusPayment.Status.FAILED)
            return False, str(exc)
        with transaction.atomic():
            payment = PerformanceBonusPayment.objects.select_for_update().get(pk=payment.pk)
            if payment.status == PerformanceBonusPayment.Status.PAID:
                return True, "Mock performance bonus was already recorded; no money was transferred."
            payment.status = PerformanceBonusPayment.Status.PAID
            payment.payment_reference = f"MOCK-BONUS-{payment.pk}"
            payment.save(update_fields=["status", "payment_reference", "updated_at"])
            _record_performance_bonus(payment, payment.payment_reference, is_mock=True)
        return True, f"Mock bonus recorded: KES {worker_amount // 100:,} for the worker; no money was transferred."

    try:
        response, conversation_id = daraja.b2c_payment(assignment.payout_phone or (assignment.application.payout_phone if assignment.application_id else ""), worker_amount, reference, "error-free performance bonus")
    except daraja.DarajaError as exc:
        uncertain = getattr(exc, "may_have_succeeded", False)
        PerformanceBonusPayment.objects.filter(pk=payment.pk).update(status=PerformanceBonusPayment.Status.REVIEW_REQUIRED if uncertain else PerformanceBonusPayment.Status.FAILED)
        return False, str(exc)
    PerformanceBonusPayment.objects.filter(pk=payment.pk).update(conversation_id=conversation_id)
    return True, response.get("ResponseDescription", "Bonus payout accepted for processing.")
    _post(
        f"DWP-FEE-{escrow.pk}{suffix}", LedgerTransaction.Kind.PLATFORM_FEE, escrow.currency,
        f"{'MOCK simulation: ' if is_mock else ''}DWP platform fee for listing {listing.pk}",
        [(organization, fee_minor, 0), (revenue, 0, fee_minor)],
        is_mock=is_mock,
    )


def _refresh_escrow_payout_totals(escrow):
    assignments = Assignment.objects.filter(listing_id=escrow.listing_id)
    settled = assignments.filter(payment_status=Assignment.PaymentStatus.PAID)
    escrow.worker_amount_minor = sum(settled.values_list("worker_amount_minor", flat=True))
    escrow.platform_fee_minor = sum(settled.values_list("platform_fee_minor", flat=True))
    required = escrow.listing.required_workers
    active_assignments = assignments.exclude(status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED])
    if active_assignments.count() >= required and not active_assignments.exclude(payment_status=Assignment.PaymentStatus.PAID).exists():
        escrow.status = ListingEscrow.Status.PAID
    else:
        escrow.status = ListingEscrow.Status.HELD
    escrow.save(update_fields=["worker_amount_minor", "platform_fee_minor", "status", "updated_at"])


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


def _settlement_amounts(assignment, escrow):
    terms = assignment.terms_snapshot or {}
    payment_model = terms.get("payment_model", getattr(assignment.listing, "payment_model", "fixed"))
    tracking_method = terms.get("tracking_method", getattr(assignment.listing, "tracking_method", "active_time"))
    if payment_model == "hourly":
        rate_minor = Decimal(str(terms.get("hourly_rate_minor") or assignment.listing.hourly_rate_minor or 0))
        maximum = Decimal(str(terms.get("max_payable_hours") or assignment.listing.max_payable_hours or 0))
        if assignment.listing.work_mode == "onsite":
            from apps.work.attendance import seconds
            hours = Decimal(seconds(assignment)) / Decimal(3600)
        elif tracking_method == "agreed_duration":
            hours = Decimal(str(terms.get("estimated_duration_hours") or assignment.listing.estimated_duration_hours or 0))
        else:
            from apps.work.models import TaskingWorkspace
            active_seconds = TaskingWorkspace.objects.filter(assignment=assignment).values_list("active_time_seconds", flat=True).first() or 0
            hours = Decimal(active_seconds) / Decimal(3600)
        payable_hours = min(maximum, max(Decimal("0"), hours))
        gross = ((rate_minor * payable_hours / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * Decimal(100))
    else:
        gross = Decimal(str(terms.get("fixed_budget_minor") or terms.get("funded_budget_minor") or assignment.listing.compensation_minor))
    gross_minor = int(gross)
    if gross_minor <= 0:
        raise daraja.DarajaError("Approved work must have positive payable earnings.")
    per_worker_budget = int(terms.get("funded_budget_minor") or getattr(assignment.listing, "per_worker_budget_minor", 0) or assignment.listing.compensation_minor)
    if gross_minor > per_worker_budget:
        raise daraja.DarajaError("Calculated worker earnings exceed the funded work budget.")
    fee_minor = int((Decimal(gross_minor) * PLATFORM_FEE_RATE / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 100)
    # The fee is rounded to the nearest whole KES, consistent with current KES settlement support.
    worker_minor = gross_minor - fee_minor
    if fee_minor <= 0 or worker_minor <= 0:
        raise daraja.DarajaError("The payable amount is too small to split into positive worker earnings and DWP fees.")
    return gross_minor, fee_minor, worker_minor


def begin_worker_payout(assignment):
    escrow = ListingEscrow.objects.select_related("listing__organization").get(listing=assignment.listing)
    assignment.refresh_from_db()
    if assignment.payment_status == Assignment.PaymentStatus.PAID:
        return True, "Settlement was already recorded; no duplicate payment was created."
    if assignment.payment_status == Assignment.PaymentStatus.REVIEW_REQUIRED or (
        assignment.payment_status == Assignment.PaymentStatus.PENDING
        and (assignment.payout_request_reference or assignment.payout_amount_minor)
    ):
        return True, "Settlement is already processing or awaiting reconciliation; no duplicate payment was created."
    phone = assignment.payout_phone or (assignment.application.payout_phone if assignment.application_id else "")
    try:
        if escrow.payment_mode == ListingEscrow.PaymentMode.DARAJA:
            phone = daraja.normalize_msisdn(phone)
        else:
            phone = ""
        gross_amount, fee, worker_amount = _settlement_amounts(assignment, escrow)
        if escrow.currency != "KES" or escrow.amount_minor % 100 or worker_amount % 100 or gross_amount % 100:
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
            assignment = Assignment.objects.select_for_update().get(pk=assignment.pk)
            if escrow.status not in [ListingEscrow.Status.HELD, ListingEscrow.Status.PAID]:
                return False, "The funded budget is not available for mock payout."
            reserved = Assignment.objects.filter(listing=assignment.listing, payment_status__in=[Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.PAID, Assignment.PaymentStatus.REVIEW_REQUIRED]).exclude(pk=assignment.pk).aggregate(total=Sum("payout_amount_minor"))["total"] or 0
            if reserved + gross_amount > escrow.amount_minor:
                return False, "This payout would exceed the listing's funded budget."
            reference = f"MOCK-PAYOUT-{escrow.pk}" + (f"-{assignment.pk}" if escrow.listing.required_workers > 1 else "")
            assignment.payout_amount_minor = gross_amount
            assignment.platform_fee_minor = fee
            assignment.worker_amount_minor = worker_amount
            assignment.payout_phone = phone
            assignment.payment_status = Assignment.PaymentStatus.PAID
            assignment.payment_reference = reference
            assignment.payment_updated_at = timezone.now()
            assignment.payout_request_reference = reference
            assignment.save(update_fields=["payment_status", "payment_reference", "payment_updated_at", "payout_request_reference", "payout_amount_minor", "platform_fee_minor", "worker_amount_minor", "payout_phone", "updated_at"])
            _record_settlement(escrow, assignment, reference, is_mock=True)
            escrow.payout_reference = reference
            escrow.payout_phone = phone
            escrow.last_error = ""
            escrow.save(update_fields=["payout_reference", "payout_phone", "last_error", "updated_at"])
            _refresh_escrow_payout_totals(escrow)
            if escrow.status == ListingEscrow.Status.PAID:
                escrow.listing.status = WorkListing.Status.CLOSED
                escrow.listing.close_reason = WorkListing.CloseReason.HEADCOUNT
                escrow.listing.save(update_fields=["status", "close_reason", "updated_at"])
            AssignmentEvent.objects.create(assignment=assignment, actor=assignment.assigned_by, from_status=assignment.status, to_status=assignment.status, note="Mock payout recorded. No money was transferred; ledger split is simulated.")
        return True, f"Mock payout recorded: {gross_amount // 100:,} KES earned, {worker_amount // 100:,} KES to the worker and {fee // 100:,} KES DWP fee. No money was transferred."

    request_reference = f"DWP-PAYOUT-{escrow.pk}-{assignment.pk}-{uuid.uuid4().hex[:12]}"
    with transaction.atomic():
        escrow = ListingEscrow.objects.select_for_update().get(pk=escrow.pk)
        assignment = Assignment.objects.select_for_update().get(pk=assignment.pk)
        if escrow.status not in [ListingEscrow.Status.HELD, ListingEscrow.Status.PAID]:
            return False, "The funded budget is not available for payout."
        reserved = Assignment.objects.filter(listing=assignment.listing, payment_status__in=[Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.PAID, Assignment.PaymentStatus.REVIEW_REQUIRED]).exclude(pk=assignment.pk).aggregate(total=Sum("payout_amount_minor"))["total"] or 0
        if reserved + gross_amount > escrow.amount_minor:
            return False, "This payout would exceed the listing's funded budget."
        assignment.payment_status = Assignment.PaymentStatus.PENDING
        assignment.payout_amount_minor = gross_amount
        assignment.platform_fee_minor = fee
        assignment.worker_amount_minor = worker_amount
        assignment.payout_phone = phone
        assignment.payout_request_reference = request_reference
        assignment.payment_reference = request_reference
        assignment.save(update_fields=["payment_status", "payout_amount_minor", "platform_fee_minor", "worker_amount_minor", "payout_phone", "payout_request_reference", "payment_reference", "updated_at"])

    try:
        response, conversation_id = daraja.b2c_payment(phone, worker_amount, request_reference, "worker payment")
    except daraja.DarajaError as exc:
        uncertain = getattr(exc, "may_have_succeeded", False)
        Assignment.objects.filter(pk=assignment.pk).update(payment_status=Assignment.PaymentStatus.REVIEW_REQUIRED if uncertain else Assignment.PaymentStatus.FAILED)
        if not uncertain:
            Assignment.objects.filter(pk=assignment.pk).update(payout_amount_minor=0, platform_fee_minor=0, worker_amount_minor=0)
        ListingEscrow.objects.filter(pk=escrow.pk).update(last_error=str(exc), updated_at=timezone.now())
        return False, str(exc)

    Assignment.objects.filter(pk=assignment.pk).update(payout_conversation_id=conversation_id)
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
            received_minor = int((Decimal(str(metadata.get("Amount", 0))) * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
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
    event_type = "b2c_timeout" if timed_out else "b2c_result"
    event, created = _callback_event(f"{event_type}:{conversation_id}", event_type, payload)
    if not created:
        return

    bonus_match = Q(conversation_id=conversation_id)
    if originator_id:
        bonus_match |= Q(request_reference=originator_id)
    bonus_target = PerformanceBonusPayment.objects.filter(bonus_match).first()
    if bonus_target:
        with transaction.atomic():
            payment = PerformanceBonusPayment.objects.select_for_update().get(pk=bonus_target.pk)
            if timed_out:
                if payment.status == PerformanceBonusPayment.Status.PENDING:
                    payment.status = PerformanceBonusPayment.Status.REVIEW_REQUIRED
                    payment.save(update_fields=["status", "updated_at"])
            elif int(result.get("ResultCode", -1)) == 0:
                params = {item.get("Key"): item.get("Value") for item in result.get("ResultParameters", {}).get("ResultParameter", [])}
                receipt = str(params.get("TransactionReceipt", "")) or conversation_id
                if payment.status in [PerformanceBonusPayment.Status.PENDING, PerformanceBonusPayment.Status.REVIEW_REQUIRED]:
                    payment.status = PerformanceBonusPayment.Status.PAID
                    payment.payment_reference = receipt
                    payment.save(update_fields=["status", "payment_reference", "updated_at"])
                    _record_performance_bonus(payment, receipt)
            elif payment.status in [PerformanceBonusPayment.Status.PENDING, PerformanceBonusPayment.Status.REVIEW_REQUIRED]:
                payment.status = PerformanceBonusPayment.Status.FAILED
                payment.save(update_fields=["status", "updated_at"])
        event.processed_at = timezone.now()
        event.save(update_fields=["processed_at"])
        return

    from apps.administration.models import AdminAuditEvent, AdminPayrollItem, AdminPayrollPayment, AdminPayrollPeriod
    admin_payroll_match = Q(conversation_id=conversation_id)
    if originator_id:
        admin_payroll_match |= Q(request_reference=originator_id)
    payroll_target = AdminPayrollPayment.objects.filter(admin_payroll_match).first()
    if payroll_target:
        with transaction.atomic():
            payment = AdminPayrollPayment.objects.select_for_update().select_related("item__period", "item__user").get(pk=payroll_target.pk)
            item = AdminPayrollItem.objects.select_for_update().get(pk=payment.item_id)
            if timed_out:
                if payment.status == AdminPayrollPayment.Status.PENDING:
                    payment.status = AdminPayrollPayment.Status.REVIEW
                    payment.last_error = result.get("ResultDesc", "M-Pesa payroll timed out; reconciliation is required before retry.")
                    payment.save(update_fields=["status", "last_error", "updated_at"])
                    item.status = AdminPayrollItem.Status.REVIEW
                    item.save(update_fields=["status", "updated_at"])
                    AdminAuditEvent.objects.create(
                        actor=payment.initiated_by, action="payroll.provider_timeout", target_type="admin_payroll_payment",
                        target_id=str(payment.pk), reason=payment.last_error,
                        details={"item_id": item.pk, "period_id": item.period_id, "conversation_id": conversation_id},
                    )
            elif int(result.get("ResultCode", -1)) == 0:
                params = {entry.get("Key"): entry.get("Value") for entry in result.get("ResultParameters", {}).get("ResultParameter", [])}
                receipt = str(params.get("TransactionReceipt", "")) or conversation_id
                if payment.status in [AdminPayrollPayment.Status.PENDING, AdminPayrollPayment.Status.REVIEW]:
                    payment.status = AdminPayrollPayment.Status.PAID
                    payment.payment_reference = receipt
                    payment.last_error = ""
                    payment.save(update_fields=["status", "payment_reference", "last_error", "updated_at"])
                    item.status = AdminPayrollItem.Status.PAID
                    item.save(update_fields=["status", "updated_at"])
                    record_admin_payroll(payment, receipt)
                    AdminAuditEvent.objects.create(
                        actor=payment.initiated_by, action="payroll.provider_confirmed", target_type="admin_payroll_payment",
                        target_id=str(payment.pk), reason="The payment provider confirmed the payroll disbursement.",
                        details={"item_id": item.pk, "period_id": item.period_id, "conversation_id": conversation_id,
                                 "payment_reference": receipt, "amount_minor": item.gross_amount_minor, "currency": item.currency},
                    )
            elif payment.status in [AdminPayrollPayment.Status.PENDING, AdminPayrollPayment.Status.REVIEW]:
                payment.status = AdminPayrollPayment.Status.FAILED
                payment.last_error = result.get("ResultDesc", "Daraja reported that payroll payment failed.")
                payment.save(update_fields=["status", "last_error", "updated_at"])
                item.status = AdminPayrollItem.Status.FAILED
                item.save(update_fields=["status", "updated_at"])
                AdminAuditEvent.objects.create(
                    actor=payment.initiated_by, action="payroll.provider_failed", target_type="admin_payroll_payment",
                    target_id=str(payment.pk), reason=payment.last_error,
                    details={"item_id": item.pk, "period_id": item.period_id, "conversation_id": conversation_id},
                )
            period = item.period
            statuses = list(period.items.values_list("status", flat=True))
            if statuses and all(value == AdminPayrollItem.Status.PAID for value in statuses):
                period.status = AdminPayrollPeriod.Status.PAID
            elif AdminPayrollItem.Status.REVIEW in statuses:
                period.status = AdminPayrollPeriod.Status.REVIEW
            elif AdminPayrollItem.Status.PROCESSING in statuses:
                period.status = AdminPayrollPeriod.Status.PROCESSING
            else:
                period.status = AdminPayrollPeriod.Status.PARTIAL
            period.save(update_fields=["status", "updated_at"])
        event.processed_at = timezone.now()
        event.save(update_fields=["processed_at"])
        return

    assignment_match = Q(payout_conversation_id=conversation_id)
    if originator_id:
        assignment_match |= Q(payout_request_reference=originator_id)
    assignment_target = Assignment.objects.filter(assignment_match).first()
    if assignment_target:
        with transaction.atomic():
            assignment = Assignment.objects.select_for_update().get(pk=assignment_target.pk)
            escrow = ListingEscrow.objects.select_for_update().select_related("listing__organization").get(listing=assignment.listing)
            if timed_out:
                if assignment.payment_status == Assignment.PaymentStatus.PENDING:
                    assignment.payment_status = Assignment.PaymentStatus.REVIEW_REQUIRED
                    assignment.save(update_fields=["payment_status", "updated_at"])
                    escrow.last_error = result.get("ResultDesc", "M-Pesa payout timed out; reconciliation is required before retry.")
                    escrow.save(update_fields=["last_error", "updated_at"])
            elif int(result.get("ResultCode", -1)) == 0:
                params = {item.get("Key"): item.get("Value") for item in result.get("ResultParameters", {}).get("ResultParameter", [])}
                receipt = str(params.get("TransactionReceipt", "")) or conversation_id
                if assignment.payment_status in [Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.REVIEW_REQUIRED]:
                    assignment.payment_status = Assignment.PaymentStatus.PAID
                    assignment.payment_reference = receipt
                    assignment.payment_updated_at = timezone.now()
                    assignment.save(update_fields=["payment_status", "payment_reference", "payment_updated_at", "updated_at"])
                    _record_settlement(escrow, assignment, receipt)
                    AssignmentEvent.objects.create(assignment=assignment, actor=assignment.assigned_by, from_status=assignment.status, to_status=assignment.status, note=f"Daraja confirmed worker payout {receipt}; 75% worker, 25% platform fee.")
                    escrow.last_error = ""
                    _refresh_escrow_payout_totals(escrow)
                    if escrow.status == ListingEscrow.Status.PAID:
                        escrow.listing.status = WorkListing.Status.CLOSED
                        escrow.listing.close_reason = WorkListing.CloseReason.HEADCOUNT
                        escrow.listing.save(update_fields=["status", "close_reason", "updated_at"])
            else:
                if assignment.payment_status in [Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.REVIEW_REQUIRED]:
                    assignment.payment_status = Assignment.PaymentStatus.FAILED
                    assignment.payout_amount_minor = 0
                    assignment.platform_fee_minor = 0
                    assignment.worker_amount_minor = 0
                    assignment.save(update_fields=["payment_status", "payout_amount_minor", "platform_fee_minor", "worker_amount_minor", "updated_at"])
                escrow.last_error = result.get("ResultDesc", "Daraja reported that the payment failed.")
                escrow.save(update_fields=["last_error", "updated_at"])
        event.processed_at = timezone.now()
        event.save(update_fields=["processed_at"])
        return

    match = Q(payout_conversation_id=conversation_id)
    if originator_id:
        match |= Q(payout_reference=originator_id)
    target = ListingEscrow.objects.filter(match).first()
    if target is None:
        raise ValueError("The M-Pesa payout callback does not match a payout request.")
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
                assignment = Assignment.objects.select_for_update().filter(listing=escrow.listing).exclude(payment_status=Assignment.PaymentStatus.PAID).first()
                if assignment:
                    assignment.payout_amount_minor = escrow.worker_amount_minor + escrow.platform_fee_minor
                    assignment.platform_fee_minor = escrow.platform_fee_minor
                    assignment.worker_amount_minor = escrow.worker_amount_minor
                    assignment.payment_status = Assignment.PaymentStatus.PAID
                    assignment.payment_reference = receipt or conversation_id
                    assignment.payment_updated_at = timezone.now()
                    assignment.save(update_fields=["payout_amount_minor", "platform_fee_minor", "worker_amount_minor", "payment_status", "payment_reference", "payment_updated_at", "updated_at"])
                    _record_settlement(escrow, assignment, receipt or conversation_id)
                    _refresh_escrow_payout_totals(escrow)
                escrow.last_error = ""
            elif escrow.status == ListingEscrow.Status.REFUND_PENDING or (escrow.status == ListingEscrow.Status.REVIEW_REQUIRED and escrow.payout_reference.startswith("DWP-REFUND-")):
                _record_refund(escrow, receipt or conversation_id)
                escrow.status = ListingEscrow.Status.REFUNDED
                escrow.last_error = ""
        else:
            desc = result.get("ResultDesc", "Daraja reported that the payment failed.")
            if escrow.status in [ListingEscrow.Status.PAYOUT_PENDING, ListingEscrow.Status.REVIEW_REQUIRED] and escrow.payout_reference.startswith("DWP-PAYOUT-"):
                escrow.status = ListingEscrow.Status.PAYOUT_FAILED
                Assignment.objects.filter(listing=escrow.listing, payment_status=Assignment.PaymentStatus.PENDING).update(payment_status=Assignment.PaymentStatus.FAILED, payout_amount_minor=0, platform_fee_minor=0, worker_amount_minor=0)
            elif escrow.status in [ListingEscrow.Status.REFUND_PENDING, ListingEscrow.Status.REVIEW_REQUIRED] and escrow.payout_reference.startswith("DWP-REFUND-"):
                escrow.status = ListingEscrow.Status.REFUND_FAILED
            escrow.last_error = desc
        escrow.save(update_fields=["status", "last_error", "updated_at"])
        event.processed_at = timezone.now()
        event.save(update_fields=["processed_at"])
