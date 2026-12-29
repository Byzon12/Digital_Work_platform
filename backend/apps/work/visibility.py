from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsWorkerAccount
from .models import Assignment, TaskVisibility


class VisibilityView(APIView):
    permission_classes = [IsWorkerAccount]

    def state(self, prefs):
        completed = Assignment.objects.filter(worker=prefs.worker, status="approved")
        hidden = completed.filter(pk__in=prefs.hidden.all())
        if prefs.hide_completed:
            hidden = completed.exclude(pk__in=prefs.restored.all())
        return Response({"hide_completed": prefs.hide_completed,
                         "hidden": list(hidden.values_list("pk", flat=True))})

    def get(self, request):
        prefs = TaskVisibility.objects.filter(worker=request.user).first()
        if not prefs:
            return Response({"hide_completed": False, "hidden": []})
        return self.state(prefs)

    @transaction.atomic
    def post(self, request):
        prefs, _ = TaskVisibility.objects.select_for_update().get_or_create(worker=request.user)
        if set(request.data) == {"hide_completed"} and type(request.data["hide_completed"]) is bool:
            prefs.hide_completed = request.data["hide_completed"]
            prefs.restored.clear()
            prefs.save(update_fields=["hide_completed"])
        elif (set(request.data) == {"assignment", "hidden"} and
              type(request.data["assignment"]) is int and type(request.data["hidden"]) is bool):
            job = get_object_or_404(Assignment.objects.select_for_update(), worker=request.user,
                                    pk=request.data["assignment"], status="approved")
            if request.data["hidden"]:
                prefs.hidden.add(job)
                prefs.restored.remove(job)
            else:
                prefs.hidden.remove(job)
                if prefs.hide_completed:
                    prefs.restored.add(job)
        else:
            raise ValidationError("Specify a completed assignment and visibility or a global preference.")
        return self.state(prefs)
