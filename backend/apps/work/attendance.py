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
        require_nearby(request.data, job.listing)
        action = request.data.get("action")
        if action == "in":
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
        return Response({"session": session.pk, "active_time_seconds": seconds(job)})
