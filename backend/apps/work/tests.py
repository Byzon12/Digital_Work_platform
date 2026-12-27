from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from apps.marketplace.models import Category


@override_settings(DEBUG=True)
class EmployerWorkerLifecycleTests(APITestCase):
    def setUp(self):
        self.password = "Secure-test-pass-2026!"
        self.employer = self._register_and_login("employer", "employer-flow@example.test")
        self.worker = self._register_and_login("worker", "worker-flow@example.test")

    def _register_and_login(self, account_type, email):
        username = f"{account_type}_flow_user"
        response = self.client.post(
            "/api/v1/auth/register/",
            {
                "username": username,
                "email": email,
                "password": self.password,
                "display_name": f"{account_type.title()} Flow User",
                "account_type": account_type,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        response = self.client.post(
            f"/api/v1/auth/{account_type}/token/",
            {"username": username, "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["access"]

    def _auth(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_work_lifecycle_and_payment_status_are_visible_to_both_sides(self):
        self._auth(self.employer)
        response = self.client.post(
            "/api/v1/organizations/",
            {"name": "Flow Test Studio", "slug": "flow-test-studio", "country_code": "KE"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        organization_id = response.data["id"]
        category = Category.objects.create(name="Flow Test", slug="flow-test")

        response = self.client.post(
            "/api/v1/listings/",
            {
                "organization": organization_id,
                "category": category.id,
                "title": "Review product feedback",
                "description": "Review the supplied customer feedback and summarize themes.",
                "compensation_minor": 125000,
                "currency": "KES",
                "access_mode": "application",
                "work_mode": "remote",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        listing_id = response.data["id"]
        response = self.client.post(f"/api/v1/listings/{listing_id}/publish/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "pending_review")

        admin = get_user_model().objects.create_superuser(
            username="lifecycle_super_admin",
            email="lifecycle-admin@example.test",
            password=self.password,
        )
        admin_client = APIClient()
        admin_client.force_authenticate(admin)
        response = admin_client.post(
            f"/api/v1/admin/listings/{listing_id}/action/",
            {"action": "approve", "reason": "Mock funded lifecycle test listing"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "open")

        self._auth(self.worker)
        response = self.client.post(
            "/api/v1/applications/",
            {"listing": listing_id, "proposal": "I can deliver a clear summary."},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        application_id = response.data["id"]

        self._auth(self.employer)
        response = self.client.post(
            f"/api/v1/applications/{application_id}/decision/",
            {"decision": "accepted"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "accepted")
        assignment_id = response.data.get("assignment", {}).get("id")
        if assignment_id is None:
            response = self.client.get("/api/v1/assignments/")
            self.assertEqual(response.status_code, 200)
            assignment_id = response.data["results"][0]["id"]

        self._auth(self.worker)
        response = self.client.post(
            "/api/v1/submissions/",
            {
                "assignment": assignment_id,
                "message": "Reviewed all feedback and attached the summary.",
                "deliverable_url": "https://example.test/deliverables/summary",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        response = self.client.get("/api/v1/assignments/")
        assignment = response.data["results"][0]
        self.assertEqual(assignment["status"], "submitted")
        self.assertEqual(assignment["payment_status"], "not_due")

        self._auth(self.employer)
        response = self.client.get("/api/v1/submissions/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["message"], "Reviewed all feedback and attached the summary.")
        response = self.client.post(
            f"/api/v1/assignments/{assignment_id}/review/",
            {"decision": "approve", "note": "Accepted."},
            format="json",
        )
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data["assignment"]["status"], "approved")
        self.assertTrue(response.data["payout_started"])
        self.assertEqual(response.data["assignment"]["payment_status"], "paid")
        self.assertEqual(response.data["split"], {"worker_percent": 75, "platform_percent": 25})

        self._auth(self.worker)
        response = self.client.get("/api/v1/assignments/")
        self.assertEqual(response.data["results"][0]["payment_status"], "paid")
        response = self.client.post(
            f"/api/v1/assignments/{assignment_id}/payment/",
            {"reference": "PAY-FLOW-001"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

        self._auth(self.employer)
        response = self.client.post(
            f"/api/v1/assignments/{assignment_id}/payment/",
            {"reference": "PAY-FLOW-001"},
            format="json",
        )
        self.assertEqual(response.status_code, 410, response.data)

        self._auth(self.worker)
        response = self.client.get("/api/v1/assignments/")
        self.assertEqual(response.data["results"][0]["payment_status"], "paid")
        self.assertTrue(response.data["results"][0]["payment_reference"].startswith("MOCK-PAYOUT-"))
        response = self.client.get(f"/api/v1/assignments/{assignment_id}/history/")
        self.assertTrue(any("Mock payout recorded" in event["note"] for event in response.data["results"]))
