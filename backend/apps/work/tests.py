from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch
from decimal import Decimal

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

    def test_onsite_cross_platform_attendance_and_authorization(self):
        web, mobile = APIClient(), APIClient()
        web.credentials(HTTP_AUTHORIZATION=f"Bearer {self.employer}", HTTP_USER_AGENT="Browser")
        mobile.credentials(HTTP_AUTHORIZATION=f"Bearer {self.worker}", HTTP_USER_AGENT="Dart")
        site = {"latitude": -1.29, "longitude": 36.82, "accuracy": 5}
        far = dict(site, latitude=-1.295)
        org = web.post("/api/v1/organizations/", {"name": "Local", "slug": "local", "country_code": "KE"}, format="json")
        listings = "/api/v1/listings/"
        apps = "/api/v1/applications/"
        jobs = "/api/v1/assignments/"
        submissions = "/api/v1/submissions/"
        payload = dict(site, organization=org.data["id"], category=Category.objects.create(name="Site", slug="site").pk,
                       title="Stock check", description="Count inventory", work_mode="onsite", site_confirmed=True,
                       payment_model="hourly", hourly_rate_minor=10000, compensation_minor=20000,
                       estimated_duration_hours=1, max_payable_hours=2)
        self.assertEqual(mobile.post(listings, payload, format="json").status_code, 403)
        self.assertEqual(web.post(listings, dict(payload, site_confirmed=False), format="json").status_code, 400)
        result = web.post(listings, payload, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        pk = result.data["id"]
        self.assertFalse(mobile.get(listings, site).data["results"])
        self.assertEqual(web.post(f"{listings}{pk}/publish/").status_code, 200)
        admin = APIClient()
        admin.force_authenticate(get_user_model().objects.create_superuser(
            username="siteadmin", email="site@example.test", password=self.password))
        self.assertEqual(admin.post(f"/api/v1/admin/listings/{pk}/action/",
            {"action": "approve", "reason": "Funding verified"}, format="json").status_code, 200)
        self.assertEqual(mobile.get("/api/v1/admin/disputes/").status_code, 403)
        self.assertEqual(admin.get("/api/v1/admin/disputes/").status_code, 200)
        self.assertFalse(mobile.get(listings, far).data["results"])
        self.assertEqual(mobile.get(listings, site).data["results"][0]["id"], pk)
        self.assertEqual(mobile.post(apps, dict(far, listing=pk), format="json").status_code, 400)
        preview = mobile.get(listings, site).data["results"][0]
        self.assertNotIn("latitude", preview)
        self.assertNotIn("address", preview)
        self.assertEqual(preview["distance_band_m"], 100)
        app = mobile.post(apps, dict(site, listing=pk, proposal="Available"), format="json")
        self.assertEqual(app.status_code, 201, app.data)
        decision = web.post(f"{apps}{app.data['id']}/decision/", {"decision": "accepted"}, format="json")
        self.assertEqual(decision.status_code, 200, decision.data)
        job = mobile.get(jobs).data["results"][0]["id"]
        url = f"{jobs}{job}/attendance/"
        self.assertEqual(web.post(url, dict(site, action="in"), format="json").status_code, 403)
        self.assertEqual(mobile.get(f"{jobs}{job}/tasking/").status_code, 404)
        self.assertEqual(mobile.post(url, dict(far, action="in"), format="json").status_code, 400)
        stranger = APIClient()
        stranger.force_authenticate(get_user_model().objects.create_user(
            username="other_worker", email="other@example.test", account_type="worker"))
        self.assertEqual(stranger.post(url, dict(site, action="in"), format="json").status_code, 404)
        self.assertEqual(mobile.post(f"{jobs}{job}/review/", {}, format="json").status_code, 403)
        from unittest.mock import patch
        thread = f"{jobs}{job}/messages/"
        self.assertEqual(stranger.get(thread).status_code, 404)
        self.assertEqual(mobile.post(thread, {"body":"Arriving soon"}, format="json").status_code, 201)
        self.assertEqual(web.get(thread).data["results"][0]["body"], "Arriving soon")
        self.assertEqual(stranger.post(thread, {"body":"hello"}, format="json").status_code, 404)
        route = dict(site, assignment=job, mode="WALK")
        endpoint = "/api/v1/locations/route/"
        self.assertEqual(stranger.post(endpoint, route, format="json").status_code, 404)
        with patch("apps.marketplace.location_services.google", return_value={"routes": [{"duration": "60s"}]}):
            self.assertEqual(mobile.post(endpoint, route, format="json").data["duration"], "60s")
        self.assertEqual(mobile.post(url, {"action":"travel"}, format="json").status_code, 200)
        self.assertEqual(mobile.post(url, dict(site, action="arrive", accuracy=700), format="json").status_code, 400)
        self.assertEqual(mobile.post(url, dict(site, action="arrive", accuracy=5), format="json").status_code, 200)
        visibility = jobs + "visibility/"
        hide = {"assignment": job, "hidden": True}
        self.assertEqual(mobile.post(visibility, hide, format="json").status_code, 404)
        check = mobile.post(url, dict(site, action="in"), format="json")
        self.assertEqual(check.status_code, 200, check.data)
        self._auth(self.worker)
        self.assertEqual(self.client.post(url, dict(site, action="in"), format="json").status_code, 409)
        self.assertEqual(mobile.post(url, dict(site, action="out", session=-1), format="json").status_code, 409)
        report = {"assignment": job, "message": "Counted all stock"}
        self.assertEqual(self.client.post(submissions, report, format="json").status_code, 400)
        from .models import Attendance
        Attendance.objects.update(started_at=timezone.now() - timedelta(hours=3))
        out = self.client.post(url, dict(site, action="out", session=check.data["session"]), format="json")
        self.assertEqual(out.status_code, 200, out.data)
        self.assertGreaterEqual(mobile.get(jobs).data["results"][0]["active_time_seconds"], 10800)
        result = mobile.post(submissions, report, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        review = web.post(f"{jobs}{job}/review/", {"decision": "approve", "classification": "no_errors",
                          "feedback": "Count verified"}, format="json")
        self.assertEqual(review.status_code, 202, review.data)
        paid = mobile.get(jobs).data["results"][0]
        self.assertEqual(paid["payment_status"], "paid")
        self.assertEqual(paid["worker_amount_minor"] + paid["platform_fee_minor"], 20000)
        self.assertEqual(web.post(visibility, hide, format="json").status_code, 403)
        self.assertEqual(stranger.post(visibility, hide, format="json").status_code, 404)
        self.assertEqual(mobile.post(visibility, hide, format="json").status_code, 200)
        self.assertEqual(self.client.get(visibility).data["hidden"], [job])
        self.client.post(visibility, {"hide_completed": True}, format="json")
        self.client.post(visibility, dict(hide, hidden=False), format="json")
        self.assertEqual(mobile.get(visibility).data, {"hide_completed":True, "hidden":[]})
        self.assertEqual(mobile.get(jobs).data["results"][0]["payment_status"], "paid")

    def test_mobile_post_web_discovery_and_location_boundary(self):
        from math import degrees
        from apps.marketplace.proximity import nearby
        self.assertTrue(nearby((0, 0), degrees(499.99 / 6371000), 0))
        self.assertFalse(nearby((0, 0), degrees(500.01 / 6371000), 0))
        mobile = APIClient()
        mobile.credentials(HTTP_AUTHORIZATION=f"Bearer {self.employer}", HTTP_USER_AGENT="Dart")
        org = mobile.post("/api/v1/organizations/", {"name": "Shop", "slug": "shop", "country_code": "KE"}, format="json")
        path = "/api/v1/listings/"
        payload = dict(organization=org.data["id"], category=Category.objects.create(name="Shop", slug="shop").pk,
                       title="Unload stock", description="Sort boxes", work_mode="onsite", site_confirmed=True, compensation_minor=10000)
        self.assertEqual(mobile.post(path, payload, format="json").status_code, 400)
        post = mobile.post(path, dict(payload, latitude=0, longitude=0), format="json")
        self.assertEqual(post.status_code, 201, post.data)
        pk = post.data["id"]
        self.assertEqual(mobile.post(f"{path}{pk}/publish/").status_code, 200)
        from apps.marketplace.models import WorkListing
        WorkListing.objects.filter(pk=pk).update(status="open")
        self.assertEqual(self.client.get(f"{path}{pk}/").status_code, 404)
        self._auth(self.worker)
        self.assertFalse(self.client.get(path).data["results"])
        self.assertEqual(self.client.get(path, {"latitude": "nan", "longitude": 0}).status_code, 400)
        page = self.client.get(path, {"work_mode": "onsite", "latitude": 0, "longitude": .004})
        self.assertEqual(page.data["results"][0]["id"], pk)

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

        response = self.client.get("/api/v1/notifications/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(
            any(item["title"] == "Application submitted" for item in response.data["results"])
        )

        self._auth(self.employer)
        response = self.client.get("/api/v1/notifications/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(
            any(item["title"] == "New worker application" for item in response.data["results"])
        )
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
            {"decision": "approve", "classification": "no_errors", "quality_score": 100,
             "feedback": "Accepted without errors."},
            format="json",
        )
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data["assignment"]["status"], "approved")
        self.assertTrue(response.data["payout_started"])
        self.assertEqual(response.data["review"]["quality_score"], 100)
        self.assertEqual(response.data["review"]["classification"], "no_errors")
        self.assertEqual(response.data["assignment"]["payment_status"], "paid")
        self.assertEqual(response.data["split"], {"worker_percent": 75, "platform_percent": 25})
        duplicate = self.client.post(
            f"/api/v1/assignments/{assignment_id}/review/",
            {"decision": "approve", "classification": "no_errors", "quality_score": 100,
             "feedback": "Duplicate review attempt."}, format="json",
        )
        self.assertEqual(duplicate.status_code, 409, duplicate.data)

        self._auth(self.worker)
        performance = self.client.get("/api/v1/workers/me/performance/")
        self.assertEqual(performance.status_code, 200, performance.data)
        self.assertEqual(performance.data["quality_rating"], 100)
        self.assertEqual(performance.data["reviewed_tasks"], 1)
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
        response = self.client.patch(
            f"/api/v1/assignments/{self.assignment.id}/tasking/draft/",
            {"draft": {"response": "Completed the first section before returning."}}, format="json",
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

        case = self.assignment.return_case
        response = self.client.get("/api/v1/returned-work/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["results"][0]["id"], case.id)
        self.assertEqual(response.data["results"][0]["reason"], reason)
        self.assertEqual(response.data["results"][0]["saved_progress"]["response"], "Completed the first section before returning.")
        response = self.client.get("/api/v1/notifications/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any("returned an assignment" in item["title"].lower() for item in response.data["results"]))

        self.client.force_authenticate(self.other_worker)
        response = self.client.post(
            f"/api/v1/returned-work/{case.id}/action/",
            {"action": "resolve", "message": "Not authorized."}, format="json",
        )
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(self.employer)
        response = self.client.post(
            f"/api/v1/returned-work/{case.id}/action/",
            {"action": "message", "message": "I replaced the inaccessible file."}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.client.force_authenticate(self.worker)
        notifications = self.client.get("/api/v1/notifications/")
        self.assertEqual(notifications.status_code, 200)
        self.assertTrue(any(item["title"] == "Employer sent a return-case message" for item in notifications.data["results"]))
        unread = next(item for item in notifications.data["results"] if not item["is_read"])
        self.client.force_authenticate(self.other_worker)
        blocked = self.client.post(f"/api/v1/notifications/{unread['id']}/read/", {}, format="json")
        self.assertEqual(blocked.status_code, 404)
        self.client.force_authenticate(self.worker)
        marked = self.client.post(f"/api/v1/notifications/{unread['id']}/read/", {}, format="json")
        self.assertEqual(marked.status_code, 200, marked.data)
        self.assertTrue(marked.data["is_read"])
        self.client.force_authenticate(self.employer)
        response = self.client.post(
            f"/api/v1/returned-work/{case.id}/action/",
            {"action": "offer_back", "message": "The issue is resolved; please continue if you are available."}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["case"]["status"], "offered")

        self.client.force_authenticate(self.worker)
        response = self.client.post(
            f"/api/v1/returned-work/{case.id}/respond/",
            {"decision": "accept", "message": "I can resume now."}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, Assignment.Status.ACTIVE)
        self.assertEqual(self.assignment.tasking.consent_status, "pending")
        self.assertEqual(response.data["case"]["status"], "resolved")

    def test_returned_work_reassignment_requires_funded_escrow_and_pending_eligible_worker(self):
        from apps.finance.models import ListingEscrow
        from apps.work.models import Application, Assignment, ReturnedWorkCase
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/tasking/consent/",
            {"decision": "accept"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/tasking/return/",
            {"reason": "I cannot complete this assignment due to an access problem."}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        case = ReturnedWorkCase.objects.get(assignment=self.assignment)
        application = Application.objects.create(
            listing=self.listing, worker=self.other_worker, proposal="I can take over the work.",
        )
        self.client.force_authenticate(self.employer)
        response = self.client.post(
            f"/api/v1/returned-work/{case.id}/action/",
            {"action": "reassign", "message": "Assigning the remaining work to this applicant.", "application_id": application.id},
            format="json",
        )
        self.assertEqual(response.status_code, 409, response.data)
        ListingEscrow.objects.create(
            listing=self.listing, amount_minor=self.listing.compensation_minor, currency="KES",
            payment_mode=ListingEscrow.PaymentMode.MOCK, status=ListingEscrow.Status.HELD,
        )
        response = self.client.post(
            f"/api/v1/returned-work/{case.id}/action/",
            {"action": "reassign", "message": "Assigning the remaining work to this applicant.", "application_id": application.id},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["case"]["status"], "reassigned")
        replacement = Assignment.objects.get(application=application)
        self.assertEqual(replacement.worker_id, self.other_worker.id)
        self.assertEqual(replacement.terms_snapshot["title"], self.listing.title)


@override_settings(DEBUG=True)
class QualityReviewRulesTests(APITestCase):
    def test_standardized_scores_and_ranges(self):
        from apps.work.quality import quality_score
        from rest_framework.exceptions import ValidationError as DRFValidationError
        expected = {"no_errors": 100, "minor": 75, "simple": 65, "moderate": 40}
        for classification, score in expected.items():
            with self.subTest(classification=classification):
                self.assertEqual(quality_score(classification), score)
        self.assertEqual(quality_score("human_error", 90), 90)
        self.assertEqual(quality_score("human_error", 99), 99)
        self.assertEqual(quality_score("major", 0), 0)
        self.assertEqual(quality_score("major", 19), 19)
        for classification, score in (("human_error", 89), ("human_error", 100), ("major", 20), ("major", -1), ("minor", 74)):
            with self.subTest(classification=classification, score=score), self.assertRaises(DRFValidationError):
                quality_score(classification, score)


@override_settings(DEBUG=True)
class QualityReviewPaymentIntegrationTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.worker = User.objects.create_user(
            username="quality_worker", email="quality-worker@example.test",
            password="Secure-test-pass-2026!", account_type="worker",
        )
        self.employer = User.objects.create_user(
            username="quality_employer", email="quality-employer@example.test",
            password="Secure-test-pass-2026!", account_type="employer",
        )
        self.other_employer = User.objects.create_user(
            username="quality_other_employer", email="quality-other-employer@example.test",
            password="Secure-test-pass-2026!", account_type="employer",
        )
        from apps.finance.models import ListingEscrow
        from apps.marketplace.models import WorkListing
        from apps.organizations.models import Membership, Organization
        from apps.work.models import Assignment, Submission, TaskingWorkspace
        from apps.work.terms import snapshot_listing_terms

        self.organization = Organization.objects.create(
            name="Quality Review Studio", slug="quality-review-studio", created_by=self.employer,
        )
        Membership.objects.create(organization=self.organization, user=self.employer, role=Membership.Role.OWNER)
        self.category = Category.objects.create(name="Quality Review", slug="quality-review")
        self.listing = WorkListing.objects.create(
            organization=self.organization, created_by=self.employer, category=self.category,
            title="Review labeled feedback", description="Label customer comments accurately.",
            requirements="Use the approved labels.", task_guidelines="Check every record before submission.",
            compensation_minor=15000, per_worker_budget_minor=10000,
            performance_bonus_budget_minor=5000, required_workers=1, currency="KES",
            status=WorkListing.Status.CLOSED,
        )
        self.escrow = ListingEscrow.objects.create(
            listing=self.listing, amount_minor=15000, currency="KES",
            payment_mode=ListingEscrow.PaymentMode.MOCK, status=ListingEscrow.Status.HELD,
        )
        self.assignment = Assignment.objects.create(
            listing=self.listing, worker=self.worker, assigned_by=self.employer,
            status=Assignment.Status.SUBMITTED, terms_snapshot=snapshot_listing_terms(self.listing),
        )
        TaskingWorkspace.objects.create(assignment=self.assignment, consent_status="accepted", active_time_seconds=3600)
        self.submission = Submission.objects.create(
            assignment=self.assignment, worker=self.worker, message="All 500 records labeled and checked.",
        )

    def test_review_scores_once_pays_base_and_optional_bonus_separately(self):
        from apps.finance.models import LedgerTransaction, PerformanceBonusPayment
        from apps.work.models import SubmissionReview
        self.client.force_authenticate(self.other_employer)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/review/",
            {"decision": "approve", "classification": "no_errors", "quality_score": 100, "feedback": "Excellent work."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(self.employer)
        with patch.dict("os.environ", {"DWP_PAYMENT_MODE": "mock"}):
            response = self.client.post(
                f"/api/v1/assignments/{self.assignment.id}/review/",
                {"decision": "approve", "classification": "no_errors", "quality_score": 100,
                 "feedback": "Accurate and complete.", "bonus_amount_minor": 5000},
                format="json",
            )
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data["review"]["quality_score"], 100)
        self.assertTrue(response.data["payout_started"])
        self.assertTrue(response.data["bonus_started"], response.data)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.payout_amount_minor, 10000)
        self.assertEqual(self.assignment.worker_amount_minor, 7500)
        payment = PerformanceBonusPayment.objects.get(assignment=self.assignment)
        self.assertEqual(payment.status, PerformanceBonusPayment.Status.PAID)
        self.assertEqual(payment.worker_amount_minor, 5000)
        self.assertEqual(LedgerTransaction.objects.filter(kind=LedgerTransaction.Kind.PERFORMANCE_BONUS).count(), 1)

        self.client.force_authenticate(self.worker)
        notifications = self.client.get("/api/v1/notifications/")
        self.assertEqual(notifications.status_code, 200)
        self.assertTrue(any(item["title"] == "Work approved" for item in notifications.data["results"]))
        self.assertTrue(any(item["title"] == "Performance bonus initiated" for item in notifications.data["results"]))
        response = self.client.get("/api/v1/workers/me/performance/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["quality_rating"], 100)
        self.assertEqual(response.data["bonuses_earned_minor"], 5000)

        self.client.force_authenticate(self.employer)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/review/",
            {"decision": "approve", "classification": "no_errors", "quality_score": 100,
             "feedback": "Duplicate request.", "bonus_amount_minor": 5000}, format="json",
        )
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(PerformanceBonusPayment.objects.filter(assignment=self.assignment).count(), 1)
        review = SubmissionReview.objects.get(assignment=self.assignment)
        review.quality_score = 99
        with self.assertRaises(ValidationError):
            review.save()

    def test_approved_lower_quality_rating_does_not_reduce_agreed_payment(self):
        self.client.force_authenticate(self.employer)
        with patch.dict("os.environ", {"DWP_PAYMENT_MODE": "mock"}):
            response = self.client.post(
                f"/api/v1/assignments/{self.assignment.id}/review/",
                {"decision": "approve", "classification": "simple", "quality_score": 65,
                 "feedback": "A few clear mistakes remain, but this is usable."}, format="json",
            )
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data["review"]["quality_score"], 65)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.payout_amount_minor, 10000)

    def test_revision_history_is_kept_and_only_final_score_counts(self):
        from apps.work.models import SubmissionReview
        self.client.force_authenticate(self.employer)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/review/",
            {"decision": "revision", "classification": "human_error", "quality_score": 94,
             "feedback": "Please correct the two mislabeled records."}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["assignment"]["status"], "revision")
        self.assertEqual(response.data["assignment"]["payment_status"], "not_due")

        self.client.force_authenticate(self.worker)
        response = self.client.post(
            "/api/v1/submissions/",
            {"assignment": self.assignment.id, "message": "Corrected the two labels and rechecked the batch."},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        latest_id = response.data["id"]
        self.client.force_authenticate(self.employer)
        notifications = self.client.get("/api/v1/notifications/")
        self.assertTrue(any(item["title"] == "Work is ready for review" for item in notifications.data["results"]))
        with patch.dict("os.environ", {"DWP_PAYMENT_MODE": "mock"}):
            response = self.client.post(
                f"/api/v1/assignments/{self.assignment.id}/review/",
                {"submission_id": latest_id, "decision": "approve", "classification": "minor",
                 "quality_score": 75, "feedback": "Accepted with a few minor errors."}, format="json",
            )
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(SubmissionReview.objects.filter(assignment=self.assignment).count(), 2)
        self.client.force_authenticate(self.worker)
        performance = self.client.get("/api/v1/workers/me/performance/")
        self.assertEqual(performance.data["quality_rating"], 75)
        self.assertEqual(performance.data["reviewed_tasks"], 1)
        self.assertEqual(performance.data["revision_count"], 1)

    def test_rejection_is_recorded_without_creating_a_payout(self):
        from apps.work.models import Assignment
        self.client.force_authenticate(self.employer)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment.id}/review/",
            {"decision": "reject", "classification": "major", "quality_score": 19,
             "feedback": "The submitted labels do not meet the task objective."}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["assignment"]["status"], Assignment.Status.REJECTED)
        self.assertEqual(response.data["assignment"]["payment_status"], Assignment.PaymentStatus.NOT_DUE)
        self.assertEqual(response.data["review"]["quality_score"], 19)


@override_settings(DEBUG=True)
class WorkPaymentTermsTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.employer = User.objects.create_user(username="terms_employer", email="terms-employer@example.test", password="Secure-test-pass-2026!", account_type="employer")
        self.worker = User.objects.create_user(username="terms_worker", email="terms-worker@example.test", password="Secure-test-pass-2026!", account_type="worker")
        from apps.organizations.models import Membership, Organization
        self.organization = Organization.objects.create(name="Terms Organization", slug="terms-organization", created_by=self.employer)
        Membership.objects.create(organization=self.organization, user=self.employer, role=Membership.Role.OWNER)
        self.category = Category.objects.create(name="Terms Category", slug="terms-category")

    def listing_payload(self, payment_model, tracking_method, allow_copy=True, allow_paste=True):
        payload = {
            "organization": self.organization.id, "category": self.category.id,
            "title": f"{payment_model} {tracking_method} work", "description": "Complete the agreed digital work.",
            "requirements": "Follow the quality requirements.", "task_guidelines": "Use the provided instructions.",
            "payment_model": payment_model, "currency": "KES", "access_mode": "application",
            "work_mode": "remote", "estimated_duration_hours": "3.00", "max_payable_hours": "8.00",
            "tracking_method": tracking_method, "allow_copy": allow_copy, "allow_paste": allow_paste,
        }
        if payment_model == "hourly":
            payload["hourly_rate_minor"] = 50000
        else:
            payload["compensation_minor"] = 250000
        return payload

    def test_four_payment_and_tracking_combinations_persist_terms_and_budget(self):
        self.client.force_authenticate(self.employer)
        for payment_model in ("hourly", "fixed"):
            for tracking_method in ("active_time", "agreed_duration"):
                with self.subTest(payment_model=payment_model, tracking_method=tracking_method):
                    response = self.client.post(
                        "/api/v1/listings/",
                        self.listing_payload(payment_model, tracking_method, allow_copy=False, allow_paste=True),
                        format="json",
                    )
                    self.assertEqual(response.status_code, 201, response.data)
                    expected_budget = 400000 if payment_model == "hourly" else 250000
                    self.assertEqual(response.data["compensation_minor"], expected_budget)
                    self.assertEqual(response.data["payment_model"], payment_model)
                    self.assertEqual(response.data["tracking_method"], tracking_method)
                    self.assertFalse(response.data["allow_copy"])
                    self.assertTrue(response.data["allow_paste"])

    def test_worker_cannot_configure_or_create_employer_work(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            "/api/v1/listings/", self.listing_payload("hourly", "active_time"), format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_acceptance_freezes_terms_and_mock_settlement_is_capped_and_idempotent(self):
        from apps.finance.models import LedgerEntry, ListingEscrow
        from apps.finance.services import _settlement_amounts, begin_worker_payout, record_funding
        from apps.marketplace.models import WorkListing
        from apps.organizations.models import Membership
        from apps.work.models import Application, Assignment, TaskingWorkspace
        from apps.work.terms import snapshot_listing_terms

        expected = {
            ("hourly", "active_time"): (100000, 25000, 75000),
            ("hourly", "agreed_duration"): (150000, 37500, 112500),
            ("fixed", "active_time"): (250000, 62500, 187500),
            ("fixed", "agreed_duration"): (250000, 62500, 187500),
        }
        for payment_model, tracking_method in expected:
            listing = WorkListing.objects.create(
                organization=self.organization, created_by=self.employer, category=self.category,
                title=f"{payment_model}-{tracking_method}", description="Task", task_guidelines="Guidelines",
                payment_model=payment_model, hourly_rate_minor=50000 if payment_model == "hourly" else None,
                compensation_minor=400000 if payment_model == "hourly" else 250000,
                estimated_duration_hours=Decimal("3.00"), max_payable_hours=Decimal("8.00"),
                tracking_method=tracking_method, allow_copy=False, allow_paste=True, currency="KES",
                status=WorkListing.Status.OPEN,
            )
            escrow = ListingEscrow.objects.create(
                listing=listing, amount_minor=listing.compensation_minor, currency="KES",
                payment_mode=ListingEscrow.PaymentMode.MOCK, status=ListingEscrow.Status.HELD,
            )
            assignment = Assignment.objects.create(
                listing=listing, worker=self.worker, assigned_by=self.employer,
                terms_snapshot=snapshot_listing_terms(listing), status=Assignment.Status.APPROVED,
            )
            TaskingWorkspace.objects.create(assignment=assignment, active_time_seconds=7200)
            self.assertEqual(_settlement_amounts(assignment, escrow), expected[(payment_model, tracking_method)])
            if payment_model == "hourly" and tracking_method == "active_time":
                TaskingWorkspace.objects.filter(assignment=assignment).update(active_time_seconds=72000)
                self.assertEqual(_settlement_amounts(assignment, escrow), (400000, 100000, 300000))
                assignment.terms_snapshot["task_guidelines"] = "Changed after acceptance"
                with self.assertRaises(ValidationError):
                    assignment.save(update_fields=["terms_snapshot"])
                assignment.refresh_from_db()
                self.assertEqual(assignment.terms_snapshot["task_guidelines"], "Guidelines")

        # Exercise the real accepted-application path and pay the worker once.
        listing = WorkListing.objects.create(
            organization=self.organization, created_by=self.employer, category=self.category,
            title="Accepted hourly assignment", description="Task", task_guidelines="Do the work.",
            payment_model="hourly", hourly_rate_minor=50000, compensation_minor=400000,
            estimated_duration_hours=Decimal("3.00"), max_payable_hours=Decimal("8.00"),
            tracking_method="active_time", allow_copy=False, allow_paste=True,
            currency="KES", status=WorkListing.Status.OPEN,
        )
        escrow = ListingEscrow.objects.create(
            listing=listing, amount_minor=400000, currency="KES", payment_mode=ListingEscrow.PaymentMode.MOCK,
            status=ListingEscrow.Status.HELD,
        )
        record_funding(escrow, "MOCK-TERMS-FUND", is_mock=True)
        application = Application.objects.create(listing=listing, worker=self.worker, proposal="Ready to start")
        self.client.force_authenticate(self.employer)
        response = self.client.post(f"/api/v1/applications/{application.id}/decision/", {"decision": "accepted"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        assignment = Assignment.objects.get(application=application)
        self.assertEqual(assignment.terms_snapshot["task_guidelines"], "Do the work.")
        self.assertEqual(assignment.terms_snapshot["allow_copy"], False)
        TaskingWorkspace.objects.create(assignment=assignment, active_time_seconds=7200)
        self.client.force_authenticate(self.worker)
        tasking = self.client.get(f"/api/v1/assignments/{assignment.id}/tasking/")
        self.assertEqual(tasking.status_code, 200, tasking.data)
        self.assertEqual(tasking.data["listing"]["payment_model"], "hourly")
        self.assertFalse(tasking.data["listing"]["allow_copy"])
        self.assertTrue(tasking.data["listing"]["allow_paste"])
        self.assertEqual(tasking.data["listing"]["task_guidelines"], "Do the work.")
        consent = self.client.post(f"/api/v1/assignments/{assignment.id}/tasking/consent/", {"decision": "accept"}, format="json")
        self.assertEqual(consent.status_code, 200, consent.data)
        assignment.refresh_from_db()
        self.assertEqual(assignment.terms_snapshot["allow_copy"], False)
        self.assertEqual(assignment.terms_snapshot["task_guidelines"], "Do the work.")
        with patch("apps.finance.daraja.payment_mode", return_value="mock"):
            first = begin_worker_payout(assignment)
            second = begin_worker_payout(assignment)
        self.assertTrue(first[0], first[1])
        self.assertTrue(second[0], second[1])
        escrow.refresh_from_db()
        assignment.refresh_from_db()
        self.assertEqual(escrow.status, ListingEscrow.Status.PAID)
        self.assertEqual(escrow.amount_minor, 400000)
        self.assertEqual(escrow.worker_amount_minor, 75000)
        self.assertEqual(escrow.platform_fee_minor, 25000)
        self.assertEqual(assignment.payment_status, Assignment.PaymentStatus.PAID)
        self.assertEqual(LedgerEntry.objects.filter(transaction__reference=f"DWP-WORK-{escrow.pk}").count(), 2)
        self.assertEqual(LedgerEntry.objects.filter(transaction__reference=f"DWP-FEE-{escrow.pk}").count(), 2)
        self.assertTrue(LedgerEntry.objects.filter(transaction__reference=f"DWP-WORK-{escrow.pk}", account__user=self.worker, credit_minor=75000).exists())
        org_account = LedgerEntry.objects.filter(account__organization=self.organization).first().account
        org_totals = org_account.entries.aggregate(debits=Sum("debit_minor"), credits=Sum("credit_minor"))
        self.assertEqual(org_totals["credits"] - org_totals["debits"], 300000)


@override_settings(DEBUG=True)
class ApplicantCapacityAndDeviceEligibilityTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.employer = User.objects.create_user(username="capacity_employer", email="capacity-employer@example.test", password="Secure-test-pass-2026!", account_type="employer")
        self.workers = [
            User.objects.create_user(username=f"capacity_worker_{index}", email=f"capacity-worker-{index}@example.test", password="Secure-test-pass-2026!", account_type="worker")
            for index in range(1, 5)
        ]
        from apps.organizations.models import Membership, Organization
        self.organization = Organization.objects.create(name="Capacity Organization", slug="capacity-organization", created_by=self.employer)
        Membership.objects.create(organization=self.organization, user=self.employer, role=Membership.Role.OWNER)
        self.category = Category.objects.create(name="Capacity category", slug="capacity-category")

    def test_save_and_remove_cap_without_changing_legacy_funded_terms(self):
        from apps.marketplace.models import WorkListing
        from apps.finance.models import ListingEscrow
        from .models import Application
        listing = WorkListing.objects.create(
            organization=self.organization, category=self.category, title="Legacy job",
            description="Stock check", compensation_minor=10000, status="open")
        ListingEscrow.objects.create(listing=listing, amount_minor=10000, currency="KES",
                                     payment_mode="mock", status="held")
        for worker in self.workers[:2]:
            Application.objects.create(listing=listing, worker=worker)
        path = f"/api/v1/listings/{listing.pk}/"
        self.client.force_authenticate(self.workers[0])
        self.assertEqual(self.client.patch(path, {"max_applicants": 3}, format="json").status_code, 403)
        self.client.force_authenticate(self.employer)
        self.assertEqual(self.client.patch(path, {"max_applicants": 1}, format="json").status_code, 400)
        for cap, status in [(4, "open"), (2, "closed"), (None, "open")]:
            result = self.client.patch(path, {"max_applicants": cap}, format="json")
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(self.client.get(path).data["max_applicants"], cap)
            listing.refresh_from_db()
            self.assertEqual(listing.status, status)
            self.assertEqual(listing.compensation_minor, 10000)
            self.assertIsNone(listing.estimated_duration_hours)
            self.assertIsNone(listing.max_payable_hours)
            self.assertIsNone(listing.per_worker_budget_minor)

    def test_posting_funds_a_per_worker_budget_for_required_headcount(self):
        self.client.force_authenticate(self.employer)
        response = self.client.post("/api/v1/listings/", {
            "organization": self.organization.id,
            "category": self.category.id,
            "title": "Two-worker review project",
            "description": "Review work items.",
            "payment_model": "fixed",
            "compensation_minor": 50000,
            "currency": "KES",
            "required_workers": 2,
            "max_applicants": 8,
            "device_requirements": {"mandatory": ["webcam"], "alternatives": [["desktop", "laptop"]], "optional": []},
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["per_worker_budget_minor"], 50000)
        self.assertEqual(response.data["compensation_minor"], 100000)
        self.assertEqual(response.data["required_workers"], 2)
        self.assertEqual(response.data["max_applicants"], 8)
        self.assertEqual(response.data["device_requirements"]["alternatives"], [["desktop", "laptop"]])

    def test_capacity_closes_discovery_reopens_when_increased_and_allows_required_headcount(self):
        from apps.finance.models import ListingEscrow
        from apps.marketplace.models import WorkListing
        from apps.work.models import Application, Assignment

        listing = WorkListing.objects.create(
            organization=self.organization, created_by=self.employer, category=self.category,
            title="Two worker task", description="Complete the review.", requirements="Careful review.",
            compensation_minor=100000, per_worker_budget_minor=50000, payment_model="fixed",
            estimated_duration_hours=Decimal("2"), max_payable_hours=Decimal("4"),
            currency="KES", access_mode="application", status=WorkListing.Status.OPEN,
            max_applicants=2, required_workers=2,
            device_requirements={"mandatory": ["webcam"], "alternatives": [["desktop", "laptop"]], "optional": []},
        )
        escrow = ListingEscrow.objects.create(
            listing=listing, amount_minor=100000, currency="KES", payment_mode=ListingEscrow.PaymentMode.MOCK,
            status=ListingEscrow.Status.HELD,
        )
        from apps.finance.services import record_funding, begin_worker_payout
        record_funding(escrow, "MOCK-CAPACITY-FUND", is_mock=True)

        # Missing mandatory equipment and incomplete alternative groups are rejected.
        self.client.force_authenticate(self.workers[0])
        response = self.client.post("/api/v1/applications/", {"listing": listing.pk, "available_devices": ["laptop"]}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        response = self.client.post("/api/v1/applications/", {"listing": listing.pk, "available_devices": ["webcam", "tablet"]}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        response = self.client.post("/api/v1/applications/", {"listing": listing.pk, "available_devices": ["webcam", "laptop"]}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        first_application_id = response.data["id"]
        duplicate = self.client.post("/api/v1/applications/", {"listing": listing.pk, "available_devices": ["webcam", "laptop"]}, format="json")
        self.assertEqual(duplicate.status_code, 400, duplicate.data)
        self.assertEqual(Application.objects.filter(listing=listing).count(), 1)

        self.client.force_authenticate(self.workers[1])
        response = self.client.post("/api/v1/applications/", {"listing": listing.pk, "available_devices": ["webcam", "desktop"]}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        second_application_id = response.data["id"]
        listing.refresh_from_db()
        self.assertEqual(listing.status, WorkListing.Status.CLOSED)
        self.assertEqual(listing.close_reason, WorkListing.CloseReason.CAPACITY)
        self.assertEqual(listing.applications.count(), 2)

        self.client.force_authenticate(self.workers[2])
        response = self.client.get("/api/v1/listings/")
        self.assertFalse(any(item["id"] == listing.pk for item in response.data["results"]))
        response = self.client.post("/api/v1/applications/", {"listing": listing.pk, "available_devices": ["webcam", "laptop"]}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Application.objects.filter(listing=listing).count(), 2)

        self.client.force_authenticate(self.employer)
        response = self.client.patch(f"/api/v1/listings/{listing.pk}/", {"max_applicants": 3}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], WorkListing.Status.OPEN)
        self.assertEqual(response.data["remaining_applicant_slots"], 1)

        self.client.force_authenticate(self.workers[2])
        response = self.client.post("/api/v1/applications/", {"listing": listing.pk, "available_devices": ["webcam", "laptop"]}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        listing.refresh_from_db()
        self.assertEqual(listing.close_reason, WorkListing.CloseReason.CAPACITY)

        self.client.force_authenticate(self.employer)
        for application_id in (first_application_id, second_application_id):
            accepted = self.client.post(f"/api/v1/applications/{application_id}/decision/", {"decision": "accepted"}, format="json")
            self.assertEqual(accepted.status_code, 200, accepted.data)
        listing.refresh_from_db()
        self.assertEqual(listing.status, WorkListing.Status.CLOSED)
        self.assertEqual(listing.close_reason, WorkListing.CloseReason.HEADCOUNT)
        assignments = list(Assignment.objects.filter(listing=listing).order_by("pk"))
        self.assertEqual(len(assignments), 2)
        self.assertEqual(assignments[0].terms_snapshot["worker_devices"], ["webcam", "laptop"])
        self.assertEqual(assignments[0].terms_snapshot["device_requirements"]["alternatives"], [["desktop", "laptop"]])

        with patch("apps.finance.daraja.payment_mode", return_value="mock"):
            for assignment in assignments:
                result = begin_worker_payout(assignment)
                self.assertTrue(result[0], result[1])
        escrow.refresh_from_db()
        self.assertEqual(escrow.status, ListingEscrow.Status.PAID)
        self.assertEqual(escrow.platform_fee_minor, 25000)
        self.assertEqual(escrow.worker_amount_minor, 75000)
        self.assertEqual(Assignment.objects.filter(listing=listing, payment_status=Assignment.PaymentStatus.PAID).count(), 2)

    def test_capacity_must_cover_required_workers_and_alternative_groups_need_two_devices(self):
        self.client.force_authenticate(self.employer)
        response = self.client.post("/api/v1/listings/", {
            "organization": self.organization.id, "category": self.category.id,
            "title": "Invalid capacity", "description": "A task.", "payment_model": "fixed",
            "compensation_minor": 50000, "currency": "KES", "required_workers": 3,
            "max_applicants": 2, "device_requirements": {"mandatory": [], "alternatives": [["laptop"]], "optional": []},
        }, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        response = self.client.post("/api/v1/listings/", {
            "organization": self.organization.id, "category": self.category.id,
            "title": "Invalid alternative", "description": "A task.", "payment_model": "fixed",
            "compensation_minor": 50000, "currency": "KES", "required_workers": 1,
            "max_applicants": 3, "device_requirements": {"mandatory": [], "alternatives": [["laptop"]], "optional": []},
        }, format="json")
        self.assertEqual(response.status_code, 400, response.data)
