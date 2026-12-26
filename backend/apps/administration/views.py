from datetime import timedelta
import os
import shutil
import time

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection, transaction
from django.db.models import Avg, Count, F, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.finance.models import LedgerEntry, LedgerTransaction
from apps.finance.models import ListingEscrow
from apps.finance import daraja
from apps.finance.services import begin_refund, ensure_mock_funding
from apps.marketplace.models import WorkListing
from apps.organizations.models import Organization
from apps.work.models import Application, Assignment
from .models import AdminAuditEvent, AdminAuthAttempt, ClientTelemetryEvent, ClientTelemetrySession
from .permissions import ALL_ADMIN_ROLES, ROLE_GROUPS, IsPlatformAdmin, IsStaffAccount, IsSuperAdmin
from .serializers import AdminAuditEventSerializer, ClientTelemetryReportSerializer
from .totp import verify_code


def audit(request, action, target_type, target_id="", reason="", details=None):
    return AdminAuditEvent.objects.create(actor=request.user, action=action, target_type=target_type,
                                          target_id=str(target_id), reason=reason, details=details or {})


def client_telemetry_snapshot(now=None):
    now = now or timezone.now()
    day_ago = now - timedelta(hours=24)
    active_since = now - timedelta(minutes=3)
    recent_sessions = ClientTelemetrySession.objects.filter(last_seen_at__gte=day_ago)
    active_sessions = recent_sessions.filter(last_seen_at__gte=active_since)
    groups = list(recent_sessions.values("platform", "account_type", "app_version").annotate(
        sessions_seen_24h=Count("session_id"),
        active_sessions=Count("session_id", filter=Q(last_seen_at__gte=active_since)),
        average_api_latency_ms=Avg("api_latency_ms"),
        average_uptime_seconds=Avg("uptime_seconds"),
        last_seen_at=Max("last_seen_at"),
    ).order_by("platform", "account_type", "app_version"))
    for group in groups:
        for metric in ("average_api_latency_ms", "average_uptime_seconds"):
            if group[metric] is not None:
                group[metric] = round(group[metric])
    events = ClientTelemetryEvent.objects.filter(created_at__gte=day_ago)
    recent_events = list(events.values("id", "platform", "account_type", "app_version", "event_type", "error_type", "created_at")[:12])
    active_count = active_sessions.count()
    status_value = "connected" if active_count else ("stale" if recent_sessions.exists() else "not_reporting")
    return {
        "status": status_value,
        "active_sessions": active_count,
        "sessions_seen_24h": recent_sessions.count(),
        "crash_reports_24h": events.filter(event_type=ClientTelemetryEvent.EventType.CRASH).count(),
        "errors_24h": events.filter(event_type=ClientTelemetryEvent.EventType.ERROR).count(),
        "clients": groups,
        "recent_events": recent_events,
    }


class ClientTelemetryView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "client_telemetry"

    def post(self, request):
        if request.user.account_type not in {"worker", "employer"}:
            return Response({"detail": "Client telemetry is only available to worker and employer accounts."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ClientTelemetryReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = serializer.validated_data
        now = timezone.now()
        uptime = report["uptime_seconds"]
        session, created = ClientTelemetrySession.objects.get_or_create(
            session_id=report["session_id"],
            defaults={
                "platform": report["platform"],
                "account_type": request.user.account_type,
                "app_version": report["app_version"],
                "started_at": now - timedelta(seconds=uptime),
                "last_seen_at": now,
                "uptime_seconds": uptime,
                "api_latency_ms": report.get("api_latency_ms"),
            },
        )
        if not created:
            session.platform = report["platform"]
            session.account_type = request.user.account_type
            session.app_version = report["app_version"]
            session.last_seen_at = now
            session.uptime_seconds = max(session.uptime_seconds, uptime)
            session.started_at = min(session.started_at, now - timedelta(seconds=uptime))
            session.api_latency_ms = report.get("api_latency_ms")
            session.save(update_fields=["platform", "account_type", "app_version", "last_seen_at", "uptime_seconds", "started_at", "api_latency_ms", "updated_at"])
        if report["event_type"] != "heartbeat":
            ClientTelemetryEvent.objects.create(
                session=session,
                platform=report["platform"],
                account_type=request.user.account_type,
                app_version=report["app_version"],
                event_type=report["event_type"],
                error_type=report["error_type"],
            )
        return Response({"accepted": True})


class AdminMeView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsStaffAccount]

    def get(self, request):
        user = request.user
        group_names = set(user.groups.values_list("name", flat=True))
        role = "super_admin" if user.is_superuser else next(
            (role_key for role_key, group_name in ROLE_GROUPS.items() if group_name in group_names), "unassigned_admin")
        return Response({"id": user.id, "username": user.username, "display_name": user.display_name or user.username,
                         "email": user.email, "role": role,
                         "groups": list(user.groups.values_list("name", flat=True))})


class AdminOverviewView(APIView):
    admin_roles = ALL_ADMIN_ROLES
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        User = get_user_model()
        since = timezone.now() - timedelta(days=29)
        user_counts = User.objects.filter(date_joined__gte=since).annotate(day=TruncDate("date_joined")).values("day", "account_type").annotate(total=Count("id")).order_by("day")
        listing_counts = WorkListing.objects.filter(created_at__gte=since).annotate(day=TruncDate("created_at")).values("day").annotate(total=Count("id")).order_by("day")
        by_day = {}
        for row in user_counts:
            key = row["day"].isoformat()
            by_day.setdefault(key, {"date": key, "workers": 0, "employers": 0})
            by_day[key]["workers" if row["account_type"] == "worker" else "employers"] = row["total"]
        growth_days = []
        jobs_by_date = {row["day"].isoformat(): row["total"] for row in listing_counts}
        for offset in range(29, -1, -1):
            day = (timezone.localdate() - timedelta(days=offset)).isoformat()
            counts = by_day.get(day, {})
            growth_days.append({"date": day, "workers": counts.get("workers", 0), "employers": counts.get("employers", 0)})
        revenue = LedgerEntry.objects.filter(transaction__kind=LedgerTransaction.Kind.PLATFORM_FEE, transaction__is_mock=False).values("transaction__currency").annotate(total=Sum("credit_minor"))
        pending_applications = Application.objects.filter(status=Application.Status.PENDING).count()
        submitted = Assignment.objects.filter(status=Assignment.Status.SUBMITTED).count()
        totals = {
            "users": User.objects.count(),
            "workers": User.objects.filter(account_type=User.AccountType.WORKER, is_active=True).count(),
            "employers": User.objects.filter(account_type=User.AccountType.EMPLOYER, is_active=True).count(),
            "active_jobs": WorkListing.objects.filter(status=WorkListing.Status.OPEN).count(),
            "organizations": Organization.objects.count(),
            "active_assignments": Assignment.objects.filter(status__in=[Assignment.Status.ACTIVE, Assignment.Status.REVISION]).count(),
            "pending_applications": pending_applications,
            "submitted_work": submitted,
            "unverified_organizations": Organization.objects.filter(is_verified=False).count(),
        }
        return Response({"totals": totals, "platform_fees": {row["transaction__currency"]: row["total"] or 0 for row in revenue},
                         "growth_30d": growth_days,
                         "jobs_30d": [{"day": day["date"], "total": jobs_by_date.get(day["date"], 0)} for day in growth_days],
                         "attention": {"unverified_organizations": totals["unverified_organizations"],
                                       "pending_applications": pending_applications, "submitted_work": submitted},
                         "telemetry": client_telemetry_snapshot()})


class AdminUserSerializer(serializers.ModelSerializer):
    groups = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = ["id", "username", "display_name", "email", "account_type", "is_active", "is_staff", "is_superuser", "date_joined", "groups"]

    def get_groups(self, obj):
        return list(obj.groups.values_list("name", flat=True))


class AdminUserListView(generics.ListAPIView):
    admin_roles = {"support_admin"}
    serializer_class = AdminUserSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["username", "email", "display_name"]
    ordering_fields = ["date_joined", "username"]
    ordering = ["-date_joined"]

    def get_queryset(self):
        qs = get_user_model().objects.all().prefetch_related("groups")
        role = self.request.query_params.get("role")
        status_value = self.request.query_params.get("active")
        if role in {"worker", "employer"}:
            qs = qs.filter(account_type=role, is_staff=False)
        elif role == "admin":
            qs = qs.filter(is_staff=True)
        if status_value in {"true", "false"}:
            qs = qs.filter(is_active=status_value == "true")
        return qs


class AdminUserActionView(APIView):
    admin_roles = {"support_admin"}
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def post(self, request, pk):
        if request.user.pk == pk:
            return Response({"detail": "You cannot suspend your own administrator account."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            target = get_user_model().objects.get(pk=pk)
        except get_user_model().DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if target.is_staff and not request.user.is_superuser:
            raise PermissionDenied("Only a super administrator can manage staff accounts.")
        action = request.data.get("action")
        reason = str(request.data.get("reason", "")).strip()
        if action not in {"suspend", "reactivate"} or not reason:
            return Response({"detail": "Choose suspend or reactivate and provide a reason."}, status=status.HTTP_400_BAD_REQUEST)
        if target.is_superuser and action == "suspend" and get_user_model().objects.filter(
                is_staff=True, is_superuser=True, is_active=True).exclude(pk=target.pk).count() == 0:
            return Response({"detail": "The last active Super Admin cannot be suspended."}, status=status.HTTP_400_BAD_REQUEST)
        target.is_active = action == "reactivate"
        target.save(update_fields=["is_active"])
        audit(request, f"user.{action}", "user", target.pk, reason, {"is_active": target.is_active})
        return Response(AdminUserSerializer(target).data)


ADMIN_ROLE_LABELS = {
    "worker": "Worker",
    "employer": "Employer",
    "support_admin": "Support Admin",
    "finance_admin": "Finance Admin",
    "security_admin": "Security Admin",
    "system_admin": "System Administrator",
    "super_admin": "Super Admin",
}


def admin_role_for(user):
    if user.is_superuser:
        return "super_admin"
    groups = set(user.groups.values_list("name", flat=True))
    for role, group_name in ROLE_GROUPS.items():
        if group_name in groups:
            return role
    if user.is_staff:
        return "unassigned_admin"
    return user.account_type


def iam_account_data(user):
    return {"id": user.pk, "display_name": user.display_name or user.username, "email": user.email,
            "account_type": user.account_type, "is_active": user.is_active, "is_staff": user.is_staff,
            "role": admin_role_for(user), "created_at": user.date_joined}


class AdminIAMAccountsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        User = get_user_model()
        accounts = User.objects.prefetch_related("groups").order_by("-date_joined")
        search = request.query_params.get("search", "").strip()
        if search:
            accounts = accounts.filter(Q(username__icontains=search) | Q(email__icontains=search) |
                                       Q(display_name__icontains=search))
        rows = list(accounts[:100])
        return Response({"count": len(rows), "results": [iam_account_data(user) for user in rows]})


class AdminAccountRoleView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def patch(self, request, pk):
        role = str(request.data.get("role", "")).strip()
        reason = str(request.data.get("reason", "")).strip()
        otp = str(request.data.get("otp", "")).strip()
        if role not in ADMIN_ROLE_LABELS or len(reason) < 8:
            return Response({"detail": "Choose a role and enter a reason of at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
        if not verify_code(request.user.username, otp):
            audit(request, "iam.role_change_rejected", "user", pk, "Step-up MFA was not verified.",
                  {"requested_role": role})
            return Response({"detail": "Enter the current six-digit Super Admin MFA code."}, status=status.HTTP_403_FORBIDDEN)

        User = get_user_model()
        if request.user.pk == pk:
            return Response({"detail": "Use another Super Admin to change your own role."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            try:
                target = User.objects.select_for_update().prefetch_related("groups").get(pk=pk)
            except User.DoesNotExist:
                return Response(status=status.HTTP_404_NOT_FOUND)

            if (role == "super_admin" and not target.is_superuser) or (target.is_superuser and role != "super_admin"):
                return Response({"detail": "Super Admin promotions and demotions require a separate two-person approval workflow, which is not yet available."},
                                status=status.HTTP_409_CONFLICT)

            if role in {"worker", "employer"} and target.account_type != role:
                return Response({"detail": f"This account's platform type is {target.account_type}; it cannot be changed to {role}."},
                                status=status.HTTP_400_BAD_REQUEST)

            locked_super_admin_ids = list(User.objects.select_for_update().filter(
                is_staff=True, is_superuser=True, is_active=True).order_by("pk").values_list("pk", flat=True))
            previous_role = admin_role_for(target)
            if target.pk in locked_super_admin_ids and role != "super_admin" and len(locked_super_admin_ids) <= 1:
                return Response({"detail": "The last active Super Admin cannot be demoted."}, status=status.HTTP_400_BAD_REQUEST)

            target.is_superuser = role == "super_admin"
            target.is_staff = role not in {"worker", "employer"}
            target.save(update_fields=["is_superuser", "is_staff"])
            if role in ROLE_GROUPS:
                group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
                target.groups.set([group])
            else:
                target.groups.clear()
            audit(request, "iam.role_changed", "user", target.pk, reason,
                  {"previous_role": previous_role, "new_role": role, "step_up_mfa": True})
        target.refresh_from_db()
        return Response(iam_account_data(target))


class AdminOrganizationSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="created_by.display_name", read_only=True)
    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "country_code", "owner", "is_verified", "created_at"]


class AdminOrganizationListView(generics.ListAPIView):
    admin_roles = {"support_admin"}
    serializer_class = AdminOrganizationSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["name", "slug", "country_code"]
    ordering_fields = ["created_at", "name"]
    queryset = Organization.objects.select_related("created_by").order_by("-created_at")


class AdminOrganizationActionView(APIView):
    admin_roles = {"support_admin"}
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def post(self, request, pk):
        try:
            organization = Organization.objects.get(pk=pk)
        except Organization.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        action, reason = request.data.get("action"), str(request.data.get("reason", "")).strip()
        if action not in {"verify", "unverify"} or not reason:
            return Response({"detail": "Choose verify or unverify and provide a reason."}, status=status.HTTP_400_BAD_REQUEST)
        organization.is_verified = action == "verify"
        organization.save(update_fields=["is_verified"])
        audit(request, f"organization.{action}", "organization", pk, reason)
        return Response(AdminOrganizationSerializer(organization).data)


class AdminListingSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    escrow_status = serializers.SerializerMethodField()
    escrow_payment_mode = serializers.SerializerMethodField()
    can_reopen = serializers.SerializerMethodField()
    class Meta:
        model = WorkListing
        fields = ["id", "title", "organization_name", "status", "currency", "compensation_minor", "escrow_status", "escrow_payment_mode", "can_reopen", "created_at", "updated_at"]

    def get_escrow_status(self, listing):
        try:
            return listing.escrow.status
        except ListingEscrow.DoesNotExist:
            return None

    def get_escrow_payment_mode(self, listing):
        try:
            return listing.escrow.payment_mode
        except ListingEscrow.DoesNotExist:
            return None

    def get_can_reopen(self, listing):
        if listing.status == WorkListing.Status.PAUSED:
            try:
                escrow = listing.escrow
            except ListingEscrow.DoesNotExist:
                escrow = None
            if escrow and escrow.status == ListingEscrow.Status.HELD:
                return True
            if escrow and escrow.status not in [ListingEscrow.Status.FUNDING_PENDING, ListingEscrow.Status.FUNDING_FAILED]:
                return False
            try:
                return daraja.payment_mode() == ListingEscrow.PaymentMode.MOCK
            except daraja.DarajaError:
                return False
        if listing.status != WorkListing.Status.CLOSED:
            return False
        try:
            if listing.escrow.status != ListingEscrow.Status.HELD:
                return False
        except ListingEscrow.DoesNotExist:
            return False
        return AdminAuditEvent.objects.filter(
            target_type="listing", target_id=str(listing.pk), action="listing.approve"
        ).exists()


class AdminListingListView(generics.ListAPIView):
    admin_roles = {"support_admin", "super_admin"}
    serializer_class = AdminListingSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["title", "organization__name", "description"]
    filterset_fields = ["status", "category", "work_mode"]
    ordering_fields = ["created_at", "updated_at", "title"]
    queryset = WorkListing.objects.select_related("organization").order_by("-created_at")


class AdminListingActionView(APIView):
    admin_roles = {"support_admin", "super_admin"}
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def post(self, request, pk):
        try:
            listing = WorkListing.objects.get(pk=pk)
        except WorkListing.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        action, reason = request.data.get("action"), str(request.data.get("reason", "")).strip()
        transitions = {"pause": WorkListing.Status.PAUSED, "close": WorkListing.Status.CLOSED, "reopen": WorkListing.Status.OPEN}
        if action in {"approve", "reject", *transitions.keys()} and not reason:
            return Response({"detail": "An administrative reason is required."}, status=status.HTTP_400_BAD_REQUEST)
        escrow = getattr(listing, "escrow", None)
        if action == "approve":
            if listing.status != WorkListing.Status.PENDING_REVIEW:
                return Response({"detail": "Only work awaiting admin review can be approved."}, status=status.HTTP_400_BAD_REQUEST)
            if not escrow or escrow.status != ListingEscrow.Status.HELD:
                return Response({"detail": "Only fully funded work can be approved for workers."}, status=status.HTTP_400_BAD_REQUEST)
            listing.status = WorkListing.Status.OPEN
        elif action == "reject":
            if listing.status != WorkListing.Status.PENDING_REVIEW:
                return Response({"detail": "Only work awaiting admin review can be rejected."}, status=status.HTTP_400_BAD_REQUEST)
            if not escrow or escrow.status != ListingEscrow.Status.HELD:
                return Response({"detail": "Only funded work can be rejected through this action."}, status=status.HTTP_400_BAD_REQUEST)
            listing.status = WorkListing.Status.REJECTED
        elif action in transitions:
            if action == "reopen":
                if listing.status == WorkListing.Status.PENDING_REVIEW:
                    return Response({"detail": "This work is awaiting admin review. Use Approve to publish it."}, status=status.HTTP_400_BAD_REQUEST)
                if listing.status == WorkListing.Status.OPEN:
                    return Response({"detail": "This work is already open."}, status=status.HTTP_400_BAD_REQUEST)
                if listing.status == WorkListing.Status.CLOSED:
                    previously_approved = AdminAuditEvent.objects.filter(
                        target_type="listing", target_id=str(listing.pk), action="listing.approve"
                    ).exists()
                    if not previously_approved:
                        return Response({"detail": "Closed work can be reopened only after prior admin approval and while its full escrow is still held. Pending-review work must be approved first."}, status=status.HTTP_400_BAD_REQUEST)
                elif listing.status != WorkListing.Status.PAUSED:
                    return Response({"detail": "Only paused or previously approved, closed work can be reopened."}, status=status.HTTP_400_BAD_REQUEST)
                if not escrow or escrow.status != ListingEscrow.Status.HELD:
                    mock_mode = False
                    try:
                        mock_mode = daraja.payment_mode() == ListingEscrow.PaymentMode.MOCK
                    except daraja.DarajaError:
                        pass
                    can_complete_mock_escrow = listing.status == WorkListing.Status.PAUSED and (
                        not escrow or escrow.status in [ListingEscrow.Status.FUNDING_PENDING, ListingEscrow.Status.FUNDING_FAILED]
                    )
                    if mock_mode and can_complete_mock_escrow:
                        funded, funding_detail = ensure_mock_funding(listing)
                        if not funded:
                            escrow_status = escrow.status if escrow else "missing"
                            return Response({"detail": funding_detail, "escrow_status": escrow_status, "payment_mode": escrow.payment_mode if escrow else None}, status=status.HTTP_400_BAD_REQUEST)
                        escrow = ListingEscrow.objects.get(listing=listing)
                    else:
                        escrow_status = escrow.status if escrow else "missing"
                        payment_mode = escrow.payment_mode if escrow else None
                        if payment_mode == ListingEscrow.PaymentMode.MOCK and escrow_status in [ListingEscrow.Status.PAID, ListingEscrow.Status.REFUNDED]:
                            detail = "This mock escrow is settled and cannot fund another round of work. Create a new listing; no real payment was moved."
                        elif listing.status == WorkListing.Status.CLOSED:
                            detail = f"This closed listing's escrow is {escrow_status}. Reopening needs its full budget held; settled or missing budgets need a new listing."
                        else:
                            detail = f"This listing's escrow is {escrow_status}. Reopen requires a held budget; paid or refunded budgets need new work, and missing or failed budgets need funding."
                        return Response({"detail": detail, "escrow_status": escrow_status, "payment_mode": payment_mode}, status=status.HTTP_400_BAD_REQUEST)
            listing.status = transitions[action]
        else:
            return Response({"detail": "Choose approve, reject, pause, close or reopen and provide a reason."}, status=status.HTTP_400_BAD_REQUEST)
        listing.save(update_fields=["status", "updated_at"])
        audit(request, f"listing.{action}", "listing", pk, reason)
        refund_started = None
        refund_message = ""
        if action == "reject":
            refund_started, refund_message = begin_refund(escrow)
            escrow.refresh_from_db()
        response = AdminListingSerializer(listing).data
        response.update({"refund_started": refund_started, "refund_message": refund_message})
        return Response(response, status=status.HTTP_202_ACCEPTED if action == "reject" else status.HTTP_200_OK)


class AdminTransactionSerializer(serializers.ModelSerializer):
    kind = serializers.CharField(source="transaction.kind", read_only=True)
    reference = serializers.CharField(source="transaction.reference", read_only=True)
    currency = serializers.CharField(source="transaction.currency", read_only=True)
    memo = serializers.CharField(source="transaction.memo", read_only=True)
    is_mock = serializers.BooleanField(source="transaction.is_mock", read_only=True)
    owner = serializers.SerializerMethodField()
    class Meta:
        model = LedgerEntry
        fields = ["id", "reference", "kind", "currency", "memo", "is_mock", "owner", "debit_minor", "credit_minor", "created_at"]
    def get_owner(self, obj):
        if obj.account.user_id:
            return obj.account.user.display_name
        if obj.account.organization_id:
            return obj.account.organization.name
        return f"DWP system · {obj.account.system_code}"


class AdminTransactionListView(generics.ListAPIView):
    admin_roles = {"finance_admin"}
    serializer_class = AdminTransactionSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["transaction__reference", "transaction__memo"]
    filterset_fields = ["transaction__kind", "transaction__currency", "transaction__is_mock"]
    queryset = LedgerEntry.objects.select_related("transaction", "account__user", "account__organization").order_by("-created_at")


class AdminAuditListView(generics.ListAPIView):
    admin_roles = ALL_ADMIN_ROLES
    serializer_class = AdminAuditEventSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["action", "target_type", "target_id", "reason", "actor__username"]
    queryset = AdminAuditEvent.objects.select_related("actor").order_by("-created_at")


class AdminHealthView(APIView):
    admin_roles = {"security_admin", "system_admin"}
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        services = []
        started = timezone.now()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            services.append({"name": "Backend API", "status": "operational", "latency_ms": round((timezone.now() - started).total_seconds() * 1000)})
            services.append({"name": "PostgreSQL", "status": "operational", "latency_ms": round((timezone.now() - started).total_seconds() * 1000)})
        except Exception:
            services.extend([{"name": "Backend API", "status": "degraded", "latency_ms": None}, {"name": "PostgreSQL", "status": "degraded", "latency_ms": None}])
        started = timezone.now()
        try:
            import os
            import redis
            redis_client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_connect_timeout=2, socket_timeout=2)
            healthy = redis_client.ping()
            services.append({"name": "Redis", "status": "operational" if healthy else "degraded", "latency_ms": round((timezone.now() - started).total_seconds() * 1000)})
        except Exception:
            services.append({"name": "Redis", "status": "degraded", "latency_ms": None})
        checked_at = timezone.now()
        return Response({"services": services, "client_telemetry": client_telemetry_snapshot(checked_at), "checked_at": checked_at})


class AdminSystemOperationsView(APIView):
    admin_roles = {"security_admin", "system_admin"}
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        services = [{"name": "Backend API", "status": "operational", "latency_ms": None}]
        database = {"status": "degraded", "engine": "PostgreSQL", "size_bytes": None,
                    "active_connections": None, "max_connections": None, "backup_status": "not_configured"}
        started = time.perf_counter()
        try:
            with connection.cursor() as cursor:
                cursor.execute("""SELECT pg_database_size(current_database()),
                                  COUNT(*) FILTER (WHERE state = 'active'),
                                  current_setting('max_connections')::integer
                                  FROM pg_stat_activity""")
                size, active, maximum = cursor.fetchone()
                cursor.execute("SELECT version()")
                version = cursor.fetchone()[0]
            database.update({"status": "operational", "size_bytes": size, "active_connections": active,
                             "max_connections": maximum, "version": version.split(",", 1)[0]})
            services.append({"name": "PostgreSQL", "status": "operational",
                             "latency_ms": round((time.perf_counter() - started) * 1000)})
        except Exception:
            services.append({"name": "PostgreSQL", "status": "degraded", "latency_ms": None})

        cache = {"status": "degraded", "memory_bytes": None, "connected_clients": None,
                 "persistence": "not_reported"}
        started = time.perf_counter()
        try:
            import redis
            client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"),
                                          socket_connect_timeout=2, socket_timeout=2)
            info = client.info(section="memory") | client.info(section="clients") | client.info(section="persistence")
            save_policy = client.config_get("save").get("save", "")
            client.ping()
            cache.update({"status": "operational", "memory_bytes": info.get("used_memory"),
                          "connected_clients": info.get("connected_clients"),
                          "persistence": "enabled" if info.get("aof_enabled") or save_policy else "not_configured"})
            services.append({"name": "Redis", "status": "operational",
                             "latency_ms": round((time.perf_counter() - started) * 1000)})
        except Exception:
            services.append({"name": "Redis", "status": "degraded", "latency_ms": None})

        memory = {"available": False, "used_bytes": None, "limit_bytes": None, "percent": None}
        try:
            used = int(open("/sys/fs/cgroup/memory.current", encoding="ascii").read().strip())
            limit_text = open("/sys/fs/cgroup/memory.max", encoding="ascii").read().strip()
            limit = int(limit_text) if limit_text != "max" else None
            memory = {"available": limit is not None, "used_bytes": used,
                      "limit_bytes": limit, "percent": round(used / limit * 100, 1) if limit else None}
        except (OSError, ValueError, ZeroDivisionError):
            pass
        try:
            disk = shutil.disk_usage("/")
            disk_data = {"available": True, "used_bytes": disk.used, "total_bytes": disk.total,
                         "percent": round(disk.used / disk.total * 100, 1) if disk.total else None}
        except OSError:
            disk_data = {"available": False, "used_bytes": None, "total_bytes": None, "percent": None}
        network = {"available": False, "received_bytes": None, "sent_bytes": None}
        try:
            rx = tx = 0
            for line in open("/proc/net/dev", encoding="ascii").read().splitlines()[2:]:
                interface, stats = line.split(":", 1)
                if interface.strip() == "lo":
                    continue
                values = stats.split()
                rx += int(values[0]); tx += int(values[8])
            network = {"available": True, "received_bytes": rx, "sent_bytes": tx}
        except (OSError, ValueError, IndexError):
            pass

        now = timezone.now()
        day_ago = now - timedelta(hours=24)
        client_telemetry = client_telemetry_snapshot(now)
        attempts = AdminAuthAttempt.objects.filter(created_at__gte=day_ago)
        recent_auth = list(attempts.values("id", "identifier_hint", "outcome", "reason", "created_at",
                                           actor_name=F("actor__display_name"))[:12])
        recent_audit = list(AdminAuditEvent.objects.select_related("actor").values(
            "id", "action", "target_type", "target_id", "reason", "created_at",
            actor_name=F("actor__display_name"))[:10])
        User = get_user_model()
        return Response({
            "checked_at": now,
            "services": services,
            "runtime": {"scope": "backend container", "memory": memory, "disk": disk_data,
                        "network": network, "cpu": {"available": False, "note": "CPU sampling is not configured."}},
            "database": database,
            "cache": cache,
            "security": {"failed_admin_signins_24h": attempts.filter(outcome=AdminAuthAttempt.Outcome.FAILED).count(),
                         "successful_admin_signins_24h": attempts.filter(outcome=AdminAuthAttempt.Outcome.SUCCESS).count(),
                         "recent_authentication": recent_auth,
                         "threat_feed": "not_configured", "firewall_events": "not_configured"},
            "access": {"active_staff": User.objects.filter(is_staff=True, is_active=True).count(),
                       "active_super_admins": User.objects.filter(is_staff=True, is_superuser=True, is_active=True).count()},
            "recent_audit": recent_audit,
            "client_telemetry": client_telemetry,
            "capabilities": {"client_telemetry": client_telemetry["status"], "host_metrics": "not_configured",
                             "backup_provider": "not_configured", "database_changes": "read_only"},
        })


class AdminTaskListView(generics.ListAPIView):
    admin_roles = {"support_admin"}
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        return Response({"results": list(Assignment.objects.select_related("listing", "worker").order_by("-updated_at").values("id", "status", "updated_at", "listing__title", "worker__display_name")[:100])})


class AdminDashboardAuditView(APIView):
    admin_roles = ALL_ADMIN_ROLES
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        rows = AdminAuditEvent.objects.select_related("actor")[:8]
        return Response(AdminAuditEventSerializer(rows, many=True).data)
