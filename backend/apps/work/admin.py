from django.contrib import admin
from .models import Application, Assignment, AssignmentEvent, Submission

admin.site.register(Application)
admin.site.register(Assignment)
admin.site.register(AssignmentEvent)
admin.site.register(Submission)

