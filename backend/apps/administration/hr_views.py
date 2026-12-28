from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.finance import daraja
from apps.finance.models import LedgerAccount, LedgerEntry, LedgerTransaction
from apps.finance.services import record_admin_payroll, record_operational_expense
from .models import (
    AdminAttendanceAdjustment, AdminAttendanceBreak, AdminAttendanceSession,
    AdminAuditEvent, AdminOperationalExpense, AdminPayRate, AdminPayrollBonus, AdminPayrollItem,
    AdminPayrollPayment, AdminPayrollPeriod,
)
from .permissions import IsPlatformAdmin, ROLE_GROUPS, admin_role_for, has_admin_permission
from .totp import verify_code


class IsFinanceOrSuperAdmin(IsPlatformAdmin):
    message = "Human Resources and payroll management is restricted to Finance Admin and Super Admin roles."

    def has_permission(self, request, view):
        return (admin_role_for(request.user) in {"finance_admin", "super_admin"}
                and super().has_permission(request, view))


def staff_queryset():
    User = get_user_model()
    return User.objects.filter(is_staff=True).filter(
        Q(is_superuser=True) | Q(groups__name__in=list(ROLE_GROUPS.values()))
    ).distinct()


def require_financial_reauthentication(request):
    if not settings.ADMIN_MFA_MASTER_KEY:
        raise ValidationError({"mfa_code": "Administrator MFA is not configured. Set ADMIN_MFA_MASTER_KEY and provision staff codes before financial operations."})
    password = str(request.data.get("password", ""))
    code = str(request.data.get("mfa_code", ""))
    if not password or not request.user.check_password(password):
        raise PermissionDenied("Re-enter your current administrator password to continue.")
    if not verify_code(request.user.username, code):
        raise PermissionDenied("A valid six-digit administrator MFA code is required.")


def audit(request, action, target_type, target_id, reason="", details=None):
    return AdminAuditEvent.objects.create(
        actor=request.user, action=action, target_type=target_type,
        target_id=str(target_id), reason=reason, details=details or {},
    )


def staff_label(user):
    return {"id": user.pk, "name": user.display_name or user.username, "username": user.username,
            "email": user.email, "role": admin_role_for(user) or "unassigned_admin"}


def attendance_pay_estimate(session):
    """Calculate an informational estimate using the same effective rate and rounding as payroll."""
    rate = AdminPayRate.objects.filter(
        user_id=session.user_id,
        approved_by__isnull=False,
        effective_from__lte=timezone.localtime(session.clocked_in_at).date(),
    ).order_by("-effective_from", "-pk").first()
    if not rate:
        return {"hourly_rate": None, "estimated_pay_minor": None, "currency": "KES", "earnings_status": "rate_not_set"}

    seconds = session.payable_seconds()
    approved_delta = sum(
        adjustment.seconds_delta
        for adjustment in session.adjustments.all()
        if adjustment.status == AdminAttendanceAdjustment.Status.APPROVED
    )
    payable_seconds = max(0, seconds + approved_delta)
    estimated_minor = int(
        (rate.hourly_rate * Decimal(100) * Decimal(payable_seconds) / Decimal(3600))
        .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    return {
        "hourly_rate": str(rate.hourly_rate),
        "estimated_pay_minor": estimated_minor,
        "currency": rate.currency,
        "earnings_status": "approved_attendance" if session.status == AdminAttendanceSession.Status.APPROVED else "pending_attendance",
    }


def unbatched_approved_attendance(user=None):
    """Return approved attendance which has not already been snapshotted in payroll."""
    items = AdminPayrollItem.objects.select_related("period").all()
    if user is not None:
        items = items.filter(user=user)
    covered_session_ids = set()
    legacy_periods = {}
    for item in items.only("user_id", "rate_snapshot", "payable_seconds", "period__start_date", "period__end_date"):
        snapshots = item.rate_snapshot if isinstance(item.rate_snapshot, list) else []
        snapshot_ids = {entry.get("session_id") for entry in snapshots if isinstance(entry, dict) and entry.get("session_id")}
        covered_session_ids.update(snapshot_ids)
        if item.payable_seconds and not snapshot_ids:
            legacy_periods.setdefault(item.user_id, []).append((item.period.start_date, item.period.end_date))

    sessions = AdminAttendanceSession.objects.filter(
        status=AdminAttendanceSession.Status.APPROVED,
        clocked_out_at__isnull=False,
    ).select_related("user").prefetch_related("breaks", "adjustments")
    if user is not None:
        sessions = sessions.filter(user=user)

    result = []
    for session in sessions:
        if session.pk in covered_session_ids:
            continue
        completed_on = timezone.localtime(session.clocked_out_at).date()
        if any(start <= completed_on <= end for start, end in legacy_periods.get(session.user_id, [])):
            continue
        estimate = attendance_pay_estimate(session)
        if estimate["estimated_pay_minor"] is not None:
            result.append({"session": session, "estimate": estimate})
    return result


def accrued_attendance_totals(rows=None):
    totals = {}
    for row in rows if rows is not None else unbatched_approved_attendance():
        estimate = row["estimate"]
        code = estimate["currency"]
        totals[code] = totals.get(code, 0) + estimate["estimated_pay_minor"]
    return totals


def serialize_session(session, include_breaks=True):
    result = {
        "id": session.pk, "user": session.user_id, "staff_name": session.user.display_name or session.user.username,
        "role": admin_role_for(session.user) or "unassigned_admin", "clocked_in_at": session.clocked_in_at,
        "clocked_out_at": session.clocked_out_at, "status": session.status,
        "payable_seconds": session.payable_seconds(), "approved_by": session.approved_by_id,
        "approved_at": session.approved_at, "approval_reason": session.approval_reason,
        "created_at": session.created_at,
        **attendance_pay_estimate(session),
        "adjustments": [{"id": item.pk, "requested_by": item.requested_by_id,
                         "seconds_delta": item.seconds_delta, "reason": item.reason,
                         "status": item.status, "created_at": item.created_at, "decided_by": item.decided_by_id}
                        for item in session.adjustments.all()],
    }
    if include_breaks:
        result["breaks"] = [{"id": item.pk, "started_at": item.started_at, "ended_at": item.ended_at}
                            for item in session.breaks.all()]
    return result


def serialize_rate(rate):
    return {"id": rate.pk, "user": rate.user_id, "staff_name": rate.user.display_name or rate.user.username,
            "hourly_rate": str(rate.hourly_rate), "currency": rate.currency,
            "effective_from": rate.effective_from, "reason": rate.reason,
            "created_by": rate.created_by_id, "approved_by": rate.approved_by_id,
            "approved_at": rate.approved_at, "status": "approved" if rate.approved_by_id else "pending",
            "created_at": rate.created_at}


def serialize_payroll_period(period):
    items = list(period.items.select_related("user").prefetch_related("payment_attempts"))
    return {
        "id": period.pk, "start_date": period.start_date, "end_date": period.end_date,
        "status": period.status, "created_by": period.created_by_id,
        "created_by_name": period.created_by.display_name or period.created_by.username,
        "approved_by": period.approved_by_id, "approved_at": period.approved_at,
        "approval_reason": period.approval_reason, "created_at": period.created_at,
        "total_amount_minor": sum(item.gross_amount_minor for item in items),
        "item_count": len(items), "items": [serialize_payroll_item(item) for item in items],
        "bonuses": [{"id": bonus.pk, "user": bonus.user_id, "staff_name": bonus.user.display_name or bonus.user.username,
                     "amount_minor": bonus.amount_minor, "reason": bonus.reason, "status": bonus.status,
                     "created_by": bonus.created_by_id, "approved_by": bonus.approved_by_id}
                    for bonus in period.bonuses.select_related("user")],
    }


def serialize_payroll_item(item):
    return {**staff_label(item.user), "id": item.pk, "user_id": item.user_id,
            "hourly_rate_snapshot": str(item.hourly_rate_snapshot),
            "rate_snapshot": item.rate_snapshot, "payable_seconds": item.payable_seconds,
            "base_amount_minor": item.base_amount_minor, "bonus_amount_minor": item.bonus_amount_minor,
            "adjustment_amount_minor": item.adjustment_amount_minor, "gross_amount_minor": item.gross_amount_minor,
            "currency": item.currency, "status": item.status, "payment_phone": mask_phone(item.payment_phone),
            "approved_by": item.approved_by_id, "approved_at": item.approved_at,
            "approval_reason": item.approval_reason}


def mask_phone(value):
    digits = str(value or "")
    return f"••••{digits[-4:]}" if len(digits) > 4 else ("Not set" if not digits else "••••")


class AdminHROverviewView(APIView):
    permission_resource = "hr_staff"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get(self, request):
        staff = staff_queryset()
        totals = {}
        if has_admin_permission(request.user, "financial_reports", "view"):
            ledger = LedgerEntry.objects.values("transaction__kind", "transaction__currency").annotate(
                credits=Sum("credit_minor"), debits=Sum("debit_minor"))
            for row in ledger:
                totals.setdefault(row["transaction__kind"], {})[row["transaction__currency"]] = {
                    "credits": row["credits"] or 0, "debits": row["debits"] or 0,
                }
        now = timezone.now()
        current_month = now.date().replace(day=1)
        payroll_visible = has_admin_permission(request.user, "payroll", "view")
        attendance_visible = has_admin_permission(request.user, "hr_attendance", "view")
        recent_periods = AdminPayrollPeriod.objects.order_by("-start_date")[:6] if payroll_visible else []
        outstanding_by_currency = {}
        if payroll_visible:
            item_totals = AdminPayrollItem.objects.exclude(status=AdminPayrollItem.Status.PAID).values("currency").annotate(total=Sum("gross_amount_minor"))
            for row in item_totals:
                outstanding_by_currency[row["currency"]] = row["total"] or 0
            for code, amount in accrued_attendance_totals().items():
                outstanding_by_currency[code] = outstanding_by_currency.get(code, 0) + amount
        return Response({
            "total_staff": staff.count(),
            "clocked_in": AdminAttendanceSession.objects.filter(user__in=staff, clocked_out_at__isnull=True).count() if attendance_visible else 0,
            "pending_attendance": AdminAttendanceSession.objects.filter(user__in=staff, status=AdminAttendanceSession.Status.PENDING).count() if attendance_visible else 0,
            "pending_adjustments": AdminAttendanceAdjustment.objects.filter(status=AdminAttendanceAdjustment.Status.PENDING).count() if attendance_visible else 0,
            "outstanding_payroll_minor": outstanding_by_currency.get("KES", 0),
            "outstanding_payroll_by_currency": outstanding_by_currency,
            "financial_totals": totals,
            "payroll_trend": [{"start_date": period.start_date, "end_date": period.end_date,
                               "amount_minor": period.items.aggregate(total=Sum("gross_amount_minor"))["total"] or 0,
                               "status": period.status} for period in reversed(list(recent_periods))],
            "month_start": current_month,
        })


class AdminFinancialReportsView(APIView):
    permission_resource = "financial_reports"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get(self, request):
        rows = LedgerEntry.objects.values("transaction__kind", "transaction__currency").annotate(
            credits=Sum("credit_minor"), debits=Sum("debit_minor"))
        totals = {}
        for row in rows:
            totals.setdefault(row["transaction__kind"], {})[row["transaction__currency"]] = {
                "credits": row["credits"] or 0, "debits": row["debits"] or 0,
            }
        return Response({"financial_totals": totals})


class AdminHRStaffView(APIView):
    permission_resource = "hr_staff"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get(self, request):
        users = staff_queryset().order_by("display_name", "username")
        rows = []
        for user in users:
            rate = AdminPayRate.objects.filter(user=user, approved_by__isnull=False, effective_from__lte=timezone.localdate()).order_by("-effective_from", "-pk").first()
            open_session = AdminAttendanceSession.objects.filter(user=user, clocked_out_at__isnull=True).first()
            show_rates = has_admin_permission(request.user, "pay_rates", "view")
            rows.append({**staff_label(user), "is_active": user.is_active, "phone": mask_phone(user.phone_number),
                         "hourly_rate": str(rate.hourly_rate) if rate and show_rates else None,
                         "rate_effective_from": rate.effective_from if rate and show_rates else None,
                         "attendance_status": "clocked_in" if open_session else "clocked_out"})
        return Response({"count": len(rows), "results": rows})


class AdminMyAttendanceView(APIView):
    permission_resource = "my_attendance"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        sessions = AdminAttendanceSession.objects.filter(user=request.user).select_related("user", "approved_by").prefetch_related("breaks", "adjustments")[:100]
        open_session = next((session for session in sessions if session.clocked_out_at is None), None)
        return Response({"current": serialize_session(open_session) if open_session else None,
                         "results": [serialize_session(session) for session in sessions]})


class AdminMyAttendanceActionView(APIView):
    permission_resource = "my_attendance"
    permission_action = "create"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def post(self, request):
        action = str(request.data.get("action", ""))
        now = timezone.now()
        with transaction.atomic():
            open_session = AdminAttendanceSession.objects.select_for_update().filter(user=request.user, clocked_out_at__isnull=True).first()
            if action == "clock_in":
                if open_session:
                    raise ValidationError("You are already clocked in.")
                try:
                    session = AdminAttendanceSession.objects.create(user=request.user, clocked_in_at=now)
                except IntegrityError as exc:
                    raise ValidationError("An active attendance session already exists.") from exc
                audit(request, "attendance.clocked_in", "admin_attendance", session.pk)
            elif action == "clock_out":
                if not open_session:
                    raise ValidationError("Clock in before ending an attendance session.")
                if open_session.breaks.filter(ended_at__isnull=True).exists():
                    raise ValidationError("End your active break before clocking out.")
                if now - open_session.clocked_in_at < timedelta(seconds=30):
                    raise ValidationError("Attendance sessions must be at least 30 seconds long.")
                open_session.clocked_out_at = now
                open_session.status = AdminAttendanceSession.Status.PENDING
                open_session.save(update_fields=["clocked_out_at", "status", "updated_at"])
                session = open_session
                audit(request, "attendance.clocked_out", "admin_attendance", session.pk,
                      details={"payable_seconds": session.payable_seconds()})
            elif action == "break_start":
                if not open_session:
                    raise ValidationError("Clock in before starting a break.")
                if open_session.breaks.filter(ended_at__isnull=True).exists():
                    raise ValidationError("A break is already active.")
                AdminAttendanceBreak.objects.create(session=open_session, started_at=now)
                session = open_session
                audit(request, "attendance.break_started", "admin_attendance", session.pk)
            elif action == "break_end":
                if not open_session:
                    raise ValidationError("There is no active attendance session.")
                pause = open_session.breaks.select_for_update().filter(ended_at__isnull=True).first()
                if not pause:
                    raise ValidationError("There is no active break to end.")
                pause.ended_at = now
                pause.save(update_fields=["ended_at"])
                session = open_session
                audit(request, "attendance.break_ended", "admin_attendance", session.pk)
            else:
                raise ValidationError({"action": "Choose clock_in, clock_out, break_start, or break_end."})
        session.refresh_from_db()
        return Response(serialize_session(session), status=status.HTTP_200_OK)


class AdminAttendanceListView(APIView):
    admin_permission_any = (("hr_attendance", "view"), ("my_attendance", "view"))
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get(self, request):
        all_access = has_admin_permission(request.user, "hr_attendance", "view")
        sessions = AdminAttendanceSession.objects.select_related("user", "approved_by").prefetch_related("breaks", "adjustments")
        if not all_access:
            sessions = sessions.filter(user=request.user)
        if request.query_params.get("status"):
            sessions = sessions.filter(status=request.query_params["status"])
        if request.query_params.get("user") and all_access:
            sessions = sessions.filter(user_id=request.query_params["user"])
        return Response({"count": sessions.count(), "results": [serialize_session(session) for session in sessions[:200]]})


class AdminAttendanceDecisionView(APIView):
    permission_resource = "hr_attendance"
    permission_action = "approve"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def post(self, request, pk):
        decision = request.data.get("decision")
        reason = str(request.data.get("reason", "")).strip()
        if decision not in {"approve", "reject"} or not reason:
            raise ValidationError("Choose approve or reject and provide a reason.")
        with transaction.atomic():
            session = AdminAttendanceSession.objects.select_for_update().select_related("user").get(pk=pk)
            if session.user_id == request.user.pk:
                raise PermissionDenied("Administrators cannot approve their own attendance.")
            if session.status != AdminAttendanceSession.Status.PENDING:
                raise ValidationError("Only pending clocked-out attendance can be reviewed.")
            session.status = AdminAttendanceSession.Status.APPROVED if decision == "approve" else AdminAttendanceSession.Status.REJECTED
            session.approved_by = request.user
            session.approved_at = timezone.now()
            session.approval_reason = reason
            session.save(update_fields=["status", "approved_by", "approved_at", "approval_reason", "updated_at"])
            audit(request, f"attendance.{decision}d", "admin_attendance", session.pk, reason,
                  {"staff_id": session.user_id, "payable_seconds": session.payable_seconds()})
        return Response(serialize_session(session))


class AdminAttendanceAdjustmentView(APIView):
    permission_resource = "my_attendance"
    permission_action = "create"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def post(self, request):
        try:
            session_id = int(request.data.get("session_id"))
            delta = int(request.data.get("seconds_delta"))
        except (TypeError, ValueError):
            raise ValidationError("A session and whole number of seconds are required.")
        reason = str(request.data.get("reason", "")).strip()
        if not reason or delta == 0 or abs(delta) > 18 * 3600:
            raise ValidationError("Provide a reason and a non-zero adjustment of no more than 18 hours.")
        session = AdminAttendanceSession.objects.filter(pk=session_id, user=request.user, clocked_out_at__isnull=False).first()
        if not session:
            raise PermissionDenied("Attendance adjustments can only be requested for your own clocked-out session.")
        adjustment = AdminAttendanceAdjustment.objects.create(session=session, requested_by=request.user,
                                                              seconds_delta=delta, reason=reason)
        audit(request, "attendance.adjustment_requested", "attendance_adjustment", adjustment.pk, reason,
              {"session_id": session.pk, "seconds_delta": delta})
        return Response({"id": adjustment.pk, "status": adjustment.status}, status=status.HTTP_201_CREATED)


class AdminAttendanceAdjustmentDecisionView(APIView):
    permission_resource = "hr_attendance"
    permission_action = "approve"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def post(self, request, pk):
        decision = request.data.get("decision")
        reason = str(request.data.get("reason", "")).strip()
        if decision not in {"approve", "reject"} or not reason:
            raise ValidationError("Choose approve or reject and provide a reason.")
        with transaction.atomic():
            adjustment = AdminAttendanceAdjustment.objects.select_for_update().select_related("session").get(pk=pk)
            if adjustment.requested_by_id == request.user.pk:
                raise PermissionDenied("You cannot approve your own attendance adjustment.")
            if adjustment.status != AdminAttendanceAdjustment.Status.PENDING:
                raise ValidationError("This adjustment has already been decided.")
            if decision == "approve":
                effective = adjustment.session.payable_seconds() + adjustment.seconds_delta
                other_adjustments = adjustment.session.adjustments.filter(status=AdminAttendanceAdjustment.Status.APPROVED).aggregate(total=Sum("seconds_delta"))["total"] or 0
                if effective + other_adjustments < 0:
                    raise ValidationError("The approved adjustment would make payable hours negative.")
            adjustment.status = AdminAttendanceAdjustment.Status.APPROVED if decision == "approve" else AdminAttendanceAdjustment.Status.REJECTED
            adjustment.decided_by = request.user
            adjustment.decided_at = timezone.now()
            adjustment.decision_reason = reason
            adjustment.save(update_fields=["status", "decided_by", "decided_at", "decision_reason"])
            audit(request, f"attendance.adjustment_{decision}d", "attendance_adjustment", adjustment.pk, reason,
                  {"session_id": adjustment.session_id, "seconds_delta": adjustment.seconds_delta})
        return Response({"id": adjustment.pk, "status": adjustment.status})


class AdminPayRateView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get_admin_permission(self, request):
        return "pay_rates", "view" if request.method == "GET" else "create"

    def get(self, request):
        rates = AdminPayRate.objects.select_related("user", "created_by", "approved_by")
        if request.query_params.get("user"):
            rates = rates.filter(user_id=request.query_params["user"])
        return Response({"count": rates.count(), "results": [serialize_rate(rate) for rate in rates[:300]]})

    def post(self, request):
        try:
            target_id = int(request.data.get("user_id"))
            rate = Decimal(str(request.data.get("hourly_rate", "")))
            effective = date.fromisoformat(str(request.data.get("effective_from", "")))
        except (TypeError, ValueError, InvalidOperation):
            raise ValidationError("Provide a staff account, a valid hourly rate, and an effective date.")
        reason = str(request.data.get("reason", "")).strip()
        target = staff_queryset().filter(pk=target_id).first()
        if not target:
            raise ValidationError("The selected account is not an administrative staff member.")
        if not rate.is_finite() or rate <= 0 or rate > Decimal("1000000") or not reason:
            raise ValidationError("Hourly pay must be positive and bounded, and a reason is required.")
        if effective < timezone.localdate() - timedelta(days=30):
            raise ValidationError("Pay rates cannot be backdated by more than 30 days.")
        try:
            entry = AdminPayRate.objects.create(user=target, hourly_rate=rate.quantize(Decimal("0.01")),
                                                effective_from=effective, reason=reason, created_by=request.user,
                                                approved_by=request.user, approved_at=timezone.now())
        except IntegrityError as exc:
            raise ValidationError("The pay-rate record could not be saved. Check the staff member and effective date.") from exc
        audit(request, "pay_rate.created_and_activated", "admin_pay_rate", entry.pk, reason,
              {"staff_id": target.pk, "hourly_rate": str(entry.hourly_rate), "effective_from": effective.isoformat(),
               "pay_rate_id": entry.pk})
        return Response(serialize_rate(entry), status=status.HTTP_201_CREATED)


class AdminPayRateDecisionView(APIView):
    permission_resource = "pay_rates"
    permission_action = "approve"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def post(self, request, pk):
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise ValidationError("An approval reason is required.")
        with transaction.atomic():
            rate = AdminPayRate.objects.select_for_update().select_related("created_by").get(pk=pk)
            if rate.approved_by_id:
                raise ValidationError("This pay rate has already been approved.")
            if rate.created_by_id == request.user.pk:
                raise PermissionDenied("Pay-rate changes require approval by a different administrator.")
            rate.approved_by = request.user
            rate.approved_at = timezone.now()
            rate.save()
            audit(request, "pay_rate.approved", "admin_pay_rate", rate.pk, reason,
                  {"staff_id": rate.user_id, "hourly_rate": str(rate.hourly_rate)})
        return Response(serialize_rate(rate))


def _minor_from_kes(value):
    try:
        amount = Decimal(str(value)) * Decimal(100)
    except (InvalidOperation, TypeError):
        raise ValidationError("Enter a valid KES amount.")
    if not amount.is_finite() or amount <= 0 or amount != amount.to_integral_value() or amount > 10**12:
        raise ValidationError("The KES amount must be positive and no more than two decimal places.")
    return int(amount)


class AdminPayrollPeriodListView(APIView):
    permission_resource = "payroll"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get(self, request):
        periods = AdminPayrollPeriod.objects.select_related("created_by", "approved_by").prefetch_related(
            "items__user", "items__payment_attempts", "bonuses__user")
        try:
            payment_mode = daraja.payment_mode()
        except daraja.DarajaError:
            payment_mode = "unavailable"
        attendance_rows = unbatched_approved_attendance()
        attendance_by_staff = {}
        for row in attendance_rows:
            session, estimate = row["session"], row["estimate"]
            staff = attendance_by_staff.setdefault(session.user_id, {
                "user_id": session.user_id, "staff_name": session.user.display_name or session.user.username,
                "username": session.user.username, "role": admin_role_for(session.user) or "unassigned_admin",
                "payable_seconds": 0, "amounts_by_currency": {}, "sessions": 0,
            })
            staff["payable_seconds"] += session.payable_seconds() + sum(
                adjustment.seconds_delta for adjustment in session.adjustments.all()
                if adjustment.status == AdminAttendanceAdjustment.Status.APPROVED
            )
            staff["amounts_by_currency"][estimate["currency"]] = staff["amounts_by_currency"].get(estimate["currency"], 0) + estimate["estimated_pay_minor"]
            staff["sessions"] += 1
        return Response({"count": periods.count(), "payment_mode": payment_mode,
                         "unbatched_attendance": list(attendance_by_staff.values()),
                         "unbatched_attendance_by_currency": accrued_attendance_totals(attendance_rows),
                         "results": [serialize_payroll_period(period) for period in periods[:80]]})

    def post(self, request):
        reason = str(request.data.get("reason", "")).strip()
        try:
            start = date.fromisoformat(str(request.data.get("start_date", "")))
            end = date.fromisoformat(str(request.data.get("end_date", "")))
        except ValueError:
            raise ValidationError("Choose a valid start and end date.")
        if not reason:
            raise ValidationError("A reason is required to create a payroll period.")
        if end < start or (end - start).days > 62:
            raise ValidationError("A payroll period must be chronological and no longer than 63 days.")
        with transaction.atomic():
            if AdminPayrollPeriod.objects.filter(start_date__lte=end, end_date__gte=start).exists():
                raise ValidationError("Payroll periods cannot overlap. Review the existing period before creating another.")
            period = AdminPayrollPeriod.objects.create(start_date=start, end_date=end, created_by=request.user)
            audit(request, "payroll.period_created", "admin_payroll_period", period.pk, reason,
                  {"start_date": start.isoformat(), "end_date": end.isoformat()})
        return Response(serialize_payroll_period(period), status=status.HTTP_201_CREATED)


class AdminPayrollBonusView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get_admin_permission(self, request):
        return "payroll", "create" if request.method == "POST" else "view"

    def post(self, request):
        try:
            period_id = int(request.data.get("period_id"))
            user_id = int(request.data.get("user_id"))
        except (TypeError, ValueError):
            raise ValidationError("Choose a payroll period and staff member.")
        amount = _minor_from_kes(request.data.get("amount_kes"))
        reason = str(request.data.get("reason", "")).strip()
        period = AdminPayrollPeriod.objects.filter(pk=period_id, status=AdminPayrollPeriod.Status.DRAFT).first()
        user = staff_queryset().filter(pk=user_id).first()
        if not period or not user or not reason:
            raise ValidationError("Bonuses require a draft period, an active administrative staff member and a reason.")
        bonus = AdminPayrollBonus.objects.create(period=period, user=user, amount_minor=amount, reason=reason, created_by=request.user)
        audit(request, "payroll.bonus_requested", "admin_payroll_bonus", bonus.pk, reason,
              {"staff_id": user.pk, "amount_minor": amount, "period_id": period.pk})
        return Response({"id": bonus.pk, "status": bonus.status}, status=status.HTTP_201_CREATED)


class AdminPayrollBonusDecisionView(APIView):
    permission_resource = "payroll"
    permission_action = "approve"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def post(self, request, pk):
        decision = request.data.get("decision")
        reason = str(request.data.get("reason", "")).strip()
        if decision not in {"approve", "reject"} or not reason:
            raise ValidationError("Choose approve or reject and provide a reason.")
        with transaction.atomic():
            bonus = AdminPayrollBonus.objects.select_for_update().select_related("period", "created_by").get(pk=pk)
            if bonus.status != AdminPayrollBonus.Status.PENDING or bonus.period.status != AdminPayrollPeriod.Status.DRAFT:
                raise ValidationError("Only pending bonuses in a draft payroll period can be decided.")
            if bonus.created_by_id == request.user.pk:
                raise PermissionDenied("Bonus requests require approval by a different administrator.")
            bonus.status = AdminPayrollBonus.Status.APPROVED if decision == "approve" else AdminPayrollBonus.Status.REJECTED
            bonus.approved_by = request.user
            bonus.decided_at = timezone.now()
            bonus.save(update_fields=["status", "approved_by", "decided_at"])
            audit(request, f"payroll.bonus_{decision}d", "admin_payroll_bonus", bonus.pk, reason)
        return Response({"id": bonus.pk, "status": bonus.status})


def _calculate_period(period, actor):
    if period.status != AdminPayrollPeriod.Status.DRAFT:
        raise ValidationError("Only a draft payroll period can be calculated.")
    if period.bonuses.filter(status=AdminPayrollBonus.Status.PENDING).exists():
        raise ValidationError("Approve or reject every requested bonus before calculating this payroll period.")
    start = timezone.make_aware(datetime.combine(period.start_date, time.min))
    end = timezone.make_aware(datetime.combine(period.end_date + timedelta(days=1), time.min))
    pending = AdminAttendanceSession.objects.filter(clocked_out_at__gte=start, clocked_out_at__lt=end,
                                                     status=AdminAttendanceSession.Status.PENDING).count()
    if pending:
        raise ValidationError("Approve or reject all clocked-out attendance in this period before payroll calculation.")
    open_sessions = AdminAttendanceSession.objects.filter(clocked_in_at__lt=end, clocked_out_at__isnull=True).count()
    if open_sessions:
        raise ValidationError("Staff attendance sessions are still open. Clock out before calculating payroll.")
    computed = {}
    sessions = AdminAttendanceSession.objects.filter(
        clocked_out_at__gte=start, clocked_out_at__lt=end, status=AdminAttendanceSession.Status.APPROVED,
    ).select_related("user").prefetch_related("breaks", "adjustments")
    for session in sessions:
        seconds = session.payable_seconds()
        approved_adjustments = [adjustment for adjustment in session.adjustments.all()
                                if adjustment.status == AdminAttendanceAdjustment.Status.APPROVED]
        delta = sum(adjustment.seconds_delta for adjustment in approved_adjustments)
        payable = seconds + delta
        if payable < 0:
            raise ValidationError(f"Approved attendance adjustments make {session.user.username}'s payable hours negative.")
        rate = AdminPayRate.objects.filter(user=session.user, approved_by__isnull=False,
                                           effective_from__lte=timezone.localtime(session.clocked_in_at).date()).order_by("-effective_from", "-pk").first()
        if not rate:
            raise ValidationError(f"An approved pay rate is required for {session.user.username} before payroll can be calculated.")
        amount = int((rate.hourly_rate * Decimal(100) * Decimal(payable) / Decimal(3600)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        record = computed.setdefault(session.user_id, {"seconds": 0, "base": 0, "adjustment": 0, "latest_rate": rate.hourly_rate, "rates": []})
        ordinary_amount = int((rate.hourly_rate * Decimal(100) * Decimal(seconds) / Decimal(3600)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        record["seconds"] += payable
        record["base"] += ordinary_amount
        record["adjustment"] += amount - ordinary_amount
        record["latest_rate"] = rate.hourly_rate
        record["rates"].append({"rate_id": rate.pk, "hourly_rate": str(rate.hourly_rate), "effective_from": rate.effective_from.isoformat(),
                                "session_id": session.pk, "payable_seconds": payable, "gross_minor": amount})
    for bonus in period.bonuses.filter(status=AdminPayrollBonus.Status.APPROVED).select_related("user"):
        computed.setdefault(bonus.user_id, {"seconds": 0, "base": 0, "adjustment": 0, "latest_rate": Decimal("0.00"), "rates": []})
    if not computed:
        raise ValidationError("There is no approved attendance or approved bonus to include in this payroll period.")
    users = {user.pk: user for user in staff_queryset().filter(pk__in=computed.keys())}
    for user_id, values in computed.items():
        user = users[user_id]
        bonus_amount = period.bonuses.filter(user_id=user_id, status=AdminPayrollBonus.Status.APPROVED).aggregate(total=Sum("amount_minor"))["total"] or 0
        gross = values["base"] + values["adjustment"] + bonus_amount
        if gross < 0:
            raise ValidationError(f"Calculated payroll for {user.username} is below zero.")
        AdminPayrollItem.objects.create(
            period=period, user=user, hourly_rate_snapshot=values["latest_rate"], rate_snapshot=values["rates"],
            payable_seconds=values["seconds"], base_amount_minor=values["base"], bonus_amount_minor=bonus_amount,
            adjustment_amount_minor=values["adjustment"], gross_amount_minor=gross,
            payment_phone=user.phone_number or "",
        )
    period.status = AdminPayrollPeriod.Status.PENDING
    period.save(update_fields=["status", "updated_at"])


def _start_payroll_payment(item, actor):
    """Claim and initiate at most one live provider request per payroll item."""
    with transaction.atomic():
        item = AdminPayrollItem.objects.select_for_update().select_related("period", "user").get(pk=item.pk)
        if item.status == AdminPayrollItem.Status.PAID:
            return "already_paid", None
        active = item.payment_attempts.filter(status__in=[AdminPayrollPayment.Status.INITIATING, AdminPayrollPayment.Status.PENDING, AdminPayrollPayment.Status.REVIEW]).first()
        if active:
            return "already_in_flight", active
        if item.status not in [AdminPayrollItem.Status.READY, AdminPayrollItem.Status.FAILED]:
            return "not_payable", None
        if item.gross_amount_minor <= 0:
            return "zero_amount", None
        attempt = (item.payment_attempts.order_by("-attempt").values_list("attempt", flat=True).first() or 0) + 1
        reference = f"DWP-ADMIN-PAY-{item.period_id}-{item.pk}-{attempt}-{uuid.uuid4().hex[:8]}"
        payment = AdminPayrollPayment.objects.create(item=item, attempt=attempt, request_reference=reference, initiated_by=actor)
        item.status = AdminPayrollItem.Status.PROCESSING
        item.save(update_fields=["status", "updated_at"])
    try:
        mode = daraja.payment_mode()
        if mode == "mock":
            if item.payment_phone:
                # Mock mode permits testing ledger flows without a live phone or provider request.
                normalized = item.payment_phone
            else:
                normalized = "mock"
            with transaction.atomic():
                payment = AdminPayrollPayment.objects.select_for_update().get(pk=payment.pk)
                payment.status = AdminPayrollPayment.Status.PAID
                payment.payment_reference = f"MOCK-ADMIN-PAY-{payment.pk}"
                payment.save(update_fields=["status", "payment_reference", "updated_at"])
                item.status = AdminPayrollItem.Status.PAID
                item.save(update_fields=["status", "updated_at"])
                record_admin_payroll(payment, payment.payment_reference, is_mock=True)
            return "paid", payment
        phone = daraja.normalize_msisdn(item.payment_phone)
        response, conversation = daraja.b2c_payment(phone, item.gross_amount_minor, reference, "staff payroll")
        with transaction.atomic():
            payment = AdminPayrollPayment.objects.select_for_update().get(pk=payment.pk)
            payment.conversation_id = conversation
            payment.status = AdminPayrollPayment.Status.PENDING
            payment.save(update_fields=["conversation_id", "status", "updated_at"])
        return "pending", payment
    except (ValueError, daraja.DarajaError) as exc:
        with transaction.atomic():
            payment = AdminPayrollPayment.objects.select_for_update().get(pk=payment.pk)
            payment.status = AdminPayrollPayment.Status.REVIEW if getattr(exc, "may_have_succeeded", False) else AdminPayrollPayment.Status.FAILED
            payment.last_error = str(exc)
            payment.save(update_fields=["status", "last_error", "updated_at"])
            item = AdminPayrollItem.objects.select_for_update().get(pk=item.pk)
            item.status = AdminPayrollItem.Status.REVIEW if payment.status == AdminPayrollPayment.Status.REVIEW else AdminPayrollItem.Status.FAILED
            item.save(update_fields=["status", "updated_at"])
        return payment.status, payment


class AdminPayrollPeriodActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get_admin_permission(self, request):
        action = self.kwargs.get("action")
        return {"calculate": ("payroll", "create"), "approve": ("payroll", "approve"),
                "approve-item": ("staff_payments", "approve"),
                "process": ("staff_payments", "create")}.get(action, (None, None))

    def post(self, request, pk, action):
        period = AdminPayrollPeriod.objects.select_related("created_by", "approved_by").filter(pk=pk).first()
        if not period:
            raise ValidationError("Payroll period was not found.")
        if action == "calculate":
            reason = str(request.data.get("reason", "")).strip()
            if not reason:
                raise ValidationError("A reason is required to calculate payroll.")
            with transaction.atomic():
                period = AdminPayrollPeriod.objects.select_for_update().get(pk=pk)
                _calculate_period(period, request.user)
                audit(request, "payroll.calculated", "admin_payroll_period", period.pk, reason,
                      {"item_count": period.items.count()})
        elif action == "approve":
            reason = str(request.data.get("reason", "")).strip()
            if not reason:
                raise ValidationError("An approval reason is required.")
            with transaction.atomic():
                period = AdminPayrollPeriod.objects.select_for_update().select_related("created_by").get(pk=pk)
                if period.created_by_id == request.user.pk:
                    raise PermissionDenied("Payroll requires approval by a different administrator.")
                if period.status != AdminPayrollPeriod.Status.PENDING or not period.items.exists():
                    raise ValidationError("Only calculated payroll with staff items can be approved.")
                payable_items = list(period.items.exclude(user_id=request.user.pk))
                if not payable_items:
                    raise PermissionDenied("You cannot approve your own payroll item. Another administrator must review this period.")
                now = timezone.now()
                for item in payable_items:
                    item.approved_by = request.user
                    item.approved_at = now
                    item.approval_reason = reason
                AdminPayrollItem.objects.bulk_update(payable_items, ["approved_by", "approved_at", "approval_reason"])
                period.status = AdminPayrollPeriod.Status.APPROVED
                period.approved_by = request.user
                period.approved_at = now
                period.approval_reason = reason
                period.save(update_fields=["status", "approved_by", "approved_at", "approval_reason", "updated_at"])
                audit(request, "payroll.approved", "admin_payroll_period", period.pk, reason,
                      {"amount_minor": sum(item.gross_amount_minor for item in payable_items),
                       "approved_item_count": len(payable_items),
                       "withheld_own_item_ids": list(period.items.filter(user_id=request.user.pk).values_list("pk", flat=True))})
        elif action == "approve-item":
            reason = str(request.data.get("reason", "")).strip()
            try:
                item_id = int(request.data.get("item_id"))
            except (TypeError, ValueError):
                raise ValidationError("Choose a payroll item to approve.")
            if not reason:
                raise ValidationError("An approval reason is required.")
            with transaction.atomic():
                period = AdminPayrollPeriod.objects.select_for_update().get(pk=pk)
                item = AdminPayrollItem.objects.select_for_update().filter(period=period, pk=item_id).first()
                if not item:
                    raise ValidationError("This staff payment is not part of the selected payroll period.")
                if item.user_id == request.user.pk:
                    raise PermissionDenied("You cannot approve your own staff payment.")
                if period.status not in [AdminPayrollPeriod.Status.APPROVED, AdminPayrollPeriod.Status.PROCESSING,
                                         AdminPayrollPeriod.Status.PARTIAL]:
                    raise ValidationError("Approve the payroll period before reviewing an individual payment.")
                if item.approved_by_id:
                    raise ValidationError("This staff payment already has an independent approval.")
                item.approved_by = request.user
                item.approved_at = timezone.now()
                item.approval_reason = reason
                item.save(update_fields=["approved_by", "approved_at", "approval_reason", "updated_at"])
                audit(request, "payroll.item_approved", "admin_payroll_item", item.pk, reason,
                      {"period_id": period.pk, "staff_id": item.user_id, "gross_amount_minor": item.gross_amount_minor})
        elif action == "process":
            reason = str(request.data.get("reason", "")).strip()
            if not reason:
                raise ValidationError("A payment processing reason is required.")
            if not has_admin_permission(request.user, "staff_payments", "approve"):
                raise PermissionDenied("Your role cannot approve staff disbursements.")
            with transaction.atomic():
                # Lock only the payroll-period row; PostgreSQL cannot apply
                # FOR UPDATE to the nullable approved_by join.
                period = AdminPayrollPeriod.objects.select_for_update().get(pk=pk)
                if period.status not in [AdminPayrollPeriod.Status.APPROVED, AdminPayrollPeriod.Status.PROCESSING,
                                         AdminPayrollPeriod.Status.PARTIAL]:
                    raise ValidationError("Approve the payroll period before initiating payments.")
                item_id = request.data.get("item_id")
                requested_items = list(period.items.select_for_update().filter(pk=item_id) if item_id else
                                       period.items.select_for_update())
                if not requested_items:
                    raise ValidationError("This payroll period contains no payable staff items.")
                items = []
                skipped = []
                for item in requested_items:
                    if not item.approved_by_id:
                        if item_id:
                            raise ValidationError("An independent administrator must approve this payment before it can be initiated.")
                        skipped.append({"item_id": item.pk, "status": "awaiting_independent_approval"})
                    elif item.approved_by_id == request.user.pk:
                        if item_id:
                            raise PermissionDenied("The administrator who approved a staff payment cannot initiate that payment.")
                        skipped.append({"item_id": item.pk, "status": "reviewer_cannot_pay"})
                    elif item.status != AdminPayrollItem.Status.PAID:
                        items.append(item)
                if not items:
                    raise ValidationError("No independently approved staff payments are available for this administrator to initiate.")
                period.status = AdminPayrollPeriod.Status.PROCESSING
                period.save(update_fields=["status", "updated_at"])
            results = []
            for item in items:
                outcome, payment = _start_payroll_payment(item, request.user)
                results.append({"item_id": item.pk, "status": outcome,
                                "provider_status": payment.status if payment else None,
                                "error": payment.last_error if payment else ""})
            results.extend(skipped)
            with transaction.atomic():
                period = AdminPayrollPeriod.objects.select_for_update().get(pk=pk)
                states = list(period.items.values_list("status", flat=True))
                if states and all(value == AdminPayrollItem.Status.PAID for value in states):
                    period.status = AdminPayrollPeriod.Status.PAID
                elif AdminPayrollItem.Status.REVIEW in states:
                    period.status = AdminPayrollPeriod.Status.REVIEW
                elif AdminPayrollItem.Status.PROCESSING in states:
                    period.status = AdminPayrollPeriod.Status.PROCESSING
                else:
                    period.status = AdminPayrollPeriod.Status.PARTIAL
                period.save(update_fields=["status", "updated_at"])
                audit(request, "payroll.payments_initiated", "admin_payroll_period", period.pk,
                      reason, {"items": results})
            return Response({"period": serialize_payroll_period(period), "results": results})
        else:
            raise ValidationError("Choose calculate, approve, approve-item, or process.")
        period.refresh_from_db()
        return Response(serialize_payroll_period(period))


class AdminMyPaymentsView(APIView):
    permission_resource = "my_payments"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        items = list(AdminPayrollItem.objects.filter(user=request.user).select_related("period", "user").prefetch_related("payment_attempts"))
        sessions = list(AdminAttendanceSession.objects.filter(user=request.user).prefetch_related("breaks", "adjustments"))
        unbatched = unbatched_approved_attendance(request.user)
        now = timezone.now()
        total_clocked_seconds = sum(session.payable_seconds(until=now if session.clocked_out_at is None else None) for session in sessions)
        approved_seconds = sum(
            session.payable_seconds() + sum(adjustment.seconds_delta for adjustment in session.adjustments.all()
                                            if adjustment.status == AdminAttendanceAdjustment.Status.APPROVED)
            for session in sessions if session.status == AdminAttendanceSession.Status.APPROVED
        )
        pending_by_currency, paid_by_currency = {}, {}
        history = []
        for item in items:
            target = paid_by_currency if item.status == AdminPayrollItem.Status.PAID else pending_by_currency
            target[item.currency] = target.get(item.currency, 0) + item.gross_amount_minor
            history.append({
                "id": item.pk, "source": "payroll", "period_start": item.period.start_date,
                "period_end": item.period.end_date, "payable_seconds": item.payable_seconds,
                "base_amount_minor": item.base_amount_minor, "bonus_amount_minor": item.bonus_amount_minor,
                "adjustment_amount_minor": item.adjustment_amount_minor, "gross_amount_minor": item.gross_amount_minor,
                "currency": item.currency, "status": item.status,
                "approved_by": item.approved_by_id, "approved_at": item.approved_at,
                "payments": [{"id": payment.pk, "status": payment.status, "payment_reference": payment.payment_reference,
                              "last_error": payment.last_error, "created_at": payment.created_at}
                             for payment in item.payment_attempts.all()],
                "sort_at": timezone.make_aware(datetime.combine(item.period.end_date, time.max)),
            })
        for row in unbatched:
            session, estimate = row["session"], row["estimate"]
            amount = estimate["estimated_pay_minor"]
            pending_by_currency[estimate["currency"]] = pending_by_currency.get(estimate["currency"], 0) + amount
            completed_at = session.clocked_out_at
            completed_date = timezone.localtime(completed_at).date()
            approved_delta = sum(adjustment.seconds_delta for adjustment in session.adjustments.all()
                                 if adjustment.status == AdminAttendanceAdjustment.Status.APPROVED)
            history.append({
                "id": f"attendance-{session.pk}", "source": "approved_attendance",
                "period_start": completed_date, "period_end": completed_date,
                "payable_seconds": max(0, session.payable_seconds() + approved_delta),
                "base_amount_minor": amount, "bonus_amount_minor": 0, "adjustment_amount_minor": 0,
                "gross_amount_minor": amount, "currency": estimate["currency"], "status": "pending",
                "approved_by": session.approved_by_id, "approved_at": session.approved_at, "payments": [],
                "sort_at": completed_at,
            })
        history.sort(key=lambda item: item["sort_at"], reverse=True)
        for item in history:
            item.pop("sort_at", None)
        rate = AdminPayRate.objects.filter(user=request.user, approved_by__isnull=False,
                                           effective_from__lte=timezone.localdate()).order_by("-effective_from", "-pk").first()
        try:
            payment_mode = daraja.payment_mode()
        except daraja.DarajaError:
            payment_mode = "unavailable"
        return Response({"count": len(history), "payment_mode": payment_mode,
                         "summary": {
                             "total_clocked_seconds": total_clocked_seconds,
                             "approved_working_seconds": approved_seconds,
                             "hourly_rate": str(rate.hourly_rate) if rate else None,
                             "hourly_rate_currency": rate.currency if rate else "KES",
                             "pending_earnings_minor": pending_by_currency.get("KES", 0),
                             "paid_earnings_minor": paid_by_currency.get("KES", 0),
                             "pending_earnings_by_currency": pending_by_currency,
                             "paid_earnings_by_currency": paid_by_currency,
                         },
                         "results": history[:200]})


class AdminStaffPaymentsView(APIView):
    permission_resource = "staff_payments"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get(self, request):
        items = AdminPayrollItem.objects.select_related("period", "user").prefetch_related("payment_attempts")
        try:
            payment_mode = daraja.payment_mode()
        except daraja.DarajaError:
            payment_mode = "unavailable"
        results = [{
            "id": item.pk, "user_id": item.user_id, "name": item.user.display_name or item.user.username,
            "username": item.user.username, "role": admin_role_for(item.user) or "unassigned_admin",
            "period_start": item.period.start_date, "period_end": item.period.end_date,
            "payable_seconds": item.payable_seconds, "base_amount_minor": item.base_amount_minor,
            "bonus_amount_minor": item.bonus_amount_minor, "adjustment_amount_minor": item.adjustment_amount_minor,
            "gross_amount_minor": item.gross_amount_minor, "currency": item.currency, "status": item.status,
            "approved_by": item.approved_by_id, "approved_at": item.approved_at,
            "payments": [{"id": payment.pk, "attempt": payment.attempt, "status": payment.status,
                          "payment_reference": payment.payment_reference, "last_error": payment.last_error,
                          "created_at": payment.created_at} for payment in item.payment_attempts.all()],
        } for item in items.order_by("-period__start_date", "user__username")[:500]]
        attendance_rows = unbatched_approved_attendance()
        attendance_by_staff = {}
        for row in attendance_rows:
            session, estimate = row["session"], row["estimate"]
            staff = attendance_by_staff.setdefault(session.user_id, {
                "user_id": session.user_id, "name": session.user.display_name or session.user.username,
                "username": session.user.username, "role": admin_role_for(session.user) or "unassigned_admin",
                "sessions": 0, "payable_seconds": 0, "amounts_by_currency": {},
            })
            approved_delta = sum(adjustment.seconds_delta for adjustment in session.adjustments.all()
                                 if adjustment.status == AdminAttendanceAdjustment.Status.APPROVED)
            staff["sessions"] += 1
            staff["payable_seconds"] += max(0, session.payable_seconds() + approved_delta)
            staff["amounts_by_currency"][estimate["currency"]] = staff["amounts_by_currency"].get(estimate["currency"], 0) + estimate["estimated_pay_minor"]
        return Response({"count": len(results), "payment_mode": payment_mode, "results": results,
                         "unbatched_attendance": list(attendance_by_staff.values()),
                         "unbatched_attendance_by_currency": accrued_attendance_totals(attendance_rows)})


class AdminOperationalExpenseView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def get_admin_permission(self, request):
        return "operational_expenses", "view" if request.method == "GET" else "create"

    def get(self, request):
        expenses = AdminOperationalExpense.objects.select_related("created_by", "approved_by", "ledger_transaction")
        return Response({"count": expenses.count(), "results": [
            {"id": item.pk, "category": item.category, "vendor": item.vendor, "description": item.description,
             "external_reference": item.external_reference, "amount_minor": item.amount_minor, "currency": item.currency,
             "status": item.status, "created_by": item.created_by_id, "created_by_name": item.created_by.display_name or item.created_by.username,
             "approved_by": item.approved_by_id, "created_at": item.created_at, "approved_at": item.approved_at,
             "ledger_reference": item.ledger_transaction.reference if item.ledger_transaction_id else ""}
            for item in expenses[:300]
        ]})

    def post(self, request):
        require_financial_reauthentication(request)
        category = str(request.data.get("category", "")).strip()
        vendor = str(request.data.get("vendor", "")).strip()
        description = str(request.data.get("description", "")).strip()
        external_reference = str(request.data.get("external_reference", "")).strip()
        currency_code = str(request.data.get("currency", "KES")).strip().upper()
        amount = _minor_from_kes(request.data.get("amount"))
        if not category or not description or not external_reference or len(currency_code) != 3:
            raise ValidationError("Category, description, three-letter currency and an external receipt/reference are required.")
        expense = AdminOperationalExpense.objects.create(category=category[:80], vendor=vendor[:160], description=description,
                                                         external_reference=external_reference[:120], amount_minor=amount,
                                                         currency=currency_code, created_by=request.user)
        audit(request, "finance.operational_expense_created", "operational_expense", expense.pk, description,
              {"amount_minor": amount, "currency": currency_code, "external_reference": external_reference})
        return Response({"id": expense.pk, "status": expense.status}, status=status.HTTP_201_CREATED)


class AdminOperationalExpenseDecisionView(APIView):
    permission_resource = "operational_expenses"
    permission_action = "approve"
    permission_classes = [permissions.IsAuthenticated, IsFinanceOrSuperAdmin]

    def post(self, request, pk):
        require_financial_reauthentication(request)
        decision = request.data.get("decision")
        reason = str(request.data.get("reason", "")).strip()
        if decision not in {"approve", "reject"} or not reason:
            raise ValidationError("Choose approve or reject and provide an audit reason.")
        with transaction.atomic():
            expense = AdminOperationalExpense.objects.select_for_update().select_related("created_by").get(pk=pk)
            if expense.created_by_id == request.user.pk:
                raise PermissionDenied("An operational expense must be approved by a different administrator.")
            if expense.status != AdminOperationalExpense.Status.PENDING:
                raise ValidationError("This operational expense has already been decided.")
            expense.status = AdminOperationalExpense.Status.APPROVED if decision == "approve" else AdminOperationalExpense.Status.REJECTED
            expense.approved_by = request.user
            expense.approved_at = timezone.now()
            if decision == "approve":
                expense.ledger_transaction = record_operational_expense(expense)
            expense.save(update_fields=["status", "approved_by", "approved_at", "ledger_transaction"])
            audit(request, f"finance.operational_expense_{decision}d", "operational_expense", expense.pk, reason,
                  {"amount_minor": expense.amount_minor, "currency": expense.currency,
                   "ledger_reference": expense.ledger_transaction.reference if expense.ledger_transaction_id else ""})
        return Response({"id": expense.pk, "status": expense.status,
                         "ledger_reference": expense.ledger_transaction.reference if expense.ledger_transaction_id else ""})
