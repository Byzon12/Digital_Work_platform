from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import override_settings
from urllib.parse import urlsplit
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .authentication import AdminAwareJWTAuthentication
from .models import AdminAccountSecurityState, AdminAuditEvent, AdminRolePermission, verify_admin_audit_chain
from .views import AdminExportView
from .permissions import (
    ADMIN_ACTIONS,
    ADMIN_RESOURCES,
    ALL_ADMIN_ROLES,
    DEFAULT_ROLE_GRANTS,
    ROLE_GROUPS,
    has_admin_permission,
)


class AdminRoleAccessTests(APITestCase):
    """Verify role grants and the corresponding protected Admin Portal APIs."""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admins = {}
        for role in ALL_ADMIN_ROLES:
            user = User.objects.create_user(
                username=f"rbac_{role}",
                email=f"{role}@rbac.test",
                password="Strong-test-password-934!",
                is_staff=True,
                is_superuser=role == "super_admin",
            )
            if role != "super_admin":
                group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
                user.groups.add(group)
                for grant in DEFAULT_ROLE_GRANTS[role]:
                    resource, action = grant.split(".", 1)
                    AdminRolePermission.objects.update_or_create(
                        role=role,
                        resource=resource,
                        action=action,
                        defaults={"granted": True},
                    )
            cls.admins[role] = user

    def client_for(self, role):
        client = APIClient()
        client.force_authenticate(self.admins[role])
        return client

    def test_admin_password_login_does_not_require_an_authenticator_code(self):
        from django.conf import settings
        from apps.administration.urls import AdminTokenView
        from rest_framework.throttling import ScopedRateThrottle

        self.assertEqual(AdminTokenView.throttle_scope, "admin_login")
        expected_throttles = [ScopedRateThrottle] if settings.API_THROTTLING_ENABLED else []
        self.assertEqual(AdminTokenView.throttle_classes, expected_throttles)
        response = APIClient().post(
            "/api/v1/admin/auth/token/",
            {"username": "rbac_support_admin", "password": "Strong-test-password-934!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("access", response.data)

    def test_admin_password_change_does_not_require_an_authenticator_code(self):
        response = self.client_for("support_admin").post(
            "/api/v1/account/password/",
            {
                "current_password": "Strong-test-password-934!",
                "new_password": "New-admin-password-942!",
                "confirm_password": "New-admin-password-942!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Sign in again", response.data["detail"])

    def test_each_role_has_only_its_configured_resource_actions(self):
        for role, user in self.admins.items():
            with self.subTest(role=role):
                for resource in ADMIN_RESOURCES:
                    for action in ADMIN_ACTIONS:
                        expected = role == "super_admin" or f"{resource}.{action}" in DEFAULT_ROLE_GRANTS[role]
                        self.assertEqual(
                            has_admin_permission(user, resource, action), expected,
                            f"Unexpected {action} permission for {role} on {resource}",
                        )

    def test_dashboard_and_module_apis_are_role_gated(self):
        expected = {
            "support_admin": {"overview": 200, "workers": 200, "organizations": 200, "transactions": 403, "health": 403, "audit": 403},
            "finance_admin": {"overview": 200, "workers": 200, "organizations": 403, "transactions": 200, "health": 403, "audit": 403},
            "security_admin": {"overview": 200, "workers": 200, "organizations": 403, "transactions": 403, "health": 200, "audit": 200},
            "system_admin": {"overview": 200, "workers": 403, "organizations": 403, "transactions": 403, "health": 200, "audit": 403},
            "super_admin": {"overview": 200, "workers": 200, "organizations": 200, "transactions": 200, "health": 200, "audit": 200},
        }
        paths = {
            "overview": "/api/v1/admin/overview/",
            "workers": "/api/v1/admin/users/?role=worker",
            "organizations": "/api/v1/admin/organizations/",
            "transactions": "/api/v1/admin/transactions/",
            "health": "/api/v1/admin/system-health/",
            "audit": "/api/v1/admin/audit-logs/",
        }
        for role, role_expectations in expected.items():
            client = self.client_for(role)
            for module, path in paths.items():
                with self.subTest(role=role, module=module):
                    response = client.get(path)
                    self.assertEqual(response.status_code, role_expectations[module])

    def test_exports_require_both_view_and_export_permissions(self):
        expected = {
            "support_admin": {"workers": 403, "transactions": 403, "audit_logs": 403},
            "finance_admin": {"workers": 403, "transactions": 200, "audit_logs": 403},
            "security_admin": {"workers": 403, "transactions": 403, "audit_logs": 200},
            "system_admin": {"workers": 403, "transactions": 403, "audit_logs": 403},
            "super_admin": {"workers": 200, "transactions": 200, "audit_logs": 200},
        }
        for role, role_expectations in expected.items():
            client = self.client_for(role)
            for resource, status_code in role_expectations.items():
                with self.subTest(role=role, resource=resource):
                    response = client.get(f"/api/v1/admin/exports/{resource}/")
                    self.assertEqual(response.status_code, status_code)
                    if status_code == 200:
                        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")

    def test_support_cannot_operate_on_staff_account_even_with_user_update_grant(self):
        target = self.admins["finance_admin"]
        response = self.client_for("support_admin").post(
            f"/api/v1/admin/users/{target.pk}/action/",
            {"action": "suspend", "reason": "Review staff access"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        target.refresh_from_db()
        self.assertTrue(target.is_active)

    def test_super_admin_can_read_but_cannot_change_its_permission_matrix(self):
        client = self.client_for("super_admin")
        response = client.get("/api/v1/admin/iam/permissions/?role=super_admin")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(all(all(row["permissions"].values()) for row in response.data["resources"]))
        response = client.patch(
            "/api/v1/admin/iam/permissions/",
            {"role": "super_admin", "reason": "Should not be configurable", "changes": []},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_dashboard_analytics_health_and_operations_use_the_exact_effective_grant(self):
        support = self.admins["support_admin"]
        AdminRolePermission.objects.filter(role="support_admin", resource="dashboard", action="view").update(granted=False)
        client = self.client_for("support_admin")
        self.assertEqual(client.get("/api/v1/admin/overview/").status_code, 403)
        self.assertEqual(client.get("/api/v1/admin/overview/?mode=analytics").status_code, 200)

        AdminRolePermission.objects.filter(role="security_admin", resource="system_health", action="view").update(granted=False)
        AdminRolePermission.objects.update_or_create(
            role="security_admin", resource="live_monitoring", action="view", defaults={"granted": True}
        )
        security = self.client_for("security_admin")
        self.assertEqual(security.get("/api/v1/admin/system-health/").status_code, 403)
        self.assertEqual(security.get("/api/v1/admin/system-health/?live=1").status_code, 200)

        AdminRolePermission.objects.update_or_create(
            role="support_admin", resource="infrastructure", action="view", defaults={"granted": True}
        )
        operations = client.get("/api/v1/admin/system-operations/")
        self.assertEqual(operations.status_code, 200)
        self.assertIn("runtime", operations.data)
        self.assertNotIn("database", operations.data)
        self.assertNotIn("security", operations.data)
        self.assertNotIn("client_telemetry", operations.data)

    def test_permission_change_takes_effect_and_revokes_target_sessions(self):
        support = self.admins["support_admin"]
        state = AdminAccountSecurityState.objects.create(user=support, session_version=4)
        client = self.client_for("super_admin")
        response = client.patch(
            "/api/v1/admin/iam/permissions/",
            {
                "role": "support_admin",
                "reason": "Remove account security update permission",
                "changes": [{"resource": "account_security", "action": "update", "granted": False}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(has_admin_permission(support, "account_security", "update"))
        state.refresh_from_db()
        self.assertEqual(state.session_version, 5)
        self.assertEqual(self.client_for("support_admin").get("/api/v1/admin/users/?role=worker").status_code, 200)
        action_response = self.client_for("support_admin").post(
            f"/api/v1/admin/users/{get_user_model().objects.create_user(username='ordinary_worker', email='ordinary@rbac.test', password='Strong-test-password-934!').pk}/action/",
            {"action": "suspend", "reason": "No longer authorized"},
            format="json",
        )
        self.assertEqual(action_response.status_code, 403)

    def test_sensitive_role_changes_require_a_second_super_admin_and_revoke_sessions(self):
        User = get_user_model()
        target = User.objects.create_user(
            username="role_change_target", email="role-target@rbac.test", password="Strong-test-password-934!"
        )
        first_admin = self.admins["super_admin"]
        second_admin = User.objects.create_user(
            username="second_super", email="second-super@rbac.test", password="Strong-test-password-934!",
            is_staff=True, is_superuser=True,
        )
        state = AdminAccountSecurityState.objects.create(user=target, session_version=2)
        first_client = APIClient()
        first_client.force_authenticate(first_admin)
        response = first_client.patch(
            f"/api/v1/admin/iam/accounts/{target.pk}/role/",
            {"role": "security_admin", "reason": "Grant incident response duties"},
            format="json",
        )
        self.assertEqual(response.status_code, 202)
        request_id = response.data["request"]["id"]
        self.assertFalse(target.is_staff)

        self_response = first_client.post(
            f"/api/v1/admin/iam/role-changes/{request_id}/decision/",
            {"decision": "approve", "reason": "Requester cannot approve with a peer active"},
            format="json",
        )
        self.assertEqual(self_response.status_code, 403)

        second_client = APIClient()
        second_client.force_authenticate(second_admin)
        response = second_client.post(
            f"/api/v1/admin/iam/role-changes/{request_id}/decision/",
            {"decision": "approve", "reason": "Second administrator approved"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        target.refresh_from_db()
        state.refresh_from_db()
        self.assertTrue(target.is_staff)
        self.assertIn(ROLE_GROUPS["security_admin"], target.groups.values_list("name", flat=True))
        self.assertEqual(state.session_version, 3)

    def test_single_active_super_admin_can_complete_separate_approval_step_without_mfa(self):
        User = get_user_model()
        target = User.objects.create_user(
            username="single_admin_target", email="single-admin-target@rbac.test", password="Strong-test-password-934!"
        )
        client = self.client_for("super_admin")
        response = client.patch(
            f"/api/v1/admin/iam/accounts/{target.pk}/role/",
            {"role": "finance_admin", "reason": "Assign the finance review role"},
            format="json",
        )
        self.assertEqual(response.status_code, 202)
        request_id = response.data["request"]["id"]
        pending = client.get("/api/v1/admin/iam/role-changes/")
        request_data = next(row for row in pending.data["results"] if row["id"] == request_id)
        self.assertTrue(request_data["self_approval_allowed"])
        response = client.post(
            f"/api/v1/admin/iam/role-changes/{request_id}/decision/",
            {"decision": "approve", "reason": "Single-admin review without MFA"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        target.refresh_from_db()
        self.assertTrue(target.is_staff)
        self.assertIn(ROLE_GROUPS["finance_admin"], target.groups.values_list("name", flat=True))

    def test_admin_session_tokens_require_current_version(self):
        user = self.admins["support_admin"]
        state = AdminAccountSecurityState.objects.create(user=user, session_version=3)
        authentication = AdminAwareJWTAuthentication()
        token = AccessToken.for_user(user)
        with self.assertRaises(AuthenticationFailed):
            authentication.get_user(token)
        token["account_session_version"] = user.account_session_version
        token["admin_session_version"] = 2
        with self.assertRaises(AuthenticationFailed):
            authentication.get_user(token)
        token["admin_session_version"] = 3
        self.assertEqual(authentication.get_user(token).pk, user.pk)


class AdminAccountManagementTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admins = {}
        for role in ALL_ADMIN_ROLES:
            admin = User.objects.create_user(
                username=f"account_{role}", email=f"{role}@accounts.test",
                password="Admin-test-password-421!", is_staff=True,
                is_superuser=role == "super_admin",
            )
            if role != "super_admin":
                group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
                admin.groups.add(group)
                for grant in DEFAULT_ROLE_GRANTS[role]:
                    resource, action = grant.split(".", 1)
                    AdminRolePermission.objects.update_or_create(
                        role=role, resource=resource, action=action, defaults={"granted": True}
                    )
            cls.admins[role] = admin

        cls.worker = User.objects.create_user(
            username="managed_worker", email="worker@accounts.test", password="Worker-account-password-421!",
            display_name="Managed Worker", phone_number="+254700111222", account_type="worker",
        )
        cls.employer = User.objects.create_user(
            username="managed_employer", email="employer@accounts.test", password="Employer-account-password-421!",
            display_name="Managed Employer", account_type="employer",
        )

    def client_for(self, role):
        client = APIClient()
        client.force_authenticate(self.admins[role])
        return client

    def test_support_admin_can_manage_profile_verification_status_and_password_recovery(self):
        client = self.client_for("support_admin")
        details = client.get(f"/api/v1/admin/users/{self.worker.pk}/")
        self.assertEqual(details.status_code, 200, details.data)
        self.assertEqual(details.data["account"]["email"], self.worker.email)
        self.assertNotIn("password", details.data["account"])

        response = client.patch(
            f"/api/v1/admin/users/{self.worker.pk}/",
            {"display_name": "Updated Worker", "phone_number": "+254700333444", "reason": "Correct profile details"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.display_name, "Updated Worker")
        self.assertEqual(self.worker.phone_number, "+254700333444")
        self.assertNotIn("password", response.data["account"])

        response = client.post(
            f"/api/v1/admin/users/{self.worker.pk}/action/",
            {"action": "verify", "reason": "Identity reviewed"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.worker.refresh_from_db()
        self.assertTrue(self.worker.is_verified)
        self.assertIsNotNone(self.worker.verified_at)

        response = client.post(
            f"/api/v1/admin/users/{self.worker.pk}/action/",
            {"action": "suspend", "reason": "Security review"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.worker.refresh_from_db()
        self.assertFalse(self.worker.is_active)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_action_sends_a_token_link_without_exposing_credentials(self):
        response = self.client_for("support_admin").post(
            f"/api/v1/admin/users/{self.worker.pk}/security/",
            {"action": "send_password_reset", "reason": "Worker requested recovery"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn("password-reset/", message.body)
        self.assertNotIn(self.worker.password, message.body)
        self.assertNotIn("password", response.data)
        self.assertTrue(AdminAuditEvent.objects.filter(action="user.password_reset_requested", target_id=str(self.worker.pk)).exists())
        reset_url = next(line.strip() for line in message.body.splitlines() if "password-reset/" in line)
        reset_path = urlsplit(reset_url).path
        browser = APIClient()
        reset_form = browser.get(reset_path, follow=True)
        self.assertEqual(reset_form.status_code, 200)
        self.assertTrue(reset_form.redirect_chain)
        confirmed_reset_path = urlsplit(reset_form.redirect_chain[-1][0]).path
        changed = browser.post(confirmed_reset_path, {
            "new_password1": "Reset-Only-Pass-953!Z",
            "new_password2": "Reset-Only-Pass-953!Z",
        })
        self.assertEqual(changed.status_code, 302)
        self.worker.refresh_from_db()
        self.assertTrue(self.worker.check_password("Reset-Only-Pass-953!Z"))
        self.assertEqual(self.worker.account_session_version, 2)

    def test_finance_admin_gets_masked_account_details_and_financial_records_only(self):
        from apps.finance.models import LedgerAccount, LedgerEntry, LedgerTransaction

        account = LedgerAccount.objects.create(user=self.worker, currency="KES")
        transaction = LedgerTransaction.objects.create(reference="account-management-ledger-1", kind="deposit", currency="KES")
        LedgerEntry.objects.create(transaction=transaction, account=account, credit_minor=5000)
        client = self.client_for("finance_admin")
        rows = client.get("/api/v1/admin/users/?role=worker")
        self.assertEqual(rows.status_code, 200, rows.data)
        user_row = next(row for row in rows.data["results"] if row["id"] == self.worker.pk)
        self.assertNotIn("username", user_row)
        self.assertNotEqual(user_row["email"], self.worker.email)

        detail = client.get(f"/api/v1/admin/users/{self.worker.pk}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertIn("financial_activity", detail.data)
        self.assertNotIn("phone_number", detail.data["account"])
        self.assertNotIn("audit_history", detail.data)
        self.assertEqual(client.patch(
            f"/api/v1/admin/users/{self.worker.pk}/",
            {"display_name": "Not allowed", "reason": "Attempted edit"}, format="json",
        ).status_code, 403)
        self.assertEqual(client.get(f"/api/v1/admin/users/{self.worker.pk}/security/").status_code, 403)

    def test_security_admin_can_view_login_history_and_revoke_access_but_cannot_edit_or_verify(self):
        failed_token_response = APIClient().post(
            "/api/v1/auth/worker/token/",
            {"username": self.worker.username, "password": "incorrect-worker-password"}, format="json",
        )
        self.assertEqual(failed_token_response.status_code, 401)
        token_response = APIClient().post(
            "/api/v1/auth/worker/token/",
            {"username": self.worker.username, "password": "Worker-account-password-421!"}, format="json",
        )
        self.assertEqual(token_response.status_code, 200, token_response.data)
        worker_client = APIClient()
        worker_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}")
        self.assertEqual(worker_client.get("/api/v1/me/").status_code, 200)

        client = self.client_for("security_admin")
        security = client.get(f"/api/v1/admin/users/{self.worker.pk}/security/")
        self.assertEqual(security.status_code, 200, security.data)
        self.assertTrue(security.data["login_history"])
        self.assertEqual({event["outcome"] for event in security.data["login_history"]}, {"failed", "success"})
        self.assertEqual(client.patch(
            f"/api/v1/admin/users/{self.worker.pk}/",
            {"display_name": "Not allowed", "reason": "Attempted edit"}, format="json",
        ).status_code, 403)
        self.assertEqual(client.post(
            f"/api/v1/admin/users/{self.worker.pk}/action/",
            {"action": "verify", "reason": "Unauthorized verification"}, format="json",
        ).status_code, 403)

        response = client.post(
            f"/api/v1/admin/users/{self.worker.pk}/security/",
            {"action": "revoke_sessions", "reason": "Compromised device"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(worker_client.get("/api/v1/me/").status_code, 401)
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.account_session_version, 2)

    def test_system_admin_cannot_view_worker_or_employer_accounts(self):
        client = self.client_for("system_admin")
        self.assertEqual(client.get("/api/v1/admin/users/?role=worker").status_code, 403)
        self.assertEqual(client.get("/api/v1/admin/users/?role=employer").status_code, 403)
        self.assertEqual(client.get(f"/api/v1/admin/users/{self.worker.pk}/").status_code, 403)

    def test_super_admin_deletion_preserves_ledger_work_history_login_and_audit_records(self):
        from apps.finance.models import LedgerAccount, LedgerEntry, LedgerTransaction
        from apps.marketplace.models import Category, WorkListing
        from apps.organizations.models import Organization
        from apps.work.models import Application

        organization = Organization.objects.create(name="Retention Org", slug="retention-org", created_by=self.employer)
        category = Category.objects.create(name="Account Test Work", slug="account-test-work")
        listing = WorkListing.objects.create(
            organization=organization, created_by=self.employer, category=category,
            title="Closed test work", description="Completed", compensation_minor=5000, status="closed",
        )
        application = Application.objects.create(listing=listing, worker=self.worker, status="declined")
        ledger_account = LedgerAccount.objects.create(user=self.worker, currency="KES")
        ledger_transaction = LedgerTransaction.objects.create(
            reference="account-management-preserve-1", kind="work_payment", currency="KES",
        )
        ledger_entry = LedgerEntry.objects.create(transaction=ledger_transaction, account=ledger_account, credit_minor=4000)
        from apps.accounts.models import AccountLoginEvent
        AccountLoginEvent.objects.create(user=self.worker, account_id=self.worker.pk, account_type="worker")

        response = self.client_for("super_admin").post(
            f"/api/v1/admin/users/{self.worker.pk}/action/",
            {"action": "delete", "current_password": "Admin-test-password-421!",
             "confirmation": f"DELETE {self.worker.email}", "reason": "Verified user deletion request"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(get_user_model().objects.filter(pk=self.worker.pk).exists())
        ledger_account.refresh_from_db()
        self.assertIsNone(ledger_account.user_id)
        self.assertEqual(ledger_account.retained_owner_reference, f"deleted-user:{self.worker.pk}")
        self.assertTrue(LedgerEntry.objects.filter(pk=ledger_entry.pk).exists())
        application.refresh_from_db()
        self.assertIsNone(application.worker_id)
        self.assertTrue(AccountLoginEvent.objects.filter(account_id=self.worker.pk, user__isnull=True).exists())
        self.assertTrue(AdminAuditEvent.objects.filter(action="user.permanently_deleted", target_id=str(self.worker.pk)).exists())

    def test_deletion_requires_super_admin_reauthentication_and_blocks_unresolved_work(self):
        from apps.marketplace.models import Category, WorkListing
        from apps.organizations.models import Organization
        from apps.work.models import Application

        unauthorized = self.client_for("security_admin").post(
            f"/api/v1/admin/users/{self.worker.pk}/action/",
            {"action": "delete", "current_password": "Admin-test-password-421!",
             "confirmation": f"DELETE {self.worker.email}", "reason": "Not allowed"}, format="json",
        )
        self.assertEqual(unauthorized.status_code, 403)

        client = self.client_for("super_admin")
        bad_password = client.post(
            f"/api/v1/admin/users/{self.worker.pk}/action/",
            {"action": "delete", "current_password": "incorrect", "confirmation": f"DELETE {self.worker.email}",
             "reason": "Check reauthentication"}, format="json",
        )
        self.assertEqual(bad_password.status_code, 403)
        self.assertTrue(get_user_model().objects.filter(pk=self.worker.pk).exists())

        organization = Organization.objects.create(name="Open Org", slug="open-org", created_by=self.employer)
        category = Category.objects.create(name="Open Work Test", slug="open-work-test")
        listing = WorkListing.objects.create(
            organization=organization, created_by=self.employer, category=category,
            title="Open work", description="Pending worker", compensation_minor=1000, status="open",
        )
        Application.objects.create(listing=listing, worker=self.worker, status="pending")
        blocked = client.post(
            f"/api/v1/admin/users/{self.worker.pk}/action/",
            {"action": "delete", "current_password": "Admin-test-password-421!",
             "confirmation": f"DELETE {self.worker.email}", "reason": "Pending obligations checked"}, format="json",
        )
        self.assertEqual(blocked.status_code, 409, blocked.data)
        self.assertTrue(blocked.data["blockers"])
        self.assertTrue(get_user_model().objects.filter(pk=self.worker.pk).exists())


class AdminAuditIntegrityTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="audit_admin", email="audit-admin@rbac.test", password="Strong-test-password-934!"
        )

    def test_audit_events_are_immutable_and_hash_chain_detects_database_tampering(self):
        event = AdminAuditEvent.objects.create(actor=self.admin, action="test.created", target_type="test")
        self.assertTrue(verify_admin_audit_chain()["valid"])
        event.reason = "changed"
        with self.assertRaises(ValidationError):
            event.save()
        AdminAuditEvent.objects.filter(pk=event.pk).update(reason="tampered at database level")
        result = verify_admin_audit_chain()
        self.assertFalse(result["valid"])
        self.assertEqual(result["invalid_event_id"], event.pk)

    def test_csv_export_cells_cannot_execute_spreadsheet_formulas(self):
        for value in ("=1+1", " +SUM(A1:A3)", "\t@import(1)", "-2+3"):
            with self.subTest(value=value):
                self.assertTrue(AdminExportView.safe_csv_value(value).startswith("'"))
        self.assertEqual(AdminExportView.safe_csv_value("normal text"), "normal text")

