from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.finance.models import LedgerEntry, LedgerTransaction
from apps.finance.services import process_b2c_result
from apps.accounts.models import InAppNotification
from .hr_views import _start_payroll_payment
from .models import (
    AdminAttendanceAdjustment, AdminAttendanceSession, AdminAuditEvent, AdminPayRate, AdminPayrollBonus, AdminPayrollItem, AdminPayrollPayment, AdminPayrollPeriod,
    AdminRolePermission,
)
from .permissions import DEFAULT_ROLE_GRANTS, ROLE_GROUPS
from .totp import code_for, secret_for


@override_settings(ADMIN_MFA_MASTER_KEY="hr-payroll-test-master")
class AdminHRPortalTests(APITestCase):
    password = "Strong-hr-test-password-532!"

    def make_admin(self, role, name=None):
        User = get_user_model()
        user = User.objects.create_user(
            username=name or f"hr_{role}", email=f"{name or role}@hr.test", password=self.password,
            is_staff=True, is_superuser=role == "super_admin",
        )
        if role != "super_admin":
            group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
            user.groups.add(group)
        return user

    def api_client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    @staticmethod
    def mfa(user, reason="Test financial action"):
        return {"password": AdminHRPortalTests.password, "mfa_code": code_for(secret_for(user.username)), "reason": reason}

    def setUp(self):
        self.super_admin = self.make_admin("super_admin")
        self.finance = self.make_admin("finance_admin")
        self.finance_two = self.make_admin("finance_admin", "hr_finance_two")
        self.support = self.make_admin("support_admin")
        self.security = self.make_admin("security_admin")
        self.system = self.make_admin("system_admin")
        grants = [
            AdminRolePermission(role=role, resource=resource, action=action, granted=True)
            for role, permissions in DEFAULT_ROLE_GRANTS.items()
            for permission in permissions
            for resource, action in [permission.split(".", 1)]
        ]
        AdminRolePermission.objects.bulk_create(grants, ignore_conflicts=True)

    def test_hr_management_is_only_available_to_finance_and_super_admin(self):
        self.assertEqual(self.api_client_for(self.finance).get("/api/v1/admin/hr/staff/").status_code, 200)
        self.assertEqual(self.api_client_for(self.super_admin).get("/api/v1/admin/hr/staff/").status_code, 200)
        self.assertEqual(self.api_client_for(self.finance).get("/api/v1/admin/hr/staff-payments/").status_code, 200)
        self.assertEqual(self.api_client_for(self.super_admin).get("/api/v1/admin/hr/staff-payments/").status_code, 200)
        self.assertEqual(self.api_client_for(self.finance).get("/api/v1/admin/hr/financial-reports/").status_code, 200)
        for user in [self.support, self.security, self.system]:
            with self.subTest(role=user.username):
                self.assertEqual(self.api_client_for(user).get("/api/v1/admin/hr/staff/").status_code, 403)
                self.assertEqual(self.api_client_for(user).get("/api/v1/admin/hr/attendance/").status_code, 403)
                self.assertEqual(self.api_client_for(user).get("/api/v1/admin/hr/staff-payments/").status_code, 403)
                self.assertEqual(self.api_client_for(user).get("/api/v1/admin/hr/financial-reports/").status_code, 403)

    def test_every_administrator_can_only_view_own_attendance_and_payments(self):
        session = AdminAttendanceSession.objects.create(
            user=self.support, clocked_in_at=timezone.now() - timedelta(hours=1),
            clocked_out_at=timezone.now(), status=AdminAttendanceSession.Status.APPROVED,
        )
        period = AdminPayrollPeriod.objects.create(
            start_date=timezone.localdate(), end_date=timezone.localdate(), created_by=self.finance,
        )
        item = AdminPayrollItem.objects.create(
            period=period, user=self.support, hourly_rate_snapshot=Decimal("500.00"),
            base_amount_minor=50_000, gross_amount_minor=50_000,
        )
        for user in [self.super_admin, self.finance, self.support, self.security, self.system]:
            with self.subTest(role=user.username):
                client = self.api_client_for(user)
                self.assertEqual(client.get("/api/v1/admin/hr/my-attendance/").status_code, 200)
                self.assertEqual(client.get("/api/v1/admin/hr/my-payments/").status_code, 200)
                own_attendance = client.get("/api/v1/admin/hr/my-attendance/").data["results"]
                self.assertEqual(
                    client.get("/api/v1/admin/hr/my-attendance/?user=999999").data["results"],
                    own_attendance,
                )
                self.assertTrue(all(row["user"] == user.pk for row in own_attendance))
                own_payments = client.get("/api/v1/admin/hr/my-payments/").data["results"]
                self.assertEqual(
                    client.get("/api/v1/admin/hr/my-payments/?user=999999").data["results"],
                    own_payments,
                )
        self.assertEqual(self.api_client_for(self.finance).get("/api/v1/admin/hr/my-attendance/").data["results"], [])
        self.assertEqual(self.api_client_for(self.finance).get("/api/v1/admin/hr/my-payments/").data["results"], [])
        self.assertEqual(self.api_client_for(self.support).get("/api/v1/admin/hr/my-attendance/").data["results"][0]["id"], session.pk)
        self.assertEqual(self.api_client_for(self.support).get("/api/v1/admin/hr/my-payments/").data["results"][0]["id"], item.pk)

    def test_clock_in_break_and_clock_out_exclude_break_duration(self):
        client = self.api_client_for(self.support)
        start = datetime(2026, 12, 28, 8, tzinfo=dt_timezone.utc)
        times = [start, start + timedelta(minutes=10), start + timedelta(minutes=20), start + timedelta(minutes=60)]
        with patch("apps.administration.hr_views.timezone.now", return_value=times[0]):
            self.assertEqual(client.post("/api/v1/admin/hr/my-attendance/action/", {"action": "clock_in"}, format="json").status_code, 200)
        with patch("apps.administration.hr_views.timezone.now", return_value=times[1]):
            self.assertEqual(client.post("/api/v1/admin/hr/my-attendance/action/", {"action": "break_start"}, format="json").status_code, 200)
        with patch("apps.administration.hr_views.timezone.now", return_value=times[2]):
            self.assertEqual(client.post("/api/v1/admin/hr/my-attendance/action/", {"action": "break_end"}, format="json").status_code, 200)
        with patch("apps.administration.hr_views.timezone.now", return_value=times[3]):
            response = client.post("/api/v1/admin/hr/my-attendance/action/", {"action": "clock_out"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(response.data["payable_seconds"], 50 * 60)
        self.assertEqual(len(response.data["breaks"]), 1)

    def test_clock_out_returns_pay_estimate_from_recorded_time_and_rate(self):
        start = datetime(2026, 12, 28, 8, tzinfo=dt_timezone.utc)
        AdminPayRate.objects.create(
            user=self.support, hourly_rate=Decimal("500.00"),
            effective_from=timezone.localtime(start).date(), reason="Set support hourly rate",
            created_by=self.finance, approved_by=self.finance, approved_at=timezone.now(),
        )
        client = self.api_client_for(self.support)
        with patch("apps.administration.hr_views.timezone.now", return_value=start):
            started = client.post("/api/v1/admin/hr/my-attendance/action/", {"action": "clock_in"}, format="json")
        self.assertEqual(started.status_code, 200, started.data)
        with patch("apps.administration.hr_views.timezone.now", return_value=start + timedelta(hours=2)):
            ended = client.post("/api/v1/admin/hr/my-attendance/action/", {"action": "clock_out"}, format="json")
        self.assertEqual(ended.status_code, 200, ended.data)
        self.assertEqual(ended.data["payable_seconds"], 2 * 3600)
        self.assertEqual(ended.data["hourly_rate"], "500.00")
        self.assertEqual(ended.data["estimated_pay_minor"], 100_000)
        self.assertEqual(ended.data["earnings_status"], "pending_attendance")

    def test_attendance_requires_independent_reason_only_approval(self):
        session = AdminAttendanceSession.objects.create(
            user=self.support, clocked_in_at=timezone.now() - timedelta(hours=2), clocked_out_at=timezone.now() - timedelta(hours=1),
            status=AdminAttendanceSession.Status.PENDING,
        )
        own = self.api_client_for(self.support).post(
            f"/api/v1/admin/hr/attendance/{session.pk}/decision/",
            {"decision": "approve", "reason": "self approval"}, format="json",
        )
        self.assertEqual(own.status_code, 403)
        missing_reason = self.api_client_for(self.finance).post(
            f"/api/v1/admin/hr/attendance/{session.pk}/decision/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(missing_reason.status_code, 400)
        approved = self.api_client_for(self.finance).post(
            f"/api/v1/admin/hr/attendance/{session.pk}/decision/",
            {"decision": "approve", "reason": "Approve reviewed clock-out"}, format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        session.refresh_from_db()
        self.assertEqual(session.status, AdminAttendanceSession.Status.APPROVED)
        adjustment = AdminAttendanceAdjustment.objects.create(
            session=session, requested_by=self.support, seconds_delta=60, reason="One-minute correction",
        )
        approved_adjustment = self.api_client_for(self.finance).post(
            f"/api/v1/admin/hr/attendance/adjustments/{adjustment.pk}/decision/",
            {"decision": "approve", "reason": "Approve the documented correction"}, format="json")
        self.assertEqual(approved_adjustment.status_code, 200, approved_adjustment.data)
        adjustment.refresh_from_db()
        self.assertEqual(adjustment.status, AdminAttendanceAdjustment.Status.APPROVED)

    def test_finance_and_super_admins_can_save_pay_rates_without_mfa_and_history_is_immutable(self):
        body = {"user_id": self.support.pk, "hourly_rate": "450.75", "effective_from": timezone.localdate().isoformat(),
                "reason": "Set initial support pay rate"}
        created = self.api_client_for(self.finance).post("/api/v1/admin/hr/pay-rates/", body, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        rate = AdminPayRate.objects.get(pk=created.data["id"])
        self.assertEqual(rate.approved_by_id, self.finance.pk)
        self.assertEqual(created.data["status"], "approved")
        self.assertEqual(rate.hourly_rate, Decimal("450.75"))

        User = get_user_model()
        group_super = User.objects.create_user(username="hr_group_super", password=self.password, is_staff=True)
        super_group, _ = Group.objects.get_or_create(name=ROLE_GROUPS["super_admin"])
        group_super.groups.add(super_group)
        super_body = {"user_id": self.support.pk, "hourly_rate": "475.00",
                      "effective_from": timezone.localdate().isoformat(), "reason": "Adjust support rate"}
        super_created = self.api_client_for(group_super).post(
            "/api/v1/admin/hr/pay-rates/", super_body, format="json")
        self.assertEqual(super_created.status_code, 201, super_created.data)
        self.assertEqual(super_created.data["status"], "approved")
        self.assertEqual(AdminPayRate.objects.filter(user=self.support).count(), 2)
        with self.assertRaises(Exception):
            rate.hourly_rate = Decimal("1.00")
            rate.save()

    def prepare_payroll(self):
        rate = AdminPayRate.objects.create(user=self.support, hourly_rate=Decimal("500.00"), currency="KES",
                                           effective_from=timezone.localdate() - timedelta(days=10), reason="Approved base rate",
                                           created_by=self.finance, approved_by=self.finance_two, approved_at=timezone.now())
        start = timezone.now() - timedelta(hours=3)
        session = AdminAttendanceSession.objects.create(
            user=self.support, clocked_in_at=start, clocked_out_at=start + timedelta(hours=2),
            status=AdminAttendanceSession.Status.APPROVED, approved_by=self.finance_two, approved_at=timezone.now(),
        )
        period_date = timezone.localdate()
        return rate, session, period_date

    def test_payroll_calculation_approval_and_mock_settlement_are_idempotent(self):
        self.prepare_payroll()
        my_payments = self.api_client_for(self.support).get("/api/v1/admin/hr/my-payments/")
        self.assertEqual(my_payments.status_code, 200, my_payments.data)
        self.assertEqual(my_payments.data["summary"]["total_clocked_seconds"], 2 * 3600)
        self.assertEqual(my_payments.data["summary"]["hourly_rate"], "500.00")
        self.assertEqual(my_payments.data["summary"]["pending_earnings_minor"], 100_000)
        self.assertEqual(my_payments.data["results"][0]["source"], "approved_attendance")
        finance = self.api_client_for(self.finance)
        period_response = finance.post("/api/v1/admin/hr/payroll/periods/", {
            "start_date": timezone.localdate().isoformat(), "end_date": timezone.localdate().isoformat(),
            "reason": "Run December staff payroll",
        }, format="json")
        self.assertEqual(period_response.status_code, 201, period_response.data)
        period_id = period_response.data["id"]
        calculated = finance.post(f"/api/v1/admin/hr/payroll/periods/{period_id}/calculate/",
                                  {"reason": "Calculate approved staff time"}, format="json")
        self.assertEqual(calculated.status_code, 200, calculated.data)
        item = AdminPayrollItem.objects.get(period_id=period_id, user=self.support)
        self.assertEqual(calculated.data["items"][0]["id"], item.pk)
        self.assertEqual(calculated.data["items"][0]["user_id"], self.support.pk)
        self.assertEqual(item.payable_seconds, 2 * 3600)
        self.assertEqual(item.base_amount_minor, 100_000)
        self.assertIsNone(item.approved_by_id)
        batched_payments = self.api_client_for(self.support).get("/api/v1/admin/hr/my-payments/")
        self.assertEqual(batched_payments.data["summary"]["pending_earnings_minor"], 100_000)
        self.assertEqual(batched_payments.data["results"][0]["source"], "payroll")
        approved = self.api_client_for(self.super_admin).post(
            f"/api/v1/admin/hr/payroll/periods/{period_id}/approve/",
            {"reason": "Independent payroll review"}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        item.refresh_from_db()
        self.assertEqual(item.approved_by_id, self.super_admin.pk)
        self_approval = self.api_client_for(self.super_admin).post(
            f"/api/v1/admin/hr/payroll/periods/{period_id}/process/",
            {"item_id": item.pk, "reason": "Try to pay the reviewed item"}, format="json")
        self.assertEqual(self_approval.status_code, 403)
        with patch("apps.administration.hr_views.daraja.payment_mode", return_value="mock"):
            payout = self.api_client_for(self.finance_two).post(
                f"/api/v1/admin/hr/payroll/periods/{period_id}/process/",
                {"reason": "Initiate independently approved staff payment"}, format="json")
        self.assertEqual(payout.status_code, 200, payout.data)
        item.refresh_from_db()
        self.assertEqual(item.status, AdminPayrollItem.Status.PAID)
        self.assertEqual(item.payment_attempts.count(), 1)
        transaction_row = LedgerTransaction.objects.get(reference=f"DWP-ADMIN-PAY-{item.payment_attempts.first().pk}")
        self.assertTrue(transaction_row.is_mock)
        self.assertEqual(transaction_row.entries.count(), 2)
        with patch("apps.administration.hr_views.daraja.payment_mode", return_value="mock"):
            outcome, _ = _start_payroll_payment(item, self.super_admin)
        self.assertEqual(outcome, "already_paid")
        self.assertEqual(item.payment_attempts.count(), 1)
        own_payments = self.api_client_for(self.support).get("/api/v1/admin/hr/my-payments/")
        self.assertEqual(own_payments.data["results"][0]["gross_amount_minor"], 100_000)
        self.assertEqual(own_payments.data["summary"]["pending_earnings_minor"], 0)
        self.assertEqual(own_payments.data["summary"]["paid_earnings_minor"], 100_000)
        self.assertEqual(InAppNotification.objects.filter(recipient=self.support, category=InAppNotification.Category.PAYMENTS).count(), 1)

    def test_finance_and_super_admin_can_process_independently_approved_payments(self):
        for index, processor in enumerate([self.finance, self.super_admin], start=1):
            period_date = timezone.localdate() - timedelta(days=index)
            period = AdminPayrollPeriod.objects.create(
                start_date=period_date, end_date=period_date, status=AdminPayrollPeriod.Status.APPROVED,
                created_by=self.finance, approved_by=self.finance_two, approved_at=timezone.now(),
            )
            item = AdminPayrollItem.objects.create(
                period=period, user=self.support, hourly_rate_snapshot=Decimal("500.00"),
                base_amount_minor=12_500, gross_amount_minor=12_500,
                approved_by=self.finance_two, approved_at=timezone.now(), approval_reason="Independent item review",
            )
            with patch("apps.administration.hr_views.daraja.payment_mode", return_value="mock"):
                response = self.api_client_for(processor).post(
                    f"/api/v1/admin/hr/payroll/periods/{period.pk}/process/",
                    {"reason": "Process approved staff payment"}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            item.refresh_from_db()
            self.assertEqual(item.status, AdminPayrollItem.Status.PAID)

    def test_administrator_cannot_approve_own_payroll_item_but_can_receive_independently_approved_pay(self):
        period = AdminPayrollPeriod.objects.create(
            start_date=timezone.localdate(), end_date=timezone.localdate(),
            status=AdminPayrollPeriod.Status.PENDING, created_by=self.finance_two,
        )
        item = AdminPayrollItem.objects.create(
            period=period, user=self.super_admin, hourly_rate_snapshot=Decimal("600.00"),
            base_amount_minor=60_000, gross_amount_minor=60_000,
        )
        period.status = AdminPayrollPeriod.Status.APPROVED
        period.approved_by = self.finance
        period.save(update_fields=["status", "approved_by", "updated_at"])
        approve_self = self.api_client_for(self.super_admin).post(
            f"/api/v1/admin/hr/payroll/periods/{period.pk}/approve-item/",
            {"item_id": item.pk, "reason": "Try to approve my own payroll"}, format="json")
        self.assertEqual(approve_self.status_code, 403)
        missing_reason = self.api_client_for(self.finance).post(
            f"/api/v1/admin/hr/payroll/periods/{period.pk}/approve-item/",
            {"item_id": item.pk}, format="json")
        self.assertEqual(missing_reason.status_code, 400)
        approved_by_other = self.api_client_for(self.finance).post(
            f"/api/v1/admin/hr/payroll/periods/{period.pk}/approve-item/",
            {"item_id": item.pk, "reason": "Independent approval without an MFA prompt"}, format="json")
        self.assertEqual(approved_by_other.status_code, 200, approved_by_other.data)
        missing_payment_reason = self.api_client_for(self.super_admin).post(
            f"/api/v1/admin/hr/payroll/periods/{period.pk}/process/",
            {"item_id": item.pk}, format="json")
        self.assertEqual(missing_payment_reason.status_code, 400)
        with patch("apps.administration.hr_views.daraja.payment_mode", return_value="mock"):
            initiate_self = self.api_client_for(self.super_admin).post(
                f"/api/v1/admin/hr/payroll/periods/{period.pk}/process/",
                {"item_id": item.pk, "reason": "Approved by another administrator"}, format="json")
        self.assertEqual(initiate_self.status_code, 200, initiate_self.data)
        item.refresh_from_db()
        self.assertEqual(item.status, AdminPayrollItem.Status.PAID)

    def test_bonus_decision_requires_reason_but_not_password_or_mfa(self):
        period = AdminPayrollPeriod.objects.create(
            start_date=timezone.localdate(), end_date=timezone.localdate(), created_by=self.finance,
        )
        created = self.api_client_for(self.finance).post(
            "/api/v1/admin/hr/payroll/bonuses/",
            {"period_id": period.pk, "user_id": self.support.pk, "amount_kes": "100", "reason": "Quality bonus"},
            format="json")
        self.assertEqual(created.status_code, 201, created.data)
        bonus = AdminPayrollBonus.objects.get(pk=created.data["id"])
        missing_reason = self.api_client_for(self.super_admin).post(
            f"/api/v1/admin/hr/payroll/bonuses/{bonus.pk}/decision/",
            {"decision": "approve"}, format="json")
        self.assertEqual(missing_reason.status_code, 400)
        approved = self.api_client_for(self.super_admin).post(
            f"/api/v1/admin/hr/payroll/bonuses/{bonus.pk}/decision/",
            {"decision": "approve", "reason": "Approve funded staff bonus"}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        bonus.refresh_from_db()
        self.assertEqual(bonus.approved_by_id, self.super_admin.pk)

    def test_operational_expense_requires_second_approver_and_posts_balanced_ledger(self):
        body = {"category": "Cloud hosting", "vendor": "DWP Cloud", "description": "December production hosting",
                "external_reference": "INV-1024", "amount": "1250.00", "currency": "KES",
                **self.mfa(self.finance)}
        created = self.api_client_for(self.finance).post("/api/v1/admin/hr/operational-expenses/", body, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        own = self.api_client_for(self.finance).post(
            f"/api/v1/admin/hr/operational-expenses/{created.data['id']}/decision/",
            {"decision": "approve", **self.mfa(self.finance)}, format="json")
        self.assertEqual(own.status_code, 403)
        approved = self.api_client_for(self.super_admin).post(
            f"/api/v1/admin/hr/operational-expenses/{created.data['id']}/decision/",
            {"decision": "approve", **self.mfa(self.super_admin)}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        ledger = LedgerTransaction.objects.get(reference=approved.data["ledger_reference"])
        self.assertEqual(ledger.kind, LedgerTransaction.Kind.OPERATIONAL_EXPENSE)
        self.assertEqual(ledger.entries.count(), 2)

    def test_daraja_payroll_callback_is_idempotent_and_audited(self):
        period = AdminPayrollPeriod.objects.create(
            start_date=timezone.localdate(), end_date=timezone.localdate(),
            status=AdminPayrollPeriod.Status.PROCESSING, created_by=self.finance,
        )
        item = AdminPayrollItem.objects.create(
            period=period, user=self.support, hourly_rate_snapshot=Decimal("500.00"),
            payable_seconds=3600, base_amount_minor=50_000, gross_amount_minor=50_000,
            status=AdminPayrollItem.Status.PROCESSING,
        )
        payment = AdminPayrollPayment.objects.create(
            item=item, attempt=1, request_reference="DWP-HR-CALLBACK-1", conversation_id="AG_123456",
            status=AdminPayrollPayment.Status.PENDING, initiated_by=self.finance_two,
        )
        payload = {"Result": {"ConversationID": "AG_123456", "OriginatorConversationID": payment.request_reference,
                              "ResultCode": 0, "ResultDesc": "Completed",
                              "ResultParameters": {"ResultParameter": [{"Key": "TransactionReceipt", "Value": "QB12345"}]}}}
        process_b2c_result(payload)
        process_b2c_result(payload)
        payment.refresh_from_db()
        item.refresh_from_db()
        period.refresh_from_db()
        self.assertEqual(payment.status, AdminPayrollPayment.Status.PAID)
        self.assertEqual(item.status, AdminPayrollItem.Status.PAID)
        self.assertEqual(period.status, AdminPayrollPeriod.Status.PAID)
        self.assertEqual(LedgerTransaction.objects.filter(reference=f"DWP-ADMIN-PAY-{payment.pk}").count(), 1)
        self.assertEqual(AdminAuditEvent.objects.filter(action="payroll.provider_confirmed", target_id=str(payment.pk)).count(), 1)
        self.assertEqual(InAppNotification.objects.filter(recipient=self.support, source_key=f"admin-payroll-payment:{payment.pk}:paid").count(), 1)

