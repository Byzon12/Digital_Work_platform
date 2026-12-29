from datetime import timedelta
import csv
from io import StringIO
import os
import re
import smtplib
import shutil
import time

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import Group
from django.conf import settings
from django.http import HttpResponse
from django.db import connection, transaction
from django.db.models import Avg, Count, F, Max, Q, Sum
from django.db.models.deletion import ProtectedError
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AccountLoginEvent
from apps.accounts.session_security import revoke_all_user_sessions
from apps.finance.models import LedgerAccount, LedgerEntry, LedgerTransaction
from apps.finance.models import ListingEscrow
from apps.finance import daraja
from apps.finance.services import begin_refund, ensure_mock_funding
from apps.marketplace.models import WorkListing
from apps.organizations.models import Organization
from apps.work.models import Application, Assignment, Submission
from .models import (
    AdminAccountSecurityState,
    AdminAuditEvent,
    AdminAuditChainState,
    AdminAuthAttempt,
    AdminAttendanceSession,
    AdminOperationalExpense,
    AdminPayRate,
    AdminPayrollItem,
    AdminPayrollPayment,
    AdminRoleChangeRequest,
    AdminRolePermission,
    ClientTelemetryEvent,
    ClientTelemetrySession,
    verify_admin_audit_chain,
)
from .permissions import (
    ADMIN_ACTIONS,
    ADMIN_RESOURCES,
    ALL_ADMIN_ROLES,
    ROLE_GROUPS,
    IsPlatformAdmin,
    IsStaffAccount,
    IsSuperAdmin,
    admin_role_for as effective_admin_role_for,
    has_admin_permission,
    permissions_for_user,
)
from .serializers import AdminAuditEventSerializer, ClientTelemetryReportSerializer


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
    throttle_classes = [ScopedRateThrottle] if settings.API_THROTTLING_ENABLED else []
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
                         "groups": list(user.groups.values_list("name", flat=True)),
                         "permissions": sorted(permissions_for_user(user))})


class AdminOverviewView(APIView):
    permission_resource = "dashboard"
    permission_action = "view"
    admin_roles = ALL_ADMIN_ROLES
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get_admin_permission(self, request):
        resource = "analytics" if request.query_params.get("mode") == "analytics" else "dashboard"
        return resource, "view"

    def get(self, request):
        User = get_user_model()
        since = timezone.now() - timedelta(days=29)
        can_workers = has_admin_permission(request.user, "workers", "view")
        can_employers = has_admin_permission(request.user, "employers", "view")
        can_organizations = has_admin_permission(request.user, "organizations", "view")
        can_listings = has_admin_permission(request.user, "listings", "view")
        can_tasks = has_admin_permission(request.user, "tasks", "view")
        can_revenue = has_admin_permission(request.user, "revenue", "view") or has_admin_permission(request.user, "transactions", "view")
        user_counts = User.objects.filter(date_joined__gte=since, is_staff=False).annotate(day=TruncDate("date_joined")).values("day", "account_type").annotate(total=Count("id")).order_by("day")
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
            growth_days.append({"date": day, "workers": counts.get("workers", 0) if can_workers else 0,
                                "employers": counts.get("employers", 0) if can_employers else 0})
        revenue = LedgerEntry.objects.filter(transaction__kind=LedgerTransaction.Kind.PLATFORM_FEE, transaction__is_mock=False).values("transaction__currency").annotate(total=Sum("credit_minor")) if can_revenue else []
        pending_applications = Application.objects.filter(status=Application.Status.PENDING).count()
        submitted = Assignment.objects.filter(status=Assignment.Status.SUBMITTED).count()
        totals = {
            "users": ((User.objects.filter(account_type=User.AccountType.WORKER, is_staff=False).count() if can_workers else 0)
                      + (User.objects.filter(account_type=User.AccountType.EMPLOYER, is_staff=False).count() if can_employers else 0)) if can_workers or can_employers else None,
            "workers": User.objects.filter(account_type=User.AccountType.WORKER, is_active=True, is_staff=False).count() if can_workers else None,
            "employers": User.objects.filter(account_type=User.AccountType.EMPLOYER, is_active=True, is_staff=False).count() if can_employers else None,
            "active_jobs": WorkListing.objects.filter(status=WorkListing.Status.OPEN).count() if can_listings else None,
            "organizations": Organization.objects.count() if can_organizations else None,
            "active_assignments": Assignment.objects.filter(status__in=[Assignment.Status.ACTIVE, Assignment.Status.REVISION]).count() if can_tasks else None,
            "pending_applications": pending_applications if can_tasks else None,
            "submitted_work": submitted if can_tasks else None,
            "unverified_organizations": Organization.objects.filter(is_verified=False).count() if can_organizations else None,
        }
        return Response({"totals": totals, "platform_fees": {row["transaction__currency"]: row["total"] or 0 for row in revenue},
                         "growth_30d": growth_days if can_workers or can_employers else [],
                         "jobs_30d": ([{"day": day["date"], "total": jobs_by_date.get(day["date"], 0)} for day in growth_days] if can_listings else []),
                         "attention": {"unverified_organizations": totals["unverified_organizations"],
                                       "pending_applications": pending_applications if can_tasks else None,
                                       "submitted_work": submitted if can_tasks else None},
                         "telemetry": client_telemetry_snapshot() if has_admin_permission(request.user, "system_health", "view") else None})


class AdminUserSerializer(serializers.ModelSerializer):
    groups = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = ["id", "username", "display_name", "email", "phone_number", "account_type", "is_active",
                  "is_verified", "verified_at", "is_staff", "is_superuser", "date_joined", "last_login", "groups"]

    def get_groups(self, obj):
        return list(obj.groups.values_list("name", flat=True))

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request and not has_admin_permission(request.user, "account_profiles", "view"):
            email = str(data.get("email", ""))
            local, _, domain = email.partition("@")
            data["email"] = f"{local[:1]}***@{domain}" if domain else "Restricted"
            data.pop("username", None)
            data.pop("phone_number", None)
            data.pop("groups", None)
        return data


class AdminAccountProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = get_user_model()
        fields = ["first_name", "last_name", "display_name", "email", "phone_number"]

    def validate_email(self, value):
        return value.strip().lower()

    def validate_phone_number(self, value):
        value = value.strip()
        if value and not re.fullmatch(r"[0-9+() -]{7,32}", value):
            raise serializers.ValidationError("Enter a valid phone number.")
        return value


class AdminUserListView(generics.ListAPIView):
    admin_roles = {"support_admin"}
    serializer_class = AdminUserSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["username", "email", "display_name"]
    ordering_fields = ["date_joined", "username"]
    ordering = ["-date_joined"]

    def get_admin_permission(self, request):
        role = request.query_params.get("role", "worker")
        resource = {"worker": "workers", "employer": "employers", "admin": "role_management"}.get(role)
        return (resource, "view") if resource else ("users", "view")

    def get_queryset(self):
        qs = get_user_model().objects.all().prefetch_related("groups")
        role = self.request.query_params.get("role")
        status_value = self.request.query_params.get("active")
        if role in {"worker", "employer"}:
            qs = qs.filter(account_type=role, is_staff=False)
        elif role == "admin":
            qs = qs.filter(is_staff=True)
        else:
            qs = qs.none()
        if status_value in {"true", "false"}:
            qs = qs.filter(is_active=status_value == "true")
        verified = self.request.query_params.get("verified")
        if verified in {"true", "false"}:
            qs = qs.filter(is_verified=verified == "true")
        return qs


def account_organization_queryset(user):
    return Organization.objects.filter(
        Q(created_by=user) | Q(memberships__user=user)
    ).distinct()


def account_deletion_eligibility(user):
    blockers = []
    if user.account_type == "worker":
        unresolved_applications = Application.objects.filter(
            worker=user, status__in=[Application.Status.PENDING, Application.Status.ACCEPTED]
        ).count()
        active_assignments = Assignment.objects.filter(
            worker=user,
            status__in=[Assignment.Status.ACTIVE, Assignment.Status.SUBMITTED,
                        Assignment.Status.REVISION, Assignment.Status.DISPUTED],
        ).count()
        unsettled_assignments = Assignment.objects.filter(
            worker=user, payment_status__in=[Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.FAILED]
        ).count()
        if unresolved_applications:
            blockers.append(f"{unresolved_applications} pending or accepted application(s) must be resolved.")
        if active_assignments:
            blockers.append(f"{active_assignments} active, submitted, revision, or disputed assignment(s) must be resolved.")
        if unsettled_assignments:
            blockers.append(f"{unsettled_assignments} assignment payment(s) need reconciliation.")
    else:
        organizations = account_organization_queryset(user)
        open_listings = WorkListing.objects.filter(
            organization__in=organizations,
            status__in=[WorkListing.Status.DRAFT, WorkListing.Status.PENDING_REVIEW,
                        WorkListing.Status.OPEN, WorkListing.Status.PAUSED],
        ).count()
        unresolved_applications = Application.objects.filter(
            listing__organization__in=organizations, status=Application.Status.PENDING
        ).count()
        active_assignments = Assignment.objects.filter(
            listing__organization__in=organizations,
            status__in=[Assignment.Status.ACTIVE, Assignment.Status.SUBMITTED,
                        Assignment.Status.REVISION, Assignment.Status.DISPUTED],
        ).count()
        unsettled_assignments = Assignment.objects.filter(
            listing__organization__in=organizations,
            payment_status__in=[Assignment.PaymentStatus.PENDING, Assignment.PaymentStatus.FAILED],
        ).count()
        unresolved_escrows = ListingEscrow.objects.filter(
            listing__organization__in=organizations,
        ).exclude(status__in=[ListingEscrow.Status.PAID, ListingEscrow.Status.REFUNDED]).count()
        if open_listings:
            blockers.append(f"{open_listings} draft, pending, open, or paused listing(s) must be closed or resolved.")
        if unresolved_applications:
            blockers.append(f"{unresolved_applications} pending application(s) must be resolved.")
        if active_assignments:
            blockers.append(f"{active_assignments} active, submitted, revision, or disputed assignment(s) must be resolved.")
        if unsettled_assignments:
            blockers.append(f"{unsettled_assignments} assignment payment(s) need reconciliation.")
        if unresolved_escrows:
            blockers.append(f"{unresolved_escrows} escrow(s) must be paid or refunded.")
    ledger_records = LedgerEntry.objects.filter(
        account__in=LedgerAccount.objects.filter(
            Q(user=user) | Q(organization__in=account_organization_queryset(user))
        )
    ).count()
    return {"eligible": not blockers, "blockers": blockers, "financial_records_preserved": ledger_records}


class AdminUserDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get_admin_permission(self, request):
        account_type = get_user_model().objects.filter(pk=self.kwargs.get("pk"), is_staff=False).values_list(
            "account_type", flat=True
        ).first()
        resource = "workers" if account_type == "worker" else "employers"
        if request.method == "PATCH":
            return ("account_profiles", "update")
        return (resource, "view")

    def get_target(self, request):
        try:
            target = get_user_model().objects.get(pk=self.kwargs["pk"], is_staff=False)
        except get_user_model().DoesNotExist:
            return None
        self.check_object_permissions(request, target)
        return target

    def get(self, request, pk):
        target = self.get_target(request)
        if target is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        data = {"account": AdminUserSerializer(target, context={"request": request}).data}
        if has_admin_permission(request.user, "organizations", "view") and target.account_type == "employer":
            orgs = account_organization_queryset(target).select_related("created_by").order_by("-created_at")
            data["organizations"] = [{
                "id": org.pk, "name": org.name, "slug": org.slug, "country_code": org.country_code,
                "verified": org.is_verified, "created_at": org.created_at,
                "members": org.memberships.count(), "listings": org.listings.count(),
            } for org in orgs]
        if has_admin_permission(request.user, "tasks", "view"):
            if target.account_type == "worker":
                data["work_activity"] = {
                    "applications": Application.objects.filter(worker=target).count(),
                    "assignments": Assignment.objects.filter(worker=target).count(),
                    "submissions": Submission.objects.filter(worker=target).count(),
                }
            else:
                orgs = account_organization_queryset(target)
                data["work_activity"] = {
                    "listings": WorkListing.objects.filter(organization__in=orgs).count(),
                    "applications": Application.objects.filter(listing__organization__in=orgs).count(),
                    "assignments": Assignment.objects.filter(listing__organization__in=orgs).count(),
                }
        if has_admin_permission(request.user, "transactions", "view"):
            orgs = account_organization_queryset(target) if target.account_type == "employer" else Organization.objects.none()
            accounts = LedgerAccount.objects.filter(Q(user=target) | Q(organization__in=orgs))
            entries = LedgerEntry.objects.filter(account__in=accounts).select_related("transaction", "account")
            data["financial_activity"] = {
                "entry_count": entries.count(),
                "by_currency": list(entries.values("transaction__currency").annotate(
                    debits_minor=Sum("debit_minor"), credits_minor=Sum("credit_minor"), entries=Count("pk")
                ).order_by("transaction__currency")),
                "recent_entries": [{
                    "reference": entry.transaction.reference, "kind": entry.transaction.kind,
                    "currency": entry.transaction.currency, "debit_minor": entry.debit_minor,
                    "credit_minor": entry.credit_minor, "created_at": entry.created_at,
                } for entry in entries.order_by("-created_at")[:20]],
            }
        if has_admin_permission(request.user, "audit_logs", "view"):
            data["audit_history"] = list(AdminAuditEvent.objects.filter(
                target_type="user", target_id=str(target.pk)
            ).select_related("actor").order_by("-created_at").values(
                "action", "reason", "created_at", "event_hash", actor_name=F("actor__display_name")
            )[:25])
        if request.user.is_superuser:
            data["deletion_eligibility"] = account_deletion_eligibility(target)
        return Response(data)

    def patch(self, request, pk):
        target = self.get_target(request)
        if target is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        account_resource = "workers" if target.account_type == "worker" else "employers"
        if not has_admin_permission(request.user, account_resource, "update"):
            raise PermissionDenied("Your role cannot edit this account.")
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            return Response({"detail": "Provide an administrative reason for the profile change."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = AdminAccountProfileSerializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        changed_fields = sorted(serializer.validated_data.keys())
        with transaction.atomic():
            serializer.save()
            audit(request, "user.profile_updated", "user", target.pk, reason, {"fields": changed_fields})
        return Response({"account": AdminUserSerializer(target, context={"request": request}).data})


class AdminUserSecurityView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get_admin_permission(self, request):
        return ("account_security", "view" if request.method == "GET" else "update")

    def get_target(self, request):
        try:
            target = get_user_model().objects.get(pk=self.kwargs["pk"], is_staff=False)
        except get_user_model().DoesNotExist:
            return None
        self.check_object_permissions(request, target)
        return target

    def get(self, request, pk):
        target = self.get_target(request)
        if target is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

        tokens = list(OutstandingToken.objects.filter(user=target).order_by("-created_at")[:50])
        blacklisted_ids = set(BlacklistedToken.objects.filter(token_id__in=[item.pk for item in tokens])
                              .values_list("token_id", flat=True))
        now = timezone.now()
        sessions = [{"id": item.pk, "created_at": item.created_at, "expires_at": item.expires_at,
                     "active": item.expires_at > now and item.pk not in blacklisted_ids,
                     "revoked": item.pk in blacklisted_ids} for item in tokens]
        history = list(AccountLoginEvent.objects.filter(account_id=target.pk).values(
            "account_type", "outcome", "remote_address", "user_agent", "created_at"
        )[:50])
        audit(request, "user.login_history_viewed", "user", target.pk, "Administrator viewed account security history.")
        return Response({"sessions": sessions, "login_history": history})

    def post(self, request, pk):
        target = self.get_target(request)
        if target is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        action = str(request.data.get("action", "")).strip()
        reason = str(request.data.get("reason", "")).strip()
        if action not in {"send_password_reset", "revoke_sessions"} or not reason:
            return Response({"detail": "Choose a supported security action and provide a reason."}, status=status.HTTP_400_BAD_REQUEST)
        if action == "send_password_reset":
            if not target.is_active:
                return Response({"detail": "Reactivate the account before sending a password recovery email."}, status=status.HTTP_409_CONFLICT)
            form = PasswordResetForm({"email": target.email})
            if not form.is_valid():
                return Response({"detail": "A password recovery link could not be prepared for this account."}, status=status.HTTP_400_BAD_REQUEST)
            try:
                form.save(
                    request=request, use_https=request.is_secure(),
                      email_template_name="accounts/password_reset_email.html",
                      subject_template_name="accounts/password_reset_subject.txt",
                    extra_email_context={"site_name": "Digital Work Platform"},
                )
            except (smtplib.SMTPException, OSError):
                return Response({"detail": "The password recovery email could not be delivered. Check the configured mail service."},
                                status=status.HTTP_503_SERVICE_UNAVAILABLE)
            audit(request, "user.password_reset_requested", "user", target.pk, reason)
            return Response({"detail": "A secure password recovery link was sent to the account email address."})
        revoked = revoke_all_user_sessions(target)
        audit(request, "user.sessions_revoked", "user", target.pk, reason, {"refresh_tokens_revoked": revoked})
        return Response({"detail": "All account sessions were revoked.", "refresh_tokens_revoked": revoked})


class AdminUserActionView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get_admin_permission(self, request):
        account_type = get_user_model().objects.filter(pk=self.kwargs.get("pk"), is_staff=False).values_list("account_type", flat=True).first()
        resource = "workers" if account_type == "worker" else "employers"
        action = request.data.get("action")
        if action in {"verify", "unverify"}:
            return ("account_verification", "approve")
        if action == "delete":
            return (resource, "delete")
        return ("account_security", "update")

    def has_admin_object_permission(self, user, obj, action):
        return (not obj.is_staff and obj.account_type in {"worker", "employer"}) or (obj.is_staff and user.is_superuser)

    def post(self, request, pk):
        try:
            target = get_user_model().objects.get(pk=pk)
        except get_user_model().DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        self.check_object_permissions(request, target)
        if target.is_staff and not request.user.is_superuser:
            raise PermissionDenied("Only a Super Admin can manage administrative accounts.")
        action = str(request.data.get("action", "")).strip()
        reason = str(request.data.get("reason", "")).strip()
        if action not in {"suspend", "reactivate", "verify", "unverify", "delete"} or not reason:
            return Response({"detail": "Choose a supported account action and provide a reason."}, status=status.HTTP_400_BAD_REQUEST)
        if action == "delete":
            if not request.user.is_superuser:
                raise PermissionDenied("Permanent account deletion is restricted to Super Admins.")
            if target.is_staff:
                return Response({"detail": "Administrator accounts must be managed through Identity & access."},
                                status=status.HTTP_400_BAD_REQUEST)
            current_password = str(request.data.get("current_password", ""))
            confirmation = str(request.data.get("confirmation", "")).strip()
            if not current_password or not request.user.check_password(current_password):
                return Response({"detail": "Super Admin password reauthentication failed."}, status=status.HTTP_403_FORBIDDEN)
            if confirmation != f"DELETE {target.email}":
                return Response({"detail": "Type the exact account deletion phrase to confirm."}, status=status.HTTP_400_BAD_REQUEST)
            eligibility = account_deletion_eligibility(target)
            if not eligibility["eligible"]:
                return Response({"detail": "Resolve outstanding work and payment obligations before deleting this account.",
                                 "blockers": eligibility["blockers"]}, status=status.HTTP_409_CONFLICT)
            try:
                with transaction.atomic():
                    target = get_user_model().objects.select_for_update().get(pk=target.pk, is_staff=False)
                    eligibility = account_deletion_eligibility(target)
                    if not eligibility["eligible"]:
                        return Response({"detail": "Resolve outstanding work and payment obligations before deleting this account.",
                                         "blockers": eligibility["blockers"]}, status=status.HTTP_409_CONFLICT)
                    # Keep ledger rows immutable and available for reconciliation, while removing the user identity.
                    ledger_accounts = LedgerAccount.objects.filter(user=target).annotate(entry_count=Count("entries"))
                    for ledger_account in ledger_accounts:
                        if ledger_account.entry_count:
                            ledger_account.user = None
                            ledger_account.retained_owner_reference = f"deleted-user:{target.pk}"
                            ledger_account.save(update_fields=["user", "retained_owner_reference"])
                        else:
                            ledger_account.delete()
                    Application.objects.filter(worker=target).update(payout_phone="")
                    Assignment.objects.filter(worker=target).update(payout_phone="")
                    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
                    token_ids = list(OutstandingToken.objects.filter(user=target).values_list("pk", flat=True))
                    BlacklistedToken.objects.filter(token_id__in=token_ids).delete()
                    OutstandingToken.objects.filter(pk__in=token_ids).delete()
                    audit(request, "user.permanently_deleted", "user", target.pk, reason, {
                        "account_type": target.account_type,
                        "financial_records_preserved": eligibility["financial_records_preserved"],
                    })
                    target.delete()
            except ProtectedError:
                return Response({"detail": "This account is linked to retained records and cannot be deleted safely.",
                                 "blockers": ["A protected financial, audit, or work record still references this account."]},
                                status=status.HTTP_409_CONFLICT)
            return Response({"deleted": True, "account_id": pk,
                             "financial_records_preserved": eligibility["financial_records_preserved"]})

        if action in {"suspend", "reactivate"}:
            target.is_active = action == "reactivate"
            target.save(update_fields=["is_active"])
            revoked = revoke_all_user_sessions(target) if action == "suspend" else 0
            audit(request, f"user.{action}", "user", target.pk, reason,
                  {"is_active": target.is_active, "sessions_revoked": action == "suspend", "refresh_tokens_revoked": revoked})
        else:
            target.is_verified = action == "verify"
            target.verified_at = timezone.now() if target.is_verified else None
            target.save(update_fields=["is_verified", "verified_at"])
            audit(request, f"user.{action}", "user", target.pk, reason, {"is_verified": target.is_verified})
        return Response(AdminUserSerializer(target, context={"request": request}).data)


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
    role = effective_admin_role_for(user)
    if role:
        return role
    if user.is_staff:
        return "unassigned_admin"
    return user.account_type


def iam_account_data(user):
    return {"id": user.pk, "display_name": user.display_name or user.username, "email": user.email,
            "account_type": user.account_type, "is_active": user.is_active, "is_staff": user.is_staff,
            "role": admin_role_for(user), "created_at": user.date_joined}


class AdminIAMAccountsView(APIView):
    permission_resource = "role_management"
    permission_action = "view"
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


def invalidate_admin_sessions(user):
    state, _ = AdminAccountSecurityState.objects.get_or_create(user=user)
    state.session_version += 1
    state.save(update_fields=["session_version", "updated_at"])


def apply_admin_role(target, role):
    target.is_superuser = role == "super_admin"
    target.is_staff = role not in {"worker", "employer"}
    target.save(update_fields=["is_superuser", "is_staff"])
    if role in ROLE_GROUPS:
        group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
        target.groups.set([group])
    else:
        target.groups.clear()
    invalidate_admin_sessions(target)


def role_change_request_data(item):
    return {
        "id": item.pk,
        "target_id": item.target_id,
        "target_name": item.target.display_name or item.target.username,
        "target_email": item.target.email,
        "requested_by_id": item.requested_by_id,
        "requested_by_name": item.requested_by.display_name or item.requested_by.username,
        "approved_by_id": item.approved_by_id,
        "previous_role": item.previous_role,
        "requested_role": item.requested_role,
        "reason": item.reason,
        "status": item.status,
        "created_at": item.created_at,
        "decided_at": item.decided_at,
    }


class AdminAccountRoleView(APIView):
    permission_resource = "role_management"
    permission_action = "update"
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def patch(self, request, pk):
        role = str(request.data.get("role", "")).strip()
        reason = str(request.data.get("reason", "")).strip()
        if role not in ADMIN_ROLE_LABELS or len(reason) < 8:
            return Response({"detail": "Choose a role and enter a reason of at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)

        User = get_user_model()
        if request.user.pk == pk:
            return Response({"detail": "Use another Super Admin to change your own role."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            try:
                target = User.objects.select_for_update().prefetch_related("groups").get(pk=pk)
            except User.DoesNotExist:
                return Response(status=status.HTTP_404_NOT_FOUND)

            if role in {"worker", "employer"} and target.account_type != role:
                return Response({"detail": f"This account's platform type is {target.account_type}; it cannot be changed to {role}."},
                                status=status.HTTP_400_BAD_REQUEST)

            previous_role = admin_role_for(target)
            if role == previous_role:
                return Response({"detail": "This account already has the selected role."}, status=status.HTTP_400_BAD_REQUEST)

            sensitive_roles = {"finance_admin", "security_admin", "system_admin", "super_admin"}
            if previous_role in sensitive_roles or role in sensitive_roles:
                pending = AdminRoleChangeRequest.objects.create(
                    target=target, requested_by=request.user, previous_role=previous_role,
                    requested_role=role, reason=reason,
                )
                audit(request, "iam.role_change_requested", "user", target.pk, reason,
                      {"request_id": pending.pk, "previous_role": previous_role, "requested_role": role})
                return Response({"request": role_change_request_data(pending), "detail": "Sensitive role change is awaiting a second Super Admin approval."},
                                status=status.HTTP_202_ACCEPTED)

            locked_super_admin_ids = list(User.objects.select_for_update().filter(
                is_staff=True, is_superuser=True, is_active=True).order_by("pk").values_list("pk", flat=True))
            if target.pk in locked_super_admin_ids and role != "super_admin" and len(locked_super_admin_ids) <= 1:
                return Response({"detail": "The last active Super Admin cannot be demoted."}, status=status.HTTP_400_BAD_REQUEST)

            apply_admin_role(target, role)
            audit(request, "iam.role_changed", "user", target.pk, reason,
                  {"previous_role": previous_role, "new_role": role, "session_invalidated": True})
        target.refresh_from_db()
        return Response(iam_account_data(target))


class AdminRoleChangeRequestsView(APIView):
    permission_resource = "role_management"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        rows = AdminRoleChangeRequest.objects.filter(status=AdminRoleChangeRequest.Status.PENDING).select_related(
            "target", "requested_by", "approved_by"
        )
        single_super_admin = get_user_model().objects.filter(
            is_staff=True, is_superuser=True, is_active=True
        ).count() == 1
        results = []
        for item in rows:
            result = role_change_request_data(item)
            result["self_approval_allowed"] = single_super_admin and item.requested_by_id == request.user.pk
            results.append(result)
        return Response({"results": results})


class AdminRoleChangeDecisionView(APIView):
    permission_resource = "role_management"
    permission_action = "approve"
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def post(self, request, pk):
        decision = str(request.data.get("decision", "")).strip()
        reason = str(request.data.get("reason", "")).strip()
        if decision not in {"approve", "reject"} or len(reason) < 8:
            return Response({"detail": "Choose approve or reject and enter a reason of at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
        User = get_user_model()
        with transaction.atomic():
            try:
                item = AdminRoleChangeRequest.objects.select_for_update().select_related("target", "requested_by").get(pk=pk)
            except AdminRoleChangeRequest.DoesNotExist:
                return Response(status=status.HTTP_404_NOT_FOUND)
            if item.status != AdminRoleChangeRequest.Status.PENDING:
                return Response({"detail": "This role change request has already been decided."}, status=status.HTTP_409_CONFLICT)
            active_super_admin_ids = list(User.objects.select_for_update().filter(
                is_staff=True, is_superuser=True, is_active=True
            ).order_by("pk").values_list("pk", flat=True))
            self_approval = item.requested_by_id == request.user.pk and active_super_admin_ids == [request.user.pk]
            if item.requested_by_id == request.user.pk and not self_approval:
                return Response({"detail": "A different Super Admin must decide this request."}, status=status.HTTP_403_FORBIDDEN)
            target = User.objects.select_for_update().get(pk=item.target_id)
            if admin_role_for(target) != item.previous_role:
                item.status = AdminRoleChangeRequest.Status.REJECTED
                item.approved_by = request.user
                item.decided_at = timezone.now()
                item.save(update_fields=["status", "approved_by", "decided_at"])
                audit(request, "iam.role_change_rejected", "user", target.pk, "The target role changed after this request was submitted.",
                      {"request_id": item.pk})
                return Response({"detail": "The target role changed after submission; request rejected."}, status=status.HTTP_409_CONFLICT)
            if decision == "approve":
                if item.requested_role in {"worker", "employer"} and target.account_type != item.requested_role:
                    return Response({"detail": "The target account type no longer matches the requested role."}, status=status.HTTP_409_CONFLICT)
                if target.is_superuser and item.requested_role != "super_admin":
                    active_super_admins = User.objects.select_for_update().filter(is_staff=True, is_superuser=True, is_active=True).count()
                    if active_super_admins <= 1:
                        return Response({"detail": "The last active Super Admin cannot be demoted."}, status=status.HTTP_400_BAD_REQUEST)
                apply_admin_role(target, item.requested_role)
                item.status = AdminRoleChangeRequest.Status.APPROVED
            else:
                item.status = AdminRoleChangeRequest.Status.REJECTED
            item.approved_by = request.user
            item.decided_at = timezone.now()
            item.save(update_fields=["status", "approved_by", "decided_at"])
            audit(request, f"iam.role_change_{item.status}", "user", target.pk, reason,
                  {"request_id": item.pk, "previous_role": item.previous_role,
                   "requested_role": item.requested_role, "session_invalidated": decision == "approve",
                   "single_admin_approval": self_approval})
        return Response(role_change_request_data(item))


def permission_matrix(role):
    grants = set(AdminRolePermission.objects.filter(role=role, granted=True).values_list("resource", "action"))
    return {
        "role": role,
        "resources": [{"key": key, "label": label,
                       "permissions": {action: (role == "super_admin" or (key, action) in grants) for action in ADMIN_ACTIONS}}
                      for key, label in ADMIN_RESOURCES.items()],
        "actions": list(ADMIN_ACTIONS),
    }


class AdminRolePermissionsView(APIView):
    permission_resource = "role_management"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        role = str(request.query_params.get("role", "support_admin")).strip()
        if role not in {*ROLE_GROUPS, "super_admin"}:
            return Response({"detail": "Choose a supported administrative role."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(permission_matrix(role))

    def patch(self, request):
        role = str(request.data.get("role", "")).strip()
        reason = str(request.data.get("reason", "")).strip()
        changes = request.data.get("changes")
        if role not in ROLE_GROUPS or role == "super_admin":
            return Response({"detail": "Choose a configurable administrative role."}, status=status.HTTP_400_BAD_REQUEST)
        if len(reason) < 8 or not isinstance(changes, list) or not changes:
            return Response({"detail": "Provide a reason and at least one permission change."}, status=status.HTTP_400_BAD_REQUEST)
        updates = []
        for row in changes:
            if not isinstance(row, dict):
                return Response({"detail": "Each permission change must include resource, action and granted."}, status=status.HTTP_400_BAD_REQUEST)
            resource, action, granted = row.get("resource"), row.get("action"), row.get("granted")
            if resource not in ADMIN_RESOURCES or action not in ADMIN_ACTIONS or not isinstance(granted, bool):
                return Response({"detail": "A permission change contains an unsupported resource or action."}, status=status.HTTP_400_BAD_REQUEST)
            updates.append((resource, action, granted))
        if len(set((resource, action) for resource, action, _ in updates)) != len(updates):
            return Response({"detail": "A permission may only be changed once per request."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            for resource, action, granted in updates:
                AdminRolePermission.objects.update_or_create(
                    role=role, resource=resource, action=action, defaults={"granted": granted}
                )
            target_ids = list(get_user_model().objects.filter(is_staff=True, groups__name=ROLE_GROUPS[role])
                              .values_list("pk", flat=True).distinct())
            for user in get_user_model().objects.filter(pk__in=target_ids):
                invalidate_admin_sessions(user)
            audit(request, "iam.permissions_changed", "role", role, reason,
                  {"changes": [{"resource": resource, "action": action, "granted": granted} for resource, action, granted in updates],
                   "invalidated_sessions": len(target_ids)})
        return Response({**permission_matrix(role), "invalidated_sessions": len(target_ids)})


class AdminOrganizationSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="created_by.display_name", read_only=True, allow_null=True)
    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "country_code", "owner", "is_verified", "created_at"]


class AdminOrganizationListView(generics.ListAPIView):
    permission_resource = "organizations"
    permission_action = "view"
    admin_roles = {"support_admin"}
    serializer_class = AdminOrganizationSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["name", "slug", "country_code"]
    ordering_fields = ["created_at", "name"]
    queryset = Organization.objects.select_related("created_by").order_by("-created_at")

    def get_queryset(self):
        queryset = super().get_queryset()
        verified = self.request.query_params.get("verified")
        if verified in {"true", "false"}:
            queryset = queryset.filter(is_verified=verified == "true")
        return queryset


class AdminOrganizationActionView(APIView):
    admin_roles = {"support_admin"}
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get_admin_permission(self, request):
        action = request.data.get("action")
        return ("organizations", "approve" if action == "verify" else "update")

    def post(self, request, pk):
        try:
            organization = Organization.objects.get(pk=pk)
        except Organization.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        self.check_object_permissions(request, organization)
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
    permission_resource = "listings"
    permission_action = "view"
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

    def get_admin_permission(self, request):
        action = request.data.get("action")
        return ("listings", "approve" if action in {"approve", "reject"} else "update")

    def post(self, request, pk):
        try:
            listing = WorkListing.objects.get(pk=pk)
        except WorkListing.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        self.check_object_permissions(request, listing)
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
                    if listing.close_reason == WorkListing.CloseReason.HEADCOUNT:
                        return Response({"detail": "The required worker headcount is already assigned. Create new work to recruit additional workers."}, status=status.HTTP_400_BAD_REQUEST)
                    if listing.close_reason == WorkListing.CloseReason.CAPACITY and listing.max_applicants is not None and listing.applications.count() >= listing.max_applicants:
                        return Response({"detail": "Applicant capacity is full. The employer must increase the applicant limit before recruitment can reopen."}, status=status.HTTP_400_BAD_REQUEST)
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
            if action == "close":
                listing.close_reason = WorkListing.CloseReason.EMPLOYER
            elif action == "reopen":
                listing.close_reason = ""
        else:
            return Response({"detail": "Choose approve, reject, pause, close or reopen and provide a reason."}, status=status.HTTP_400_BAD_REQUEST)
        listing.save(update_fields=["status", "close_reason", "updated_at"])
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
    permission_resource = "transactions"
    permission_action = "view"
    admin_roles = {"finance_admin"}
    serializer_class = AdminTransactionSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["transaction__reference", "transaction__memo"]
    filterset_fields = ["transaction__kind", "transaction__currency", "transaction__is_mock"]
    queryset = LedgerEntry.objects.select_related("transaction", "account__user", "account__organization").order_by("-created_at")


class AdminAuditListView(generics.ListAPIView):
    permission_resource = "audit_logs"
    permission_action = "view"
    serializer_class = AdminAuditEventSerializer
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    search_fields = ["action", "target_type", "target_id", "reason", "actor__username"]
    queryset = AdminAuditEvent.objects.select_related("actor").order_by("-created_at")


class AdminAuditIntegrityView(APIView):
    permission_resource = "audit_logs"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        return Response(verify_admin_audit_chain())


class AdminExportView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get_admin_permission(self, request):
        resource = self.kwargs.get("resource", "")
        return (resource, "export")

    def has_permission(self, request, view):
        if not IsPlatformAdmin().has_permission(request, view):
            return False
        resource = self.kwargs.get("resource", "")
        return has_admin_permission(request.user, resource, "view")

    def get(self, request, resource):
        User = get_user_model()
        datasets = {
            "workers": (User.objects.filter(account_type=User.AccountType.WORKER, is_staff=False)
                        .values_list("id", "username", "display_name", "email", "is_active", "date_joined"),
                        ["id", "username", "display_name", "email", "is_active", "date_joined"]),
            "employers": (User.objects.filter(account_type=User.AccountType.EMPLOYER, is_staff=False)
                          .values_list("id", "username", "display_name", "email", "is_active", "date_joined"),
                          ["id", "username", "display_name", "email", "is_active", "date_joined"]),
            "organizations": (Organization.objects.order_by("pk").values_list("id", "name", "slug", "country_code", "is_verified", "created_at"),
                              ["id", "name", "slug", "country_code", "is_verified", "created_at"]),
            "listings": (WorkListing.objects.order_by("pk").values_list("id", "title", "status", "currency", "compensation_minor", "created_at"),
                         ["id", "title", "status", "currency", "compensation_minor", "created_at"]),
            "tasks": (Assignment.objects.order_by("pk").values_list("id", "listing__title", "worker__display_name", "status", "updated_at"),
                      ["id", "listing", "worker", "status", "updated_at"]),
            "transactions": (LedgerEntry.objects.select_related("transaction").order_by("pk").values_list(
                "id", "transaction__reference", "transaction__kind", "transaction__currency", "transaction__is_mock", "debit_minor", "credit_minor", "created_at"),
                ["id", "reference", "kind", "currency", "is_mock", "debit_minor", "credit_minor", "created_at"]),
            "revenue": (LedgerEntry.objects.filter(transaction__kind=LedgerTransaction.Kind.PLATFORM_FEE)
                        .select_related("transaction").order_by("pk").values_list(
                            "id", "transaction__reference", "transaction__currency", "transaction__is_mock", "credit_minor", "created_at"),
                        ["id", "reference", "currency", "is_mock", "credit_minor", "created_at"]),
            "audit_logs": (AdminAuditEvent.objects.order_by("pk").values_list(
                "id", "actor__username", "action", "target_type", "target_id", "reason", "previous_hash", "event_hash", "created_at"),
                ["id", "actor", "action", "target_type", "target_id", "reason", "previous_hash", "event_hash", "created_at"]),
            "authentication_logs": (AdminAuthAttempt.objects.order_by("pk").values_list(
                "id", "identifier_hint", "outcome", "reason", "created_at"),
                ["id", "account_hint", "outcome", "reason", "created_at"]),
            "hr_staff": (User.objects.filter(is_staff=True).order_by("pk").values_list(
                "id", "username", "display_name", "email", "is_active", "date_joined"),
                ["id", "username", "display_name", "email", "is_active", "date_joined"]),
            "hr_attendance": (AdminAttendanceSession.objects.select_related("user", "approved_by").order_by("pk").values_list(
                "id", "user__username", "clocked_in_at", "clocked_out_at", "status", "approved_by__username", "approved_at"),
                ["id", "staff_username", "clocked_in_at", "clocked_out_at", "status", "approved_by", "approved_at"]),
            "pay_rates": (AdminPayRate.objects.select_related("user", "created_by", "approved_by").order_by("pk").values_list(
                "id", "user__username", "hourly_rate", "currency", "effective_from", "created_by__username", "approved_by__username", "approved_at"),
                ["id", "staff_username", "hourly_rate", "currency", "effective_from", "created_by", "approved_by", "approved_at"]),
            "payroll": (AdminPayrollItem.objects.select_related("period", "user").order_by("pk").values_list(
                "id", "period__start_date", "period__end_date", "user__username", "payable_seconds", "hourly_rate_snapshot",
                "base_amount_minor", "bonus_amount_minor", "adjustment_amount_minor", "gross_amount_minor", "currency", "status"),
                ["id", "period_start", "period_end", "staff_username", "payable_seconds", "hourly_rate_snapshot",
                 "base_amount_minor", "bonus_amount_minor", "adjustment_amount_minor", "gross_amount_minor", "currency", "status"]),
            "staff_payments": (AdminPayrollPayment.objects.select_related("item__user", "initiated_by").order_by("pk").values_list(
                "id", "item__user__username", "request_reference", "payment_reference", "status", "initiated_by__username", "created_at", "updated_at"),
                ["id", "staff_username", "request_reference", "provider_reference", "status", "initiated_by", "created_at", "updated_at"]),
            "operational_expenses": (AdminOperationalExpense.objects.select_related("created_by", "approved_by", "ledger_transaction").order_by("pk").values_list(
                "id", "category", "vendor", "description", "external_reference", "amount_minor", "currency", "status",
                "created_by__username", "approved_by__username", "ledger_transaction__reference", "created_at", "approved_at"),
                ["id", "category", "vendor", "description", "external_reference", "amount_minor", "currency", "status",
                 "created_by", "approved_by", "ledger_reference", "created_at", "approved_at"]),
            "financial_reports": (LedgerEntry.objects.select_related("transaction", "account").order_by("pk").values_list(
                "id", "transaction__reference", "transaction__kind", "transaction__currency", "transaction__is_mock",
                "account__system_code", "debit_minor", "credit_minor", "created_at"),
                ["id", "reference", "kind", "currency", "is_mock", "account_code", "debit_minor", "credit_minor", "created_at"]),
        }
        if resource not in datasets:
            return Response({"detail": "This resource does not provide a supported export."}, status=status.HTTP_404_NOT_FOUND)
        rows, headers = datasets[resource]
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(headers)
        for row in rows[:10000]:
            writer.writerow([self.safe_csv_value(value) for value in row])
        audit(request, f"{resource}.export", resource, reason="Administrator requested CSV export.",
              details={"row_limit": 10000})
        response = HttpResponse(output.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="dwp-{resource}.csv"'
        response["X-Export-Row-Limit"] = "10000"
        return response

    @staticmethod
    def safe_csv_value(value):
        if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
            return "'" + value
        return value


class AdminHealthView(APIView):
    permission_resource = "system_health"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]

    def get_admin_permission(self, request):
        resource = "live_monitoring" if request.query_params.get("live") == "1" else "system_health"
        return resource, "view"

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
    permission_resource = "system_health"
    permission_action = "view"
    admin_permission_any = (
        ("system_health", "view"), ("security_operations", "view"),
        ("infrastructure", "view"), ("database", "view"), ("backups", "view"),
    )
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
            "id", "action", "target_type", "target_id", "reason", "previous_hash", "event_hash", "created_at",
            actor_name=F("actor__display_name"))[:10])
        User = get_user_model()
        data = {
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
        }
        if not has_admin_permission(request.user, "infrastructure", "view"):
            data.pop("runtime", None)
            data.pop("cache", None)
            data["capabilities"].pop("host_metrics", None)
        if not has_admin_permission(request.user, "database", "view"):
            data.pop("database", None)
            data["capabilities"].pop("database_changes", None)
        if not has_admin_permission(request.user, "backups", "view"):
            data["capabilities"].pop("backup_provider", None)
        if not has_admin_permission(request.user, "security_operations", "view"):
            data.pop("security", None)
            data.pop("access", None)
        elif not has_admin_permission(request.user, "authentication_logs", "view"):
            data["security"].pop("recent_authentication", None)
        if not has_admin_permission(request.user, "audit_logs", "view"):
            data.pop("recent_audit", None)
        else:
            data["audit_integrity"] = verify_admin_audit_chain()
        if not (has_admin_permission(request.user, "system_health", "view")
                or has_admin_permission(request.user, "live_monitoring", "view")):
            data.pop("client_telemetry", None)
            data["capabilities"].pop("client_telemetry", None)
        return Response(data)


class AdminTaskListView(generics.ListAPIView):
    permission_resource = "tasks"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        return Response({"results": list(Assignment.objects.select_related("listing", "worker").order_by("-updated_at").values("id", "status", "updated_at", "listing__title", "worker__display_name")[:100])})


class AdminDisputeListView(AdminTaskListView):
    permission_resource = "disputes"

    def get(self, request):
        rows = Assignment.objects.filter(status=Assignment.Status.DISPUTED).order_by("-updated_at")
        return Response({"results": list(rows.values("id", "status", "updated_at", "listing__title",
                                                    "worker__display_name")[:100])})


class AdminDashboardAuditView(APIView):
    permission_resource = "dashboard"
    permission_action = "view"
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    def get(self, request):
        rows = AdminAuditEvent.objects.select_related("actor")[:8] if has_admin_permission(request.user, "audit_logs", "view") else []
        return Response(AdminAuditEventSerializer(rows, many=True).data)
