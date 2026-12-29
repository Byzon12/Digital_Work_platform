import os
from math import isfinite
from apps.accounts.notifications import notify_organization_managers
from apps.marketplace.proximity import coordinates, distance_metres
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsWorkerAccount
from apps.marketplace.models import WorkListing
from apps.marketplace.proximity import require_nearby
from .models import Assignment, Attendance


def verify_arrival(data, listing):
    radius = max(1, min(500, int(os.getenv("DWP_ARRIVAL_RADIUS_M", "100"))))
    try:
        accuracy = float(data.get("accuracy"))
    except (TypeError, ValueError):
        accuracy = -1
    if not isfinite(accuracy) or not 0 <= accuracy <= radius:
        raise ValidationError("GPS accuracy is insufficient. Enable precise location and retry outdoors.")
    if distance_metres(coordinates(data), listing.latitude, listing.longitude) > radius:
        raise ValidationError(f"Move within {radius} metres of the worksite and retry.")


def seconds(job):
    return int(sum((s.ended_at - s.started_at).total_seconds()
                   for s in job.attendance.all() if s.ended_at))


def validate_completion(job):
    if job.attendance.filter(ended_at=None).exists() or not seconds(job):
        raise ValidationError("Complete attendance and check out before submitting.")


class AttendanceView(APIView):
    permission_classes = [IsWorkerAccount]

    @transaction.atomic
    def post(self, request, pk):
        job = get_object_or_404(Assignment.objects.select_for_update(), pk=pk,
                                worker=request.user, listing__work_mode="onsite")
        if job.status not in ("active", "revision"):
            raise ValidationError("This assignment is not active.")
        action = request.data.get("action")
        def notify(state, key):
            notify_organization_managers(job.listing.organization, category="assignments",
                title=state, message=f"{job.listing.title}: {state}",
                source_key=f"attendance:{job.pk}:{key}:{state}")

        if action in ("travel", "arrive"):
            if job.attendance.filter(ended_at=None).exists():
                raise ValidationError("Already checked in.")
            if action == "travel":
                if job.travel_state == "assigned":
                    job.travel_state = "en_route"
                    notify("Worker en route", "travel")
            elif job.travel_state != "arrived":
                verify_arrival(request.data, job.listing)
                job.travel_state = "arrived"
                job.arrived_at = timezone.now()
                notify("Worker arrived", "arrival")
            job.save(update_fields=["travel_state", "arrived_at"])
            return Response({"travel_state": job.travel_state, "arrived_at": job.arrived_at})
        require_nearby(request.data, job.listing)
        if action == "in":
            verify_arrival(request.data, job.listing)
            if not WorkListing.objects.filter(pk=job.listing_id, escrow__status="held").exists():
                raise ValidationError("Funding is unavailable.")
            try:
                with transaction.atomic():
                    session = Attendance.objects.create(worker=request.user, assignment=job)
            except IntegrityError:
                return Response({"detail": "Already checked in. Refresh your assignments."}, status=409)
        elif action == "out":
            session = job.attendance.filter(ended_at=None).first()
            if not session or session.pk != request.data.get("session"):
                return Response({"detail": "Session changed. Refresh your assignments."}, status=409)
            session.ended_at = timezone.now()
            session.save(update_fields=["ended_at"])
        else:
            raise ValidationError("Choose in or out.")
        if action == "in":
            job.arrived_at = job.arrived_at or session.started_at
            job.travel_state = "in_progress"
        else:
            job.travel_state = "checked_out"
        job.save(update_fields=["travel_state", "arrived_at"])
        notify("Worker checked in" if action == "in" else "Worker checked out", session.pk)
        return Response({"session": session.pk, "active_time_seconds": seconds(job)})
