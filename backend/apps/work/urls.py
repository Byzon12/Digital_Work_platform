from django.urls import path
from .views import ApplicationDecisionView, ApplicationListCreateView, AssignmentHistoryView, AssignmentListCreateView, AssignmentPaymentView, AssignmentReviewView, ReturnedWorkActionView, ReturnedWorkListView, ReturnedWorkRespondView, SubmissionListCreateView, WorkerPerformanceView
from .tasking import AssignmentTaskingView, TaskingAttachmentDownloadView, TaskingAttachmentUploadView, TaskingConsentView, TaskingDraftView, TaskingReturnView, TaskingSessionView

from apps.marketplace.location_services import LocationView
from .messages import MessagesView
from .visibility import VisibilityView
from .attendance import AttendanceView

urlpatterns = [
    path("assignments/<int:pk>/messages/", MessagesView.as_view()),
    path("locations/<str:operation>/", LocationView.as_view()),
    path("assignments/visibility/", VisibilityView.as_view()),
    path("assignments/<int:pk>/attendance/", AttendanceView.as_view()),
    path("applications/", ApplicationListCreateView.as_view()),
    path("applications/<int:pk>/decision/", ApplicationDecisionView.as_view()),
    path("assignments/", AssignmentListCreateView.as_view()),
    path("assignments/<int:pk>/review/", AssignmentReviewView.as_view()),
    path("returned-work/", ReturnedWorkListView.as_view()),
    path("returned-work/<int:pk>/action/", ReturnedWorkActionView.as_view()),
    path("returned-work/<int:pk>/respond/", ReturnedWorkRespondView.as_view()),
    path("workers/me/performance/", WorkerPerformanceView.as_view()),
    path("workers/<int:worker_id>/performance/", WorkerPerformanceView.as_view()),
    path("assignments/<int:pk>/payment/", AssignmentPaymentView.as_view()),
    path("assignments/<int:pk>/history/", AssignmentHistoryView.as_view()),
    path("assignments/<int:pk>/tasking/", AssignmentTaskingView.as_view()),
    path("assignments/<int:pk>/tasking/consent/", TaskingConsentView.as_view()),
    path("assignments/<int:pk>/tasking/draft/", TaskingDraftView.as_view()),
    path("assignments/<int:pk>/tasking/session/", TaskingSessionView.as_view()),
    path("assignments/<int:pk>/tasking/return/", TaskingReturnView.as_view()),
    path("assignments/<int:pk>/tasking/attachments/", TaskingAttachmentUploadView.as_view()),
    path("tasking-attachments/<int:pk>/download/", TaskingAttachmentDownloadView.as_view()),
    path("submissions/", SubmissionListCreateView.as_view()),
]

