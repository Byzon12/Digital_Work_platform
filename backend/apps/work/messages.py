from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import UserRateThrottle
from apps.accounts.notifications import send_in_app_notification, notify_organization_managers
from .models import Assignment


class MessageThrottle(UserRateThrottle):
    scope = "assignment_messages"
    rate = "30/min"


class MessagesView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [MessageThrottle]

    def job(self, request, pk):
        jobs = Assignment.objects.exclude(worker=None)
        if request.user.account_type == "worker":
            jobs = jobs.filter(worker=request.user)
        elif request.user.account_type == "employer":
            jobs = jobs.filter(listing__organization__memberships__user=request.user,
                               listing__organization__memberships__role__in=["owner", "manager"],
                               listing__organization__memberships__is_active=True)
        else:
            jobs = jobs.none()
        return get_object_or_404(jobs, pk=pk)

    def get(self, request, pk):
        job = self.job(request, pk)
        rows = job.messages.order_by("-id")[:100]
        return Response({"results": [{"id": row.pk, "mine": row.sender_id == request.user.pk,
                          "body": row.body, "created_at": row.created_at} for row in reversed(list(rows))]},
                        headers={"Cache-Control": "no-store"})

    @transaction.atomic
    def post(self, request, pk):
        job = self.job(request, pk)
        body = request.data.get("body")
        if not isinstance(body, str) or not 1 <= len(body.strip()) <= 2000:
            raise ValidationError("Write a message of up to 2000 characters.")
        row = job.messages.create(sender=request.user, body=body.strip())
        notice = dict(category="messages", title="New assignment message",
                      message=f"Open messages for assignment #{job.pk} to read it.",
                      source_key=f"assignment-message:{row.pk}")
        if request.user.pk == job.worker_id:
            notify_organization_managers(job.listing.organization, **notice)
        else:
            send_in_app_notification(job.worker, **notice)
        return Response({"id": row.pk}, status=201)
