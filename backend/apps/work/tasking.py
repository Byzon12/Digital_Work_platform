import json
import math
import os
import uuid
from pathlib import Path

import redis
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.accounts.notifications import notify_organization_managers

from apps.accounts.permissions import IsEmployerAccount, IsWorkerAccount
from apps.marketplace.models import WorkListing
from apps.finance.models import ListingEscrow
from apps.organizations.models import Membership
from .models import Assignment, AssignmentEvent, ReturnedWorkCase, ReturnedWorkEvent, TaskingActivityEvent, TaskingAttachment, TaskingWorkspace
from .serializers import AssignmentSerializer, SubmissionSerializer, TaskingActivityEventSerializer, TaskingAttachmentSerializer
from .terms import snapshot_listing_terms

MAX_HEARTBEAT_GAP_SECONDS = 30
SESSION_STALE_SECONDS = 45
MAX_DRAFT_BYTES = 1_000_000
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".csv", ".docx", ".jpeg", ".jpg", ".json", ".mp3", ".mp4", ".pdf",
    ".png", ".txt", ".wav", ".webp", ".xlsx",
}


def lease_key(assignment_id):
    return f"dwp:tasking:assignment:{assignment_id}:active-session"


def claim_tasking_lease(assignment_id, session_id):
    try:
        client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_connect_timeout=2, socket_timeout=2)
        return bool(client.set(lease_key(assignment_id), str(session_id), nx=True, ex=SESSION_STALE_SECONDS))
    except redis.RedisError:
        return None


def refresh_tasking_lease(assignment_id, session_id):
    try:
        client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_connect_timeout=2, socket_timeout=2)
        script = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('expire', KEYS[1], ARGV[2]) else return 0 end"
        return bool(client.eval(script, 1, lease_key(assignment_id), str(session_id), SESSION_STALE_SECONDS))
    except redis.RedisError:
        return None


def release_tasking_lease(assignment_id, session_id):
    if not session_id:
        return True
    try:
        client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_connect_timeout=2, socket_timeout=2)
        script = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"
        return bool(client.eval(script, 1, lease_key(assignment_id), str(session_id)))
    except redis.RedisError:
        return None


def worker_assignment(request, pk, *, lock=False):
    query = Assignment.objects.filter(worker=request.user).exclude(listing__work_mode="onsite").select_related(
        "listing__organization", "listing__category", "worker"
    )
    if lock:
        query = query.select_for_update()
    return get_object_or_404(query, pk=pk)


def tasking_state(assignment):
    state, _ = TaskingWorkspace.objects.get_or_create(assignment=assignment)
    return state


def activity(assignment, actor, event_type, details=None):
    return TaskingActivityEvent.objects.create(
        assignment=assignment, actor=actor, event_type=event_type, details=details or {}
    )


def qualifying_seconds(state, now, *, meaningful, active_seconds):
    if not (state.last_heartbeat_at and state.last_heartbeat_visible and state.last_heartbeat_focused and meaningful):
        return 0
    elapsed = (now - state.last_heartbeat_at).total_seconds()
    if not 0 < elapsed <= MAX_HEARTBEAT_GAP_SECONDS:
        return 0
    try:
        reported_active = float(active_seconds)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(reported_active):
        return 0
    reported_active = max(0, min(reported_active, MAX_HEARTBEAT_GAP_SECONDS))
    return min(round(elapsed), round(reported_active))


def can_manage_assignment(user, assignment):
    return Membership.objects.filter(
        organization=assignment.listing.organization,
        user=user,
        is_active=True,
        role__in=[Membership.Role.OWNER, Membership.Role.MANAGER],
    ).exists()


def reopen_listing_if_worker_slot_available(assignment):
    listing = WorkListing.objects.select_for_update().get(pk=assignment.listing_id)
    if listing.status != WorkListing.Status.CLOSED or listing.close_reason != WorkListing.CloseReason.HEADCOUNT:
        return False
    active_assignments = Assignment.objects.filter(listing=listing).exclude(
        status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED]
    ).count()
    capacity_available = listing.max_applicants is None or listing.applications.count() < listing.max_applicants
    if active_assignments >= listing.required_workers or not capacity_available:
        return False
    try:
        funded = listing.escrow.status == ListingEscrow.Status.HELD
    except ListingEscrow.DoesNotExist:
        funded = False
    if not funded:
        return False
    listing.status = WorkListing.Status.OPEN
    listing.close_reason = ""
    listing.save(update_fields=["status", "close_reason", "updated_at"])
    return True


def record_return_case(assignment, actor, reason):
    case, created = ReturnedWorkCase.objects.get_or_create(
        assignment=assignment,
        defaults={"reason": reason, "status": ReturnedWorkCase.Status.UNRESOLVED},
    )
    if not created:
        case.reason = reason
        case.status = ReturnedWorkCase.Status.UNRESOLVED
        case.save(update_fields=["reason", "status", "updated_at"])
    event = ReturnedWorkEvent.objects.create(case=case, actor=actor, action="returned", message=reason)
    notify_organization_managers(
        assignment.listing.organization,
        category="assignments",
        title="Worker returned an assignment",
        message=f"{assignment.listing.title}: {reason}",
        source_key=f"returned-work-event:{event.pk}",
    )
    return case


class AssignmentTaskingView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsWorkerAccount]

    def get(self, request, pk):
        assignment = worker_assignment(request, pk)
        state = tasking_state(assignment)
        latest_submission = assignment.submissions.select_related("worker").first()
        terms = assignment.terms_snapshot or {}
        return Response({
            "assignment": AssignmentSerializer(assignment, context={"request": request}).data,
            "listing": {
                "id": assignment.listing_id,
                "title": terms.get("title", assignment.listing.title),
                "description": terms.get("description", assignment.listing.description),
                "requirements": terms.get("requirements", assignment.listing.requirements),
                "task_guidelines": terms.get("task_guidelines", assignment.listing.task_guidelines),
                "category": terms.get("category", assignment.listing.category.name),
                "category_slug": terms.get("category_slug", assignment.listing.category.slug),
                "organization": terms.get("organization_name", assignment.listing.organization.name),
                "compensation_minor": terms.get("funded_budget_minor", assignment.listing.compensation_minor),
                "currency": assignment.listing.currency,
                "deadline": terms.get("deadline", assignment.listing.deadline),
                "work_mode": terms.get("work_mode", assignment.listing.work_mode),
                "payment_model": terms.get("payment_model", assignment.listing.payment_model),
                "hourly_rate_minor": terms.get("hourly_rate_minor", assignment.listing.hourly_rate_minor),
                "estimated_duration_hours": terms.get("estimated_duration_hours", str(assignment.listing.estimated_duration_hours or "")),
                "max_payable_hours": terms.get("max_payable_hours", str(assignment.listing.max_payable_hours or "")),
                "tracking_method": terms.get("tracking_method", assignment.listing.tracking_method),
                "allow_copy": terms.get("allow_copy", assignment.listing.allow_copy),
                "allow_paste": terms.get("allow_paste", assignment.listing.allow_paste),
                "required_workers": terms.get("required_workers", assignment.listing.required_workers),
                "device_requirements": terms.get("device_requirements", assignment.listing.device_requirements),
                "worker_devices": terms.get("worker_devices", assignment.application.available_devices if assignment.application_id else []),
                "terms_snapshot": terms,
            },
            "workspace": {
                "consent_status": state.consent_status,
                "consent_version": state.consent_version,
                "consent_at": state.consent_at,
                "draft": state.draft,
                "active_time_seconds": state.active_time_seconds,
                "tracking_state": state.tracking_state,
                "session_id": str(state.session_id) if state.session_id else None,
                "return_reason": state.return_reason,
                "returned_at": state.returned_at,
                "attachments": TaskingAttachmentSerializer(
                    assignment.tasking_attachments.filter(uploaded_by=request.user).order_by("created_at"),
                    many=True,
                    context={"request": request},
                ).data,
            },
            "latest_submission": SubmissionSerializer(latest_submission, context={"request": request}).data if latest_submission else None,
            "activity": TaskingActivityEventSerializer(
                assignment.tasking_events.all(), many=True, context={"request": request}
            ).data,
        })


class TaskingConsentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsWorkerAccount]

    @transaction.atomic
    def post(self, request, pk):
        assignment = worker_assignment(request, pk, lock=True)
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION]:
            return Response({"detail": "This assignment is no longer available for tasking."}, status=400)
        state = tasking_state(assignment)
        if state.consent_status != TaskingWorkspace.ConsentStatus.PENDING:
            return Response({"detail": "Task consent has already been recorded."}, status=409)
        decision = request.data.get("decision")
        if decision == "accept":
            if not assignment.terms_snapshot:
                worker_devices = assignment.application.available_devices if assignment.application_id else []
                assignment.terms_snapshot = snapshot_listing_terms(assignment.listing, worker_devices=worker_devices)
                assignment.save(update_fields=["terms_snapshot", "updated_at"])
            from apps.marketplace.device_requirements import device_eligibility
            eligibility = device_eligibility(
                assignment.terms_snapshot.get("device_requirements", {}),
                assignment.terms_snapshot.get("worker_devices", []),
            )
            if not eligibility["eligible"]:
                return Response({"detail": "This assignment's device requirements are not met. Contact the employer before starting work."}, status=403)
            state.consent_status = TaskingWorkspace.ConsentStatus.ACCEPTED
            state.consent_at = timezone.now()
            state.save(update_fields=["consent_status", "consent_at", "updated_at"])
            activity(assignment, request.user, "consent_accepted", {"terms_version": state.consent_version})
            return Response({"consent_status": state.consent_status, "consent_at": state.consent_at})
        if decision != "decline":
            return Response({"detail": "Decision must be accept or decline."}, status=400)
        reason = str(request.data.get("reason", "")).strip()
        if len(reason) < 3 or len(reason) > 2000:
            return Response({"detail": "Give a reason of between 3 and 2000 characters."}, status=400)
        previous = assignment.status
        previous_session_id = state.session_id
        state.consent_status = TaskingWorkspace.ConsentStatus.DECLINED
        state.return_reason = reason
        state.returned_at = timezone.now()
        state.tracking_state = TaskingWorkspace.TrackingState.STOPPED
        state.session_id = None
        state.last_heartbeat_at = None
        state.save(update_fields=["consent_status", "return_reason", "returned_at", "tracking_state", "session_id", "last_heartbeat_at", "updated_at"])
        release_tasking_lease(assignment.id, previous_session_id)
        assignment.status = Assignment.Status.RETURNED
        assignment.save(update_fields=["status", "updated_at"])
        record_return_case(assignment, request.user, reason)
        reopen_listing_if_worker_slot_available(assignment)
        AssignmentEvent.objects.create(assignment=assignment, actor=request.user, from_status=previous, to_status=assignment.status, note=f"Worker declined task consent: {reason}")
        activity(assignment, request.user, "consent_declined", {"reason": reason})
        return Response({"consent_status": state.consent_status, "assignment_status": assignment.status})


class TaskingDraftView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsWorkerAccount]

    def patch(self, request, pk):
        assignment = worker_assignment(request, pk)
        state = tasking_state(assignment)
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION] or state.consent_status != TaskingWorkspace.ConsentStatus.ACCEPTED:
            return Response({"detail": "Accept the task consent before saving a task draft."}, status=403)
        draft = request.data.get("draft")
        if not isinstance(draft, dict):
            return Response({"detail": "Draft must be an object."}, status=400)
        try:
            if len(json.dumps(draft, ensure_ascii=False).encode("utf-8")) > MAX_DRAFT_BYTES:
                return Response({"detail": "Task drafts must be smaller than 1 MB."}, status=413)
        except (TypeError, ValueError):
            return Response({"detail": "Draft contains unsupported values."}, status=400)
        state.draft = draft
        state.save(update_fields=["draft", "updated_at"])
        return Response({"saved": True, "updated_at": state.updated_at})


class TaskingSessionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsWorkerAccount]

    @transaction.atomic
    def post(self, request, pk):
        assignment = worker_assignment(request, pk, lock=True)
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION]:
            return Response({"detail": "Only active or revision assignments can be tracked."}, status=400)
        state = tasking_state(assignment)
        if state.consent_status != TaskingWorkspace.ConsentStatus.ACCEPTED:
            return Response({"detail": "Accept the task consent before opening the workspace."}, status=403)
        action = request.data.get("action")
        now = timezone.now()
        supplied_session = str(request.data.get("session_id", ""))

        if action in ["start", "resume"]:
            if state.tracking_state == TaskingWorkspace.TrackingState.RUNNING and state.last_heartbeat_at:
                age = (now - state.last_heartbeat_at).total_seconds()
                if supplied_session == str(state.session_id) and age <= SESSION_STALE_SECONDS:
                    lease = refresh_tasking_lease(assignment.id, state.session_id)
                    if lease is None:
                        return Response({"detail": "Task time tracking is temporarily unavailable."}, status=503)
                    if not lease:
                        return Response({"detail": "This tasking session expired. Resume the task to continue."}, status=409)
                    return Response(self._state(state))
                if age <= SESSION_STALE_SECONDS:
                    return Response({"detail": "This assignment already has an active tasking session in another tab or device."}, status=409)
            next_session = uuid.uuid4()
            lease = claim_tasking_lease(assignment.id, next_session)
            if lease is None:
                return Response({"detail": "Task time tracking is temporarily unavailable."}, status=503)
            if not lease:
                return Response({"detail": "This assignment already has a tasking session lease. Try again after it expires."}, status=409)
            state.tracking_state = TaskingWorkspace.TrackingState.RUNNING
            state.session_id = next_session
            state.last_heartbeat_at = now
            state.last_heartbeat_visible = request.data.get("page_visible") is True
            state.last_heartbeat_focused = request.data.get("page_focused") is True
            state.save(update_fields=["tracking_state", "session_id", "last_heartbeat_at", "last_heartbeat_visible", "last_heartbeat_focused", "updated_at"])
            activity(assignment, request.user, "session_resumed" if action == "resume" else "session_started")
            return Response(self._state(state))

        if supplied_session != str(state.session_id) or state.tracking_state != TaskingWorkspace.TrackingState.RUNNING:
            return Response({"detail": "The tasking session is no longer active. Resume the task to continue."}, status=409)
        lease = refresh_tasking_lease(assignment.id, supplied_session)
        if lease is None:
            return Response({"detail": "Task time tracking is temporarily unavailable."}, status=503)
        if not lease:
            return Response({"detail": "This tasking session expired. Resume the task to continue."}, status=409)
        if action == "pause":
            release_tasking_lease(assignment.id, supplied_session)
            state.active_time_seconds += qualifying_seconds(
                state,
                now,
                meaningful=request.data.get("meaningful_activity") is True,
                active_seconds=request.data.get("active_seconds", 0),
            )
            state.tracking_state = TaskingWorkspace.TrackingState.PAUSED
            state.session_id = None
            state.last_heartbeat_at = None
            state.last_heartbeat_visible = False
            state.last_heartbeat_focused = False
            state.save(update_fields=["tracking_state", "session_id", "last_heartbeat_at", "last_heartbeat_visible", "last_heartbeat_focused", "updated_at"])
            activity(assignment, request.user, "session_paused", {"active_time_seconds": state.active_time_seconds})
            return Response(self._state(state))
        if action != "heartbeat":
            return Response({"detail": "Action must be start, resume, heartbeat, or pause."}, status=400)
        page_visible = request.data.get("page_visible") is True
        page_focused = request.data.get("page_focused") is True
        meaningful = request.data.get("meaningful_activity") is True
        state.active_time_seconds += qualifying_seconds(
            state,
            now,
            meaningful=meaningful,
            active_seconds=request.data.get("active_seconds", 0),
        )
        state.last_heartbeat_at = now
        state.last_heartbeat_visible = page_visible
        state.last_heartbeat_focused = page_focused
        state.save(update_fields=["active_time_seconds", "last_heartbeat_at", "last_heartbeat_visible", "last_heartbeat_focused", "updated_at"])
        return Response(self._state(state))

    @staticmethod
    def _state(state):
        return {
            "tracking_state": state.tracking_state,
            "active_time_seconds": state.active_time_seconds,
            "session_id": str(state.session_id) if state.session_id else None,
        }


class TaskingReturnView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsWorkerAccount]

    @transaction.atomic
    def post(self, request, pk):
        assignment = worker_assignment(request, pk, lock=True)
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION]:
            return Response({"detail": "Only active or revision assignments can be returned."}, status=400)
        state = tasking_state(assignment)
        if state.consent_status != TaskingWorkspace.ConsentStatus.ACCEPTED:
            return Response({"detail": "Accept task consent before returning this assignment."}, status=403)
        reason = str(request.data.get("reason", "")).strip()
        if len(reason) < 3 or len(reason) > 2000:
            return Response({"detail": "Give a reason of between 3 and 2000 characters."}, status=400)
        previous = assignment.status
        previous_session_id = state.session_id
        state.return_reason = reason
        state.returned_at = timezone.now()
        state.tracking_state = TaskingWorkspace.TrackingState.STOPPED
        state.session_id = None
        state.last_heartbeat_at = None
        state.last_heartbeat_visible = False
        state.last_heartbeat_focused = False
        state.save(update_fields=["return_reason", "returned_at", "tracking_state", "session_id", "last_heartbeat_at", "last_heartbeat_visible", "last_heartbeat_focused", "updated_at"])
        release_tasking_lease(assignment.id, previous_session_id)
        assignment.status = Assignment.Status.RETURNED
        assignment.save(update_fields=["status", "updated_at"])
        record_return_case(assignment, request.user, reason)
        reopen_listing_if_worker_slot_available(assignment)
        AssignmentEvent.objects.create(assignment=assignment, actor=request.user, from_status=previous, to_status=assignment.status, note=f"Worker returned assignment: {reason}")
        activity(assignment, request.user, "assignment_returned", {"reason": reason, "active_time_seconds": state.active_time_seconds})
        return Response({"status": assignment.status, "return_reason": reason, "active_time_seconds": state.active_time_seconds})


class TaskingAttachmentUploadView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsWorkerAccount]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        assignment = worker_assignment(request, pk)
        state = tasking_state(assignment)
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION] or state.consent_status != TaskingWorkspace.ConsentStatus.ACCEPTED:
            return Response({"detail": "Accept the task consent before uploading files."}, status=403)
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "Choose a file to upload."}, status=400)
        if upload.size > MAX_ATTACHMENT_BYTES:
            return Response({"detail": "Task files must be 25 MB or smaller."}, status=413)
        safe_name = Path(upload.name.replace("\\", "/")).name[:255]
        if Path(safe_name).suffix.lower() not in ALLOWED_ATTACHMENT_EXTENSIONS:
            return Response({"detail": "This file type is not supported for task attachments."}, status=415)
        attachment = TaskingAttachment.objects.create(
            assignment=assignment,
            uploaded_by=request.user,
            file=upload,
            file_name=safe_name,
            content_type=(upload.content_type or "")[:120],
            size_bytes=upload.size,
        )
        return Response(TaskingAttachmentSerializer(attachment, context={"request": request}).data, status=201)


class TaskingAttachmentDownloadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        attachment = get_object_or_404(
            TaskingAttachment.objects.select_related("assignment__listing__organization"), pk=pk
        )
        assignment = attachment.assignment
        worker_access = assignment.worker_id == request.user.id and getattr(request.user, "account_type", None) == "worker"
        employer_access = getattr(request.user, "account_type", None) == "employer" and can_manage_assignment(request.user, assignment)
        if not worker_access and not employer_access:
            return Response({"detail": "This task file is not available to your account."}, status=404)
        if not attachment.file:
            return Response({"detail": "The task file is unavailable."}, status=404)
        response = FileResponse(
            attachment.file.open("rb"),
            as_attachment=True,
            filename=attachment.file_name,
            content_type=attachment.content_type or "application/octet-stream",
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response
