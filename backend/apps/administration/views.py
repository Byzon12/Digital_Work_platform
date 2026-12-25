from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.finance.models import LedgerEntry, LedgerTransaction
from apps.marketplace.models import WorkListing
from apps.organizations.models import Organization
from apps.work.models import Application, Assignment
from .models import AdminAuditEvent
from .permissions import IsPlatformAdmin
from .serializers import AdminAuditEventSerializer


def audit(request, action, target_type, target_id="", reason="", details=None):
    return AdminAuditEvent.objects.create(actor=request.user, action=action, target_type=target_type,
                                          target_id=str(target_id), reason=reason, details=details or {})


class AdminMeView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        user = request.user
        return Response({"id": user.id, "username": user.username, "display_name": user.display_name or user.username,
                         "email": user.email, "role": "super_admin" if user.is_superuser else "platform_admin",
                         "groups": list(user.groups.values_list("name", flat=True))})


class AdminOverviewView(APIView):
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
        revenue = LedgerEntry.objects.filter(transaction__kind=LedgerTransaction.Kind.PLATFORM_FEE).values("transaction__currency").annotate(total=Sum("credit_minor"))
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
                         "telemetry": {"available": False, "message": "Client sessions, uptime and latency require app instrumentation."}})


class AdminUserSerializer(serializers.ModelSerializer):
    groups = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = ["id", "username", "display_name", "email", "account_type", "is_active", "is_staff", "is_superuser", "date_joined", "groups"]

    def get_groups(self, obj):
        return list(obj.groups.values_list("name", flat=True))


class AdminUserListView(generics.ListAPIView):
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
        target.is_active = action == "reactivate"
        target.save(update_fields=["is_active"])
        audit(request, f"user.{action}", "user", target.pk, reason, {"is_active": target.is_active})
        return Response(AdminUserSerializer(target).data)


class AdminOrganizationSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="created_by.display_name", read_only=True)
    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "country_code", "owner", "is_verified", "created_at"]


class AdminOrganizationListView(generics.ListAPIView):
    serializer_class = AdminOrganizationSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["name", "slug", "country_code"]
    ordering_fields = ["created_at", "name"]
    queryset = Organization.objects.select_related("created_by").order_by("-created_at")


class AdminOrganizationActionView(APIView):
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
    class Meta:
        model = WorkListing
        fields = ["id", "title", "organization_name", "status", "currency", "compensation_minor", "created_at", "updated_at"]


class AdminListingListView(generics.ListAPIView):
    serializer_class = AdminListingSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["title", "organization__name", "description"]
    filterset_fields = ["status", "category", "work_mode"]
    ordering_fields = ["created_at", "updated_at", "title"]
    queryset = WorkListing.objects.select_related("organization").order_by("-created_at")


class AdminListingActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def post(self, request, pk):
        try:
            listing = WorkListing.objects.get(pk=pk)
        except WorkListing.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        action, reason = request.data.get("action"), str(request.data.get("reason", "")).strip()
        transitions = {"pause": WorkListing.Status.PAUSED, "close": WorkListing.Status.CLOSED, "reopen": WorkListing.Status.OPEN}
        if action not in transitions or not reason:
            return Response({"detail": "Choose pause, close or reopen and provide a reason."}, status=status.HTTP_400_BAD_REQUEST)
        listing.status = transitions[action]
        listing.save(update_fields=["status", "updated_at"])
        audit(request, f"listing.{action}", "listing", pk, reason)
        return Response(AdminListingSerializer(listing).data)


class AdminTransactionSerializer(serializers.ModelSerializer):
    kind = serializers.CharField(source="transaction.kind", read_only=True)
    reference = serializers.CharField(source="transaction.reference", read_only=True)
    currency = serializers.CharField(source="transaction.currency", read_only=True)
    memo = serializers.CharField(source="transaction.memo", read_only=True)
    owner = serializers.SerializerMethodField()
    class Meta:
        model = LedgerEntry
        fields = ["id", "reference", "kind", "currency", "memo", "owner", "debit_minor", "credit_minor", "created_at"]
    def get_owner(self, obj):
        return obj.account.user.display_name if obj.account.user_id else obj.account.organization.name


class AdminTransactionListView(generics.ListAPIView):
    serializer_class = AdminTransactionSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["transaction__reference", "transaction__memo"]
    filterset_fields = ["transaction__kind", "transaction__currency"]
    queryset = LedgerEntry.objects.select_related("transaction", "account__user", "account__organization").order_by("-created_at")


class AdminAuditListView(generics.ListAPIView):
    serializer_class = AdminAuditEventSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["action", "target_type", "target_id", "reason", "actor__username"]
    queryset = AdminAuditEvent.objects.select_related("actor").order_by("-created_at")


class AdminHealthView(APIView):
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
        return Response({"services": services, "client_telemetry": "unavailable", "checked_at": timezone.now()})


class AdminTaskListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        return Response({"results": list(Assignment.objects.select_related("listing", "worker").order_by("-updated_at").values("id", "status", "updated_at", "listing__title", "worker__display_name")[:100])})


class AdminDashboardAuditView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        rows = AdminAuditEvent.objects.select_related("actor")[:8]
        return Response(AdminAuditEventSerializer(rows, many=True).data)
