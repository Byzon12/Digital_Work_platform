from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch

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
        response = self.client.get(f"/api/v1/assignments/{assignment_id}/tasking/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["workspace"]["consent_status"], "pending")
        response = self.client.post(
            "/api/v1/submissions/",
            {"assignment": assignment_id, "message": "Must not submit before consent."},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        response = self.client.post(
            f"/api/v1/assignments/{assignment_id}/tasking/consent/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        response = self.client.patch(
            f"/api/v1/assignments/{assignment_id}/tasking/draft/",
            {"draft": {"response": "Saved before submission", "attachment_ids": []}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

        started_at = timezone.now()
        with patch("apps.work.tasking.timezone.now", return_value=started_at):
            response = self.client.post(
                f"/api/v1/assignments/{assignment_id}/tasking/session/",
                {"action": "start", "page_visible": True, "page_focused": True},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        session_id = response.data["session_id"]
        with patch("apps.work.tasking.timezone.now", return_value=started_at + timedelta(seconds=15)):
            response = self.client.post(
                f"/api/v1/assignments/{assignment_id}/tasking/session/",
                {"action": "heartbeat", "session_id": session_id, "page_visible": True, "page_focused": True, "meaningful_activity": False, "active_seconds": 0},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["active_time_seconds"], 0)
        with patch("apps.work.tasking.timezone.now", return_value=started_at + timedelta(seconds=30)):
            response = self.client.post(
                f"/api/v1/assignments/{assignment_id}/tasking/session/",
                {"action": "heartbeat", "session_id": session_id, "page_visible": True, "page_focused": True, "meaningful_activity": True, "active_seconds": 10},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["active_time_seconds"], 10)
        with patch("apps.work.tasking.timezone.now", return_value=started_at + timedelta(seconds=45)):
            response = self.client.post(
                f"/api/v1/assignments/{assignment_id}/tasking/session/",
                {"action": "heartbeat", "session_id": session_id, "page_visible": False, "page_focused": False, "meaningful_activity": False, "active_seconds": 0},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["active_time_seconds"], 10)
        with patch("apps.work.tasking.timezone.now", return_value=started_at + timedelta(seconds=60)):
            response = self.client.post(
                f"/api/v1/assignments/{assignment_id}/tasking/session/",
                {"action": "heartbeat", "session_id": session_id, "page_visible": True, "page_focused": True, "meaningful_activity": True, "active_seconds": 15},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["active_time_seconds"], 10)
        with patch("apps.work.tasking.timezone.now", return_value=started_at + timedelta(seconds=75)):
            response = self.client.post(
                f"/api/v1/assignments/{assignment_id}/tasking/session/",
                {"action": "pause", "session_id": session_id, "page_visible": True, "page_focused": True, "meaningful_activity": True, "active_seconds": 8},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["tracking_state"], "paused")
        self.assertEqual(response.data["active_time_seconds"], 18)

        temporary_media = TemporaryDirectory()
        self.addCleanup(temporary_media.cleanup)
        media_settings = override_settings(MEDIA_ROOT=temporary_media.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        response = self.client.post(
            f"/api/v1/assignments/{assignment_id}/tasking/attachments/",
            {"file": SimpleUploadedFile("summary.txt", b"Verified task deliverable.", content_type="text/plain")},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.data)
        attachment_id = response.data["id"]
        response = self.client.post(
            "/api/v1/submissions/",
            {
                "assignment": assignment_id,
                "message": "Reviewed all feedback and attached the summary.",
                "deliverable_url": "https://example.test/deliverables/summary",
                "attachment_ids": [attachment_id],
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
        self.assertEqual(response.data["results"][0]["files"][0]["file_name"], "summary.txt")
        response = self.client.get(f"/api/v1/tasking-attachments/{attachment_id}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"Verified task deliverable.")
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


@override_settings(DEBUG=True)
class TaskingAuthorizationAndReturnTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.worker = User.objects.create_user(
            username="tasking_worker", email="tasking-worker@example.test",
            password="Secure-test-pass-2026!", account_type="worker",
        )
        self.other_worker = User.objects.create_user(
            username="other_tasking_worker", email="other-tasking-worker@example.test",
            password="Secure-test-pass-2026!", account_type="worker",
        )
        self.employer = User.objects.create_user(
            username="tasking_employer", email="tasking-employer@example.test",
            password="Secure-test-pass-2026!", account_type="employer",
        )
        from apps.organizations.models import Membership, Organization
        from apps.marketplace.models import WorkListing
        self.organization = Organization.objects.create(
            name="Tasking Studio", slug="tasking-studio", created_by=self.employer,
        )
        Membership.objects.create(
            organization=self.organization, user=self.employer, role=Membership.Role.OWNER,
        )
        self.category = Category.objects.create(name="Tasking category", slug="tasking-category")
        self.listing = WorkListing.objects.create(
            organization=self.organization, created_by=self.employer,
            category=self.category, title="Complete tasking test",
            description="Complete the task using the provided instructions.",
            requirements="Submit a clear response.", compensation_minor=10000,
            currency="KES", status=WorkListing.Status.CLOSED,
        )
        from apps.work.models import Assignment
        self.assignment = Assignment.objects.create(
            listing=self.listing, worker=self.worker, assigned_by=self.employer,
        )

    def test_assignment_is_worker_scoped_and_requires_consent(self):
        from apps.work.models import Assignment
        self.client.force_authenticate(self.other_worker)
        response = self.client.get(f"/api/v1/assignments/{self.assignment.id}/tasking/")
        self.assertEqual(response.status_code, 404)

        self.client.force_authenticate(self.employer)
        response = self.client.get(f"/api/v1/assignments/{self.assignment.id}/tasking/")
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(self.worker)
        response = self.client.patch(
            f"/api/v1/assignments/{self.assignment.id}/tasking/draft/",
            {"draft": {"response": "blocked"}}, format="json",
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/tasking/session/",
            {"action": "start", "page_visible": True, "page_focused": True}, format="json",
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            "/api/v1/submissions/",
            {"assignment": self.assignment.id, "message": "Blocked before consent."}, format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, Assignment.Status.ACTIVE)

    def test_declining_consent_returns_assignment_and_shows_reason_to_employer(self):
        from apps.work.models import Assignment, AssignmentEvent
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/tasking/consent/",
            {"decision": "decline", "reason": "The requested deadline conflicts with my availability."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, Assignment.Status.RETURNED)
        self.assertEqual(self.assignment.tasking.consent_status, "declined")
        self.assertEqual(self.assignment.tasking.return_reason, "The requested deadline conflicts with my availability.")
        self.assertTrue(AssignmentEvent.objects.filter(
            assignment=self.assignment, to_status=Assignment.Status.RETURNED,
        ).exists())

        self.client.force_authenticate(self.employer)
        response = self.client.get("/api/v1/assignments/")
        self.assertEqual(response.status_code, 200)
        returned = response.data["results"][0]
        self.assertEqual(returned["status"], Assignment.Status.RETURNED)
        self.assertEqual(returned["return_reason"], "The requested deadline conflicts with my availability.")

    def test_second_tasking_session_is_rejected_while_first_lease_is_fresh(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/tasking/consent/",
            {"decision": "accept"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        path = f"/api/v1/assignments/{self.assignment.id}/tasking/session/"
        response = self.client.post(path, {"action": "start", "page_visible": True, "page_focused": True}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        session_id = response.data["session_id"]
        response = self.client.post(path, {"action": "start", "page_visible": True, "page_focused": True}, format="json")
        self.assertEqual(response.status_code, 409, response.data)
        response = self.client.post(
            path,
            {"action": "pause", "session_id": session_id, "page_visible": True, "page_focused": True, "meaningful_activity": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_worker_can_return_accepted_assignment_with_reason(self):
        from apps.work.models import Assignment, AssignmentEvent
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/tasking/consent/",
            {"decision": "accept"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        reason = "The instructions need clarification before I can continue."
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/tasking/return/",
            {"reason": reason}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, Assignment.Status.RETURNED)
        self.assertEqual(self.assignment.tasking.return_reason, reason)
        self.assertTrue(AssignmentEvent.objects.filter(
            assignment=self.assignment, to_status=Assignment.Status.RETURNED, note__contains=reason,
        ).exists())
        self.client.force_authenticate(self.employer)
        response = self.client.get("/api/v1/assignments/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["return_reason"], reason)
