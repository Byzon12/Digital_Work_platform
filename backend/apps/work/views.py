from django.db import transaction
from django.db.models import Max, Q, Sum
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.accounts.notifications import notify_organization_managers, send_in_app_notification
from apps.marketplace.models import WorkListing
from apps.organizations.models import Membership
from apps.accounts.permissions import EmployerWritesOnly, IsEmployerAccount, WorkerWritesOnly
from apps.finance.models import ListingEscrow, PerformanceBonusPayment
from apps.finance.services import begin_worker_payout
from .terms import snapshot_listing_terms
from .models import Application, Assignment, AssignmentEvent, Submission, SubmissionReview, ReturnedWorkCase, ReturnedWorkEvent, TaskingActivityEvent, TaskingWorkspace
from .serializers import ApplicationSerializer, AssignmentEventSerializer, AssignmentSerializer, SubmissionSerializer, SubmissionReviewSerializer, ReturnedWorkCaseSerializer
from .quality import quality_score

def can_manage(user, assignment):
    return Membership.objects.filter(organization=assignment.listing.organization, user=user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists()

class ApplicationListCreateView(generics.ListCreateAPIView):
    serializer_class = ApplicationSerializer
    permission_classes = [permissions.IsAuthenticated, WorkerWritesOnly]
    def get_queryset(self):
        return Application.objects.filter(Q(worker=self.request.user) | Q(listing__organization__memberships__user=self.request.user, listing__organization__memberships__is_active=True, listing__organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER])).select_related("listing", "worker").distinct()
    def perform_create(self, serializer):
        with transaction.atomic():
            application = serializer.save(worker=self.request.user)
            notify_organization_managers(
                application.listing.organization,
                category="applications",
                title="New worker application",
                message=f"A worker applied for {application.listing.title}. Review the application in your employer workspace.",
                source_key=f"application-created:{application.pk}",
            )
            send_in_app_notification(
                application.worker,
                category="applications",
                title="Application submitted",
                message=f"Your application for {application.listing.title} was sent to the employer.",
                source_key=f"application-submitted:{application.pk}",
            )

class ApplicationDecisionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]
    @transaction.atomic
    def post(self, request, pk):
        try: app = Application.objects.select_for_update().select_related("listing__organization").get(pk=pk)
        except Application.DoesNotExist: return Response(status=status.HTTP_404_NOT_FOUND)
        if not Membership.objects.filter(organization=app.listing.organization, user=request.user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists():
            return Response({"detail": "Organization manager access required."}, status=403)
        if app.status != Application.Status.PENDING:
            return Response({"detail": "This application has already been decided."}, status=400)
        decision = request.data.get("decision")
        if decision not in [Application.Status.ACCEPTED, Application.Status.DECLINED]:
            return Response({"detail": "Decision must be accepted or declined."}, status=400)
        if decision == Application.Status.ACCEPTED:
            listing = WorkListing.objects.select_for_update().get(pk=app.listing_id)
            try:
                escrow = ListingEscrow.objects.select_for_update().get(listing=listing)
            except ListingEscrow.DoesNotExist:
                return Response({"detail": "This work has no funded escrow."}, status=400)
            if escrow.status != ListingEscrow.Status.HELD:
                return Response({"detail": "This work budget is not available for assignment.", "escrow_status": escrow.status}, status=400)
            assigned_count = Assignment.objects.filter(listing=listing).exclude(
                status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED]
            ).count()
            if assigned_count >= listing.required_workers:
                return Response({"detail": "The required worker headcount has already been reached."}, status=409)
            from apps.marketplace.device_requirements import device_eligibility
            eligibility = device_eligibility(listing.device_requirements, app.available_devices)
            if not eligibility["eligible"]:
                return Response({"detail": "This worker no longer meets the listing's device requirements."}, status=409)
        with transaction.atomic():
            app.status = decision
            app.save(update_fields=["status"])
            if decision == Application.Status.ACCEPTED:
                assignment, created = Assignment.objects.get_or_create(listing=app.listing, worker=app.worker, defaults={"assigned_by": request.user, "application": app, "payout_phone": app.payout_phone, "terms_snapshot": snapshot_listing_terms(app.listing, worker_devices=app.available_devices)})
                if created:
                    AssignmentEvent.objects.create(assignment=assignment, actor=request.user, to_status=assignment.status, note="Application accepted")
                assigned_count = Assignment.objects.filter(listing=app.listing).exclude(
                    status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED]
                ).count()
                if assigned_count >= app.listing.required_workers:
                    app.listing.status = WorkListing.Status.CLOSED
                    app.listing.close_reason = WorkListing.CloseReason.HEADCOUNT
                    app.listing.save(update_fields=["status", "close_reason", "updated_at"])
            send_in_app_notification(
                app.worker,
                category="applications",
                title="Application accepted" if decision == Application.Status.ACCEPTED else "Application update",
                message=(f"Your application for {app.listing.title} was accepted. Open My tasks to review the task consent."
                         if decision == Application.Status.ACCEPTED
                         else f"Your application for {app.listing.title} was not selected."),
                source_key=f"application-decision:{app.pk}:{decision}",
            )
        return Response(ApplicationSerializer(app).data)

class AssignmentListCreateView(generics.ListCreateAPIView):
    serializer_class = AssignmentSerializer
    permission_classes = [permissions.IsAuthenticated, EmployerWritesOnly]
    def get_queryset(self):
        return Assignment.objects.filter(Q(worker=self.request.user) | Q(listing__organization__memberships__user=self.request.user, listing__organization__memberships__is_active=True, listing__organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER])).select_related("listing", "worker", "assigned_by").prefetch_related("attendance").distinct()
    def perform_create(self, serializer):
        assignment = serializer.save(assigned_by=self.request.user)
        AssignmentEvent.objects.create(assignment=assignment, actor=self.request.user, to_status=assignment.status, note="Managed assignment created")
        assigned_count = Assignment.objects.filter(listing=assignment.listing).exclude(
            status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED]
        ).count()
        if assigned_count >= assignment.listing.required_workers:
            assignment.listing.status = WorkListing.Status.CLOSED
            assignment.listing.close_reason = WorkListing.CloseReason.HEADCOUNT
            assignment.listing.save(update_fields=["status", "close_reason", "updated_at"])

class SubmissionListCreateView(generics.ListCreateAPIView):
    serializer_class = SubmissionSerializer
    permission_classes = [permissions.IsAuthenticated, WorkerWritesOnly]
    def get_queryset(self):
        return Submission.objects.filter(Q(worker=self.request.user) | Q(assignment__listing__organization__memberships__user=self.request.user, assignment__listing__organization__memberships__is_active=True, assignment__listing__organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER])).select_related("assignment", "worker").distinct()
    def perform_create(self, serializer):
        assignment = serializer.validated_data["assignment"]
        with transaction.atomic():
            assignment = Assignment.objects.select_for_update().get(pk=assignment.pk, worker=self.request.user)
            if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION]:
                raise serializers.ValidationError({"assignment": "This assignment is no longer accepting a submission."})
            try:
                consented = assignment.tasking.consent_status == TaskingWorkspace.ConsentStatus.ACCEPTED
            except TaskingWorkspace.DoesNotExist:
                consented = False
            if assignment.listing.work_mode == "onsite":
                from .attendance import validate_completion
                validate_completion(assignment)
            elif not consented:
                raise serializers.ValidationError({"assignment": "Accept task consent before submitting work."})
            previous = assignment.status
            latest_revision = assignment.submissions.aggregate(value=Max("revision_number"))["value"] or 0
            submission = serializer.save(assignment=assignment, worker=self.request.user, revision_number=latest_revision + 1)
            assignment.status = Assignment.Status.SUBMITTED
            assignment.save(update_fields=["status", "updated_at"])
            state = TaskingWorkspace.objects.filter(assignment=assignment).first()
            if state:
                session_id = state.session_id
                state.tracking_state = TaskingWorkspace.TrackingState.STOPPED
                state.session_id = None
                state.last_heartbeat_at = None
                state.last_heartbeat_visible = False
                state.last_heartbeat_focused = False
                state.save(update_fields=["tracking_state", "session_id", "last_heartbeat_at", "last_heartbeat_visible", "last_heartbeat_focused", "updated_at"])
                from .tasking import release_tasking_lease
                release_tasking_lease(assignment.id, session_id)
                TaskingActivityEvent.objects.create(
                    assignment=assignment,
                    actor=self.request.user,
                    event_type="work_submitted",
                    details={"active_time_seconds": state.active_time_seconds},
                )
            AssignmentEvent.objects.create(assignment=assignment, actor=self.request.user, from_status=previous, to_status=assignment.status, note="Work submitted")
            notify_organization_managers(
                assignment.listing.organization,
                category="assignments",
                title="Work is ready for review",
                message=f"A worker submitted {assignment.listing.title}. Review the work in the Work Review Center.",
                source_key=f"submission:{submission.pk}",
            )

class AssignmentReviewView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]
    def post(self, request, pk):
        try: assignment = Assignment.objects.select_related("listing__organization", "worker").get(pk=pk)
        except Assignment.DoesNotExist: return Response(status=404)
        if not can_manage(request.user, assignment): return Response({"detail": "Organization manager access required."}, status=403)
        if assignment.status != Assignment.Status.SUBMITTED:
            latest_submission = assignment.submissions.first()
            if latest_submission and SubmissionReview.objects.filter(submission=latest_submission).exists():
                return Response({"detail": "This submission has already been reviewed."}, status=409)
            return Response({"detail": "Only submitted work can be reviewed."}, status=400)
        decision = request.data.get("decision")
        mapping = {"approve": (Assignment.Status.APPROVED, SubmissionReview.Decision.APPROVED), "revision": (Assignment.Status.REVISION, SubmissionReview.Decision.REVISION), "reject": (Assignment.Status.REJECTED, SubmissionReview.Decision.REJECTED)}
        if decision not in mapping: return Response({"detail": "Decision must be approve, revision, or reject."}, status=400)
        classification = request.data.get("classification")
        if classification not in SubmissionReview.Classification.values:
            return Response({"classification": "Choose a supported quality classification."}, status=400)
        try:
            score = quality_score(classification, request.data.get("quality_score"))
        except serializers.ValidationError as exc:
            return Response(exc.detail, status=400)
        feedback = str(request.data.get("feedback", "")).strip()
        if len(feedback) < 3 or len(feedback) > 4000:
            return Response({"feedback": "Provide review feedback between 3 and 4000 characters."}, status=400)
        submission_id = request.data.get("submission_id")
        if isinstance(submission_id, bool):
            return Response({"submission_id": "Choose a valid submission."}, status=400)
        try:
            submission_id = int(submission_id) if submission_id not in (None, "") else None
        except (TypeError, ValueError):
            return Response({"submission_id": "Choose a valid submission."}, status=400)
        try:
            submission = assignment.submissions.get(pk=submission_id) if submission_id else assignment.submissions.first()
        except Submission.DoesNotExist:
            submission = None
        if submission is None:
            return Response({"detail": "Choose a submission belonging to this assignment."}, status=400)
        bonus_minor = request.data.get("bonus_amount_minor", 0)
        if isinstance(bonus_minor, bool):
            return Response({"bonus_amount_minor": "Enter a whole-number bonus amount."}, status=400)
        try:
            bonus_minor = int(bonus_minor or 0)
        except (TypeError, ValueError):
            return Response({"bonus_amount_minor": "Enter a whole-number bonus amount."}, status=400)
        if bonus_minor < 0:
            return Response({"bonus_amount_minor": "Bonus amount cannot be negative."}, status=400)
        terms = assignment.terms_snapshot or {}
        bonus_cap = int(terms.get("performance_bonus_budget_minor", assignment.listing.performance_bonus_budget_minor) or 0)
        if bonus_minor and (decision != "approve" or classification != SubmissionReview.Classification.NO_ERRORS or score != 100):
            return Response({"bonus_amount_minor": "A performance bonus can only be offered for approved work classified with no errors (100%)."}, status=400)
        if bonus_minor > bonus_cap:
            return Response({"bonus_amount_minor": "The requested bonus exceeds the funded per-worker bonus reserve."}, status=400)

        with transaction.atomic():
            assignment = Assignment.objects.select_for_update().get(pk=pk)
            if assignment.status != Assignment.Status.SUBMITTED:
                return Response({"detail": "This submission has already been reviewed."}, status=409)
            latest_submission = assignment.submissions.first()
            if latest_submission is None or latest_submission.pk != submission.pk:
                return Response({"detail": "Only the latest submitted revision can receive a final review."}, status=409)
            if SubmissionReview.objects.filter(submission=submission).exists():
                return Response({"detail": "This submission already has an immutable review record."}, status=409)
            previous = assignment.status
            assignment.status = mapping[decision][0]
            if decision == "approve":
                assignment.payment_status = Assignment.PaymentStatus.PENDING
                assignment.save(update_fields=["status", "payment_status", "updated_at"])
            else:
                assignment.save(update_fields=["status", "updated_at"])
            review = SubmissionReview.objects.create(
                submission=submission, assignment=assignment, reviewer=request.user,
                classification=classification, quality_score=score,
                decision=mapping[decision][1], feedback=feedback,
            )
            AssignmentEvent.objects.create(
                assignment=assignment, actor=request.user, from_status=previous,
                to_status=assignment.status,
                note=f"Quality review: {classification} ({score}%). {decision}: {feedback}"[:4000],
            )
            send_in_app_notification(
                assignment.worker,
                category="assignments",
                title={"approve": "Work approved", "revision": "Revision requested", "reject": "Work rejected"}[decision],
                message=f"{assignment.listing.title}: {score}% ({classification.replace('_', ' ')}). {feedback}",
                source_key=f"submission-review:{submission.pk}",
            )
        if decision == "approve":
            payout_started, payout_message = begin_worker_payout(assignment)
            assignment.refresh_from_db()
            bonus_started = False
            bonus_message = ""
            if bonus_minor:
                from apps.finance.services import begin_performance_bonus_payment
                bonus_started, bonus_message = begin_performance_bonus_payment(review, bonus_minor)
                if bonus_started:
                    send_in_app_notification(
                        assignment.worker, category="payments", title="Performance bonus initiated",
                        message=f"A separate performance bonus for {assignment.listing.title} was initiated. {bonus_message}",
                        source_key=f"review-bonus:{review.pk}",
                    )
            return Response({
                "assignment": AssignmentSerializer(assignment, context={"request": request}).data,
                "review": SubmissionReviewSerializer(review, context={"request": request}).data,
                "payout_started": payout_started,
                "payout_message": payout_message,
                "bonus_started": bonus_started,
                "bonus_message": bonus_message,
                "split": {"worker_percent": 75, "platform_percent": 25},
            }, status=202)
        return Response({"assignment": AssignmentSerializer(assignment, context={"request": request}).data, "review": SubmissionReviewSerializer(review, context={"request": request}).data})


class ReturnedWorkListView(generics.ListAPIView):
    serializer_class = ReturnedWorkCaseSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = ReturnedWorkCase.objects.select_related("assignment__listing__organization", "assignment__worker").prefetch_related("events")
        if getattr(self.request.user, "account_type", None) == "worker":
            return qs.filter(assignment__worker=self.request.user)
        return qs.filter(
            assignment__listing__organization__memberships__user=self.request.user,
            assignment__listing__organization__memberships__is_active=True,
            assignment__listing__organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER],
        ).distinct()


class ReturnedWorkActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]

    @transaction.atomic
    def post(self, request, pk):
        try:
            case = ReturnedWorkCase.objects.select_for_update().get(pk=pk)
        except ReturnedWorkCase.DoesNotExist:
            return Response(status=404)
        assignment = Assignment.objects.select_for_update().get(pk=case.assignment_id)
        if not can_manage(request.user, assignment):
            return Response({"detail": "Organization manager access required."}, status=403)
        action = str(request.data.get("action", ""))
        note = str(request.data.get("message", request.data.get("note", ""))).strip()
        if action not in {"message", "resolve", "offer_back", "reassign", "escalate"}:
            return Response({"detail": "Choose message, resolve, offer_back, reassign, or escalate."}, status=400)
        if len(note) < 3 or len(note) > 4000:
            return Response({"message": "Provide a message between 3 and 4000 characters."}, status=400)
        if action == "message":
            case.employer_notes = (case.employer_notes + "\n" if case.employer_notes else "") + note
            case.save(update_fields=["employer_notes", "updated_at"])
            ReturnedWorkEvent.objects.create(case=case, actor=request.user, action="message", message=note)
            send_in_app_notification(
                assignment.worker, category="messages", title="Employer sent a return-case message",
                message=f"{assignment.listing.title}: {note}", source_key=f"return-message:{case.pk}:{case.events.latest('created_at').pk}",
            )
            return Response(ReturnedWorkCaseSerializer(case, context={"request": request}).data)
        if action == "offer_back":
            if assignment.status != Assignment.Status.RETURNED or case.status in [ReturnedWorkCase.Status.REASSIGNED, ReturnedWorkCase.Status.OFFERED]:
                return Response({"detail": "This assignment cannot be offered back in its current state."}, status=409)
            case.status = ReturnedWorkCase.Status.OFFERED
            case.employer_notes = note
            case.save(update_fields=["status", "employer_notes", "updated_at"])
            ReturnedWorkEvent.objects.create(case=case, actor=request.user, action="offer_back", message=note)
            send_in_app_notification(
                assignment.worker, category="assignments", title="Employer offered work back to you",
                message=f"{assignment.listing.title}: {note}", source_key=f"return-offer:{case.pk}",
            )
        elif action == "resolve":
            case.status = ReturnedWorkCase.Status.RESOLVED
            case.employer_notes = note
            case.save(update_fields=["status", "employer_notes", "updated_at"])
            ReturnedWorkEvent.objects.create(case=case, actor=request.user, action="resolved", message=note)
            send_in_app_notification(
                assignment.worker, category="assignments", title="Returned work case resolved",
                message=f"{assignment.listing.title}: {note}", source_key=f"return-resolved:{case.pk}:{case.updated_at.isoformat()}",
            )
        elif action == "escalate":
            case.status = ReturnedWorkCase.Status.ESCALATED
            case.employer_notes = note
            case.save(update_fields=["status", "employer_notes", "updated_at"])
            ReturnedWorkEvent.objects.create(case=case, actor=request.user, action="escalated", message=note)
            send_in_app_notification(
                assignment.worker, category="assignments", title="Returned work dispute escalated",
                message=f"{assignment.listing.title}: {note}", source_key=f"return-escalated:{case.pk}:{case.updated_at.isoformat()}",
            )
        elif action == "reassign":
            if assignment.status != Assignment.Status.RETURNED or case.status not in [ReturnedWorkCase.Status.UNRESOLVED, ReturnedWorkCase.Status.RESOLVED]:
                return Response({"detail": "This returned assignment is not available for reassignment."}, status=409)
            listing = WorkListing.objects.select_for_update().get(pk=assignment.listing_id)
            try:
                escrow = ListingEscrow.objects.select_for_update().get(listing=listing)
            except ListingEscrow.DoesNotExist:
                return Response({"detail": "This work has no funded escrow for reassignment."}, status=409)
            if escrow.status != ListingEscrow.Status.HELD:
                return Response({"detail": "The funded escrow is not available for reassignment."}, status=409)
            try:
                app = Application.objects.select_for_update().get(pk=request.data.get("application_id"), listing_id=assignment.listing_id, status=Application.Status.PENDING)
            except Application.DoesNotExist:
                return Response({"application_id": "Choose a pending application for this listing."}, status=400)
            if app.worker_id == assignment.worker_id:
                return Response({"application_id": "Choose a different worker to reassign this work."}, status=400)
            active_assignments = Assignment.objects.filter(listing_id=assignment.listing_id).exclude(status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED])
            assigned_count = active_assignments.count()
            if assigned_count >= assignment.listing.required_workers:
                return Response({"detail": "The required worker headcount is already assigned."}, status=409)
            from apps.marketplace.device_requirements import device_eligibility
            if not device_eligibility(assignment.listing.device_requirements, app.available_devices)["eligible"]:
                return Response({"application_id": "This applicant does not meet the device requirements."}, status=409)
            from apps.finance.models import PerformanceBonusPayment
            reserved_statuses = [Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.PAID, Assignment.PaymentStatus.REVIEW_REQUIRED]
            paid_or_pending = active_assignments.filter(payment_status__in=reserved_statuses).aggregate(total=Sum("payout_amount_minor"))["total"] or 0
            unreserved_active_count = active_assignments.exclude(payment_status__in=reserved_statuses).count()
            base_per_worker = int(listing.per_worker_budget_minor or listing.compensation_minor)
            bonus_per_worker = int(listing.performance_bonus_budget_minor or 0)
            unfilled_after_reassignment = max(0, listing.required_workers - assigned_count - 1)
            base_needed = paid_or_pending + (unreserved_active_count + 1 + unfilled_after_reassignment) * base_per_worker
            bonus_reserved_statuses = [PerformanceBonusPayment.Status.PENDING, PerformanceBonusPayment.Status.PAID, PerformanceBonusPayment.Status.REVIEW_REQUIRED]
            bonus_already_reserved = PerformanceBonusPayment.objects.filter(assignment__listing=listing, status__in=bonus_reserved_statuses).aggregate(total=Sum("gross_amount_minor"))["total"] or 0
            unawarded_existing = active_assignments.exclude(bonus_payment__status__in=bonus_reserved_statuses).count()
            bonus_needed = bonus_already_reserved + (unawarded_existing + 1 + unfilled_after_reassignment) * bonus_per_worker
            if base_needed + bonus_needed > escrow.amount_minor:
                return Response({"detail": "The funded escrow does not cover the reassigned worker and remaining work obligations."}, status=409)
            app.status = Application.Status.ACCEPTED
            app.save(update_fields=["status"])
            replacement = Assignment.objects.create(
                listing=assignment.listing, worker=app.worker, assigned_by=request.user,
                application=app, payout_phone=app.payout_phone,
                terms_snapshot=snapshot_listing_terms(assignment.listing, worker_devices=app.available_devices),
            )
            AssignmentEvent.objects.create(assignment=replacement, actor=request.user, to_status=replacement.status, note=f"Reassigned from returned assignment #{assignment.pk}")
            case.status = ReturnedWorkCase.Status.REASSIGNED
            case.employer_notes = note
            case.save(update_fields=["status", "employer_notes", "updated_at"])
            ReturnedWorkEvent.objects.create(case=case, actor=request.user, action="reassigned", message=f"{note}\nReplacement assignment: {replacement.pk}")
            send_in_app_notification(
                app.worker, category="assignments", title="Work reassigned to you",
                message=f"{listing.title}: {note}", source_key=f"return-reassignment:{replacement.pk}",
            )
            AssignmentEvent.objects.create(assignment=assignment, actor=request.user, from_status=assignment.status, to_status=assignment.status, note=f"Work reassigned to worker #{app.worker_id}: {note}"[:4000])
        return Response({"case": ReturnedWorkCaseSerializer(case, context={"request": request}).data, "assignment": AssignmentSerializer(assignment, context={"request": request}).data})


class ReturnedWorkRespondView(APIView):
    permission_classes = [permissions.IsAuthenticated, WorkerWritesOnly]

    @transaction.atomic
    def post(self, request, pk):
        try:
            case = ReturnedWorkCase.objects.select_for_update().select_related("assignment").get(pk=pk, assignment__worker=request.user)
        except ReturnedWorkCase.DoesNotExist:
            return Response(status=404)
        if case.status != ReturnedWorkCase.Status.OFFERED:
            return Response({"detail": "There is no active offer for this returned assignment."}, status=409)
        decision = request.data.get("decision")
        note = str(request.data.get("message", "")).strip()
        if decision not in {"accept", "decline"}:
            return Response({"decision": "Choose accept or decline."}, status=400)
        if len(note) > 2000:
            return Response({"message": "Messages must be 2000 characters or fewer."}, status=400)
        assignment = Assignment.objects.select_for_update().get(pk=case.assignment_id)
        state, _ = TaskingWorkspace.objects.get_or_create(assignment=assignment)
        if decision == "accept":
            assignment.status = Assignment.Status.ACTIVE
            assignment.save(update_fields=["status", "updated_at"])
            state.consent_status = TaskingWorkspace.ConsentStatus.PENDING
            state.consent_at = None
            state.return_reason = ""
            state.save(update_fields=["consent_status", "consent_at", "return_reason", "updated_at"])
            case.status = ReturnedWorkCase.Status.RESOLVED
            case.save(update_fields=["status", "updated_at"])
            ReturnedWorkEvent.objects.create(case=case, actor=request.user, action="worker_accepted", message=note or "Worker accepted the offered assignment.")
            notify_organization_managers(
                assignment.listing.organization, category="assignments", title="Worker accepted returned assignment",
                message=f"{assignment.listing.title}: the original worker accepted and must review task consent again.",
                source_key=f"return-worker-accepted:{case.pk}",
            )
            AssignmentEvent.objects.create(assignment=assignment, actor=request.user, from_status=Assignment.Status.RETURNED, to_status=assignment.status, note="Worker accepted employer's offer to resume; task consent is required again.")
        else:
            case.status = ReturnedWorkCase.Status.UNRESOLVED
            case.save(update_fields=["status", "updated_at"])
            ReturnedWorkEvent.objects.create(case=case, actor=request.user, action="worker_declined", message=note or "Worker declined the offered assignment.")
            notify_organization_managers(
                assignment.listing.organization, category="assignments", title="Worker declined returned assignment",
                message=f"{assignment.listing.title}: the original worker declined the offer.",
                source_key=f"return-worker-declined:{case.pk}",
            )
        return Response({"case": ReturnedWorkCaseSerializer(case, context={"request": request}).data, "assignment_status": assignment.status})


class WorkerPerformanceView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, worker_id=None):
        User = request.user.__class__
        if worker_id is None:
            target = request.user
            if getattr(target, "account_type", None) != "worker":
                return Response({"detail": "A worker account is required."}, status=403)
        else:
            try:
                target = User.objects.get(pk=worker_id, account_type="worker")
            except User.DoesNotExist:
                return Response(status=404)
            if not Assignment.objects.filter(worker=target, listing__organization__memberships__user=request.user,
                    listing__organization__memberships__is_active=True,
                    listing__organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists():
                return Response({"detail": "Worker performance is only visible to their active employer organization."}, status=403)
        reviews = list(SubmissionReview.objects.filter(assignment__worker=target).select_related("assignment").order_by("assignment_id", "-created_at", "-pk"))
        final_by_assignment = {}
        for review in reviews:
            if review.decision in [SubmissionReview.Decision.APPROVED, SubmissionReview.Decision.REJECTED]:
                final_by_assignment.setdefault(review.assignment_id, review)
        final_reviews = list(final_by_assignment.values())
        finalized_count = len(final_reviews)
        bonuses = PerformanceBonusPayment.objects.filter(assignment__worker=target, status=PerformanceBonusPayment.Status.PAID)
        revision_count = sum(1 for item in reviews if item.decision == SubmissionReview.Decision.REVISION)
        rejection_count = sum(1 for item in final_reviews if item.decision == SubmissionReview.Decision.REJECTED)
        return Response({
            "worker": target.pk,
            "quality_rating": round(sum(item.quality_score for item in final_reviews) / finalized_count, 2) if finalized_count else None,
            "reviewed_tasks": finalized_count,
            "revision_count": revision_count,
            "revision_rate": round(revision_count / len(reviews) * 100, 2) if reviews else 0,
            "rejection_count": rejection_count,
            "rejection_rate": round(rejection_count / finalized_count * 100, 2) if finalized_count else 0,
            "bonuses_earned_minor": sum(bonuses.values_list("worker_amount_minor", flat=True)),
            "bonus_count": bonuses.count(),
        })

class AssignmentPaymentView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]
    def post(self, request, pk):
        return Response({"detail": "Manual payment recording is disabled. Payment status is set only by a verified M-Pesa callback."}, status=status.HTTP_410_GONE)

class AssignmentHistoryView(generics.ListAPIView):
    serializer_class = AssignmentEventSerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_queryset(self):
        qs = AssignmentEvent.objects.filter(assignment_id=self.kwargs["pk"]).filter(Q(assignment__worker=self.request.user) | Q(assignment__listing__organization__memberships__user=self.request.user, assignment__listing__organization__memberships__is_active=True))
        return qs.select_related("actor", "assignment")

