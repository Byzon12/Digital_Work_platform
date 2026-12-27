from django.db import transaction
from django.db.models import Q
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.marketplace.models import WorkListing
from apps.organizations.models import Membership
from apps.accounts.permissions import EmployerWritesOnly, IsEmployerAccount, WorkerWritesOnly
from apps.finance.models import ListingEscrow
from apps.finance.services import begin_worker_payout
from .models import Application, Assignment, AssignmentEvent, Submission, TaskingActivityEvent, TaskingWorkspace
from .serializers import ApplicationSerializer, AssignmentEventSerializer, AssignmentSerializer, SubmissionSerializer

def can_manage(user, assignment):
    return Membership.objects.filter(organization=assignment.listing.organization, user=user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists()

class ApplicationListCreateView(generics.ListCreateAPIView):
    serializer_class = ApplicationSerializer
    permission_classes = [permissions.IsAuthenticated, WorkerWritesOnly]
    def get_queryset(self):
        return Application.objects.filter(Q(worker=self.request.user) | Q(listing__organization__memberships__user=self.request.user, listing__organization__memberships__is_active=True, listing__organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER])).select_related("listing", "worker").distinct()
    def perform_create(self, serializer):
        serializer.save(worker=self.request.user)

class ApplicationDecisionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]
    def post(self, request, pk):
        try: app = Application.objects.select_related("listing").get(pk=pk)
        except Application.DoesNotExist: return Response(status=status.HTTP_404_NOT_FOUND)
        if not Membership.objects.filter(organization=app.listing.organization, user=request.user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists():
            return Response({"detail": "Organization manager access required."}, status=403)
        if app.status != Application.Status.PENDING:
            return Response({"detail": "This application has already been decided."}, status=400)
        decision = request.data.get("decision")
        if decision not in [Application.Status.ACCEPTED, Application.Status.DECLINED]:
            return Response({"detail": "Decision must be accepted or declined."}, status=400)
        if decision == Application.Status.ACCEPTED:
            try:
                escrow = app.listing.escrow
            except ListingEscrow.DoesNotExist:
                return Response({"detail": "This work has no funded escrow."}, status=400)
            if escrow.status != ListingEscrow.Status.HELD:
                return Response({"detail": "This work budget is not available for assignment.", "escrow_status": escrow.status}, status=400)
            if Assignment.objects.filter(listing=app.listing).exists():
                return Response({"detail": "The funded work budget is already assigned to a worker."}, status=409)
        with transaction.atomic():
            app.status = decision
            app.save(update_fields=["status"])
            if decision == Application.Status.ACCEPTED:
                assignment, created = Assignment.objects.get_or_create(listing=app.listing, worker=app.worker, defaults={"assigned_by": request.user, "application": app, "payout_phone": app.payout_phone})
                if created:
                    AssignmentEvent.objects.create(assignment=assignment, actor=request.user, to_status=assignment.status, note="Application accepted")
                app.listing.status = WorkListing.Status.CLOSED
                app.listing.save(update_fields=["status", "updated_at"])
        return Response(ApplicationSerializer(app).data)

class AssignmentListCreateView(generics.ListCreateAPIView):
    serializer_class = AssignmentSerializer
    permission_classes = [permissions.IsAuthenticated, EmployerWritesOnly]
    def get_queryset(self):
        return Assignment.objects.filter(Q(worker=self.request.user) | Q(listing__organization__memberships__user=self.request.user, listing__organization__memberships__is_active=True)).select_related("listing", "worker", "assigned_by").distinct()
    def perform_create(self, serializer):
        assignment = serializer.save(assigned_by=self.request.user)
        AssignmentEvent.objects.create(assignment=assignment, actor=self.request.user, to_status=assignment.status, note="Managed assignment created")
        assignment.listing.status = WorkListing.Status.CLOSED
        assignment.listing.save(update_fields=["status", "updated_at"])

class SubmissionListCreateView(generics.ListCreateAPIView):
    serializer_class = SubmissionSerializer
    permission_classes = [permissions.IsAuthenticated, WorkerWritesOnly]
    def get_queryset(self):
        return Submission.objects.filter(Q(worker=self.request.user) | Q(assignment__listing__organization__memberships__user=self.request.user, assignment__listing__organization__memberships__is_active=True, assignment__listing__organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER])).select_related("assignment", "worker").distinct()
    def perform_create(self, serializer):
        assignment = serializer.validated_data["assignment"]
        previous = assignment.status
        with transaction.atomic():
            submission = serializer.save(worker=self.request.user, revision_number=assignment.submissions.count() + 1)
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

class AssignmentReviewView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]
    def post(self, request, pk):
        try: assignment = Assignment.objects.select_related("listing").get(pk=pk)
        except Assignment.DoesNotExist: return Response(status=404)
        if not can_manage(request.user, assignment): return Response({"detail": "Organization manager access required."}, status=403)
        if assignment.status != Assignment.Status.SUBMITTED: return Response({"detail": "Only submitted work can be reviewed."}, status=400)
        decision = request.data.get("decision")
        mapping = {"approve": Assignment.Status.APPROVED, "revision": Assignment.Status.REVISION, "dispute": Assignment.Status.DISPUTED}
        if decision not in mapping: return Response({"detail": "Decision must be approve, revision, or dispute."}, status=400)
        previous = assignment.status
        assignment.status = mapping[decision]
        update_fields = ["status", "updated_at"]
        if decision == "approve":
            assignment.payment_status = Assignment.PaymentStatus.PENDING
            update_fields.append("payment_status")
        assignment.save(update_fields=update_fields)
        AssignmentEvent.objects.create(assignment=assignment, actor=request.user, from_status=previous, to_status=assignment.status, note=str(request.data.get("note", ""))[:2000])
        if decision == "approve":
            payout_started, payout_message = begin_worker_payout(assignment)
            assignment.refresh_from_db()
            return Response({
                "assignment": AssignmentSerializer(assignment, context={"request": request}).data,
                "payout_started": payout_started,
                "payout_message": payout_message,
                "split": {"worker_percent": 75, "platform_percent": 25},
            }, status=202)
        return Response(AssignmentSerializer(assignment, context={"request": request}).data)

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

