from datetime import timedelta
import os
import shutil
import time

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Count, F, Sum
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
from .models import AdminAuditEvent, AdminAuthAttempt
from .permissions import IsPlatformAdmin, IsSuperAdmin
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


class AdminSystemOperationsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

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
            "capabilities": {"client_telemetry": "not_configured", "host_metrics": "not_configured",
                             "backup_provider": "not_configured", "database_changes": "read_only"},
        })


class AdminTaskListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        return Response({"results": list(Assignment.objects.select_related("listing", "worker").order_by("-updated_at").values("id", "status", "updated_at", "listing__title", "worker__display_name")[:100])})


class AdminDashboardAuditView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        rows = AdminAuditEvent.objects.select_related("actor")[:8]
        return Response(AdminAuditEventSerializer(rows, many=True).data)
