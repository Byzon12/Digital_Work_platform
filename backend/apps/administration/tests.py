from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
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
            "finance_admin": {"overview": 200, "workers": 403, "organizations": 403, "transactions": 200, "health": 403, "audit": 403},
            "security_admin": {"overview": 200, "workers": 403, "organizations": 403, "transactions": 403, "health": 200, "audit": 200},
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
            {"role": "super_admin", "reason": "Should not be configurable", "otp": "123456", "changes": []},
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
        from unittest.mock import patch
        with patch("apps.administration.views.verify_code", return_value=True):
            response = client.patch(
                "/api/v1/admin/iam/permissions/",
                {
                    "role": "support_admin",
                    "reason": "Remove worker directory update permission",
                    "otp": "123456",
                    "changes": [{"resource": "workers", "action": "update", "granted": False}],
                },
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(has_admin_permission(support, "workers", "update"))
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
        from unittest.mock import patch
        with patch("apps.administration.views.verify_code", return_value=True):
            response = first_client.patch(
                f"/api/v1/admin/iam/accounts/{target.pk}/role/",
                {"role": "security_admin", "reason": "Grant incident response duties", "otp": "123456"},
                format="json",
            )
        self.assertEqual(response.status_code, 202)
        request_id = response.data["request"]["id"]
        self.assertFalse(target.is_staff)

        second_client = APIClient()
        second_client.force_authenticate(second_admin)
        with patch("apps.administration.views.verify_code", return_value=True):
            response = second_client.post(
                f"/api/v1/admin/iam/role-changes/{request_id}/decision/",
                {"decision": "approve", "reason": "Second administrator approved", "otp": "123456"},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        target.refresh_from_db()
        state.refresh_from_db()
        self.assertTrue(target.is_staff)
        self.assertIn(ROLE_GROUPS["security_admin"], target.groups.values_list("name", flat=True))
        self.assertEqual(state.session_version, 3)

    def test_admin_session_tokens_require_current_version(self):
        user = self.admins["support_admin"]
        state = AdminAccountSecurityState.objects.create(user=user, session_version=3)
        authentication = AdminAwareJWTAuthentication()
        token = AccessToken.for_user(user)
        with self.assertRaises(AuthenticationFailed):
            authentication.get_user(token)
        token["admin_session_version"] = 2
        with self.assertRaises(AuthenticationFailed):
            authentication.get_user(token)
        token["admin_session_version"] = 3
        self.assertEqual(authentication.get_user(token).pk, user.pk)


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

