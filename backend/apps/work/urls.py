from django.urls import path
from .views import ApplicationDecisionView, ApplicationListCreateView, AssignmentHistoryView, AssignmentListCreateView, AssignmentPaymentView, AssignmentReviewView, SubmissionListCreateView
from .tasking import AssignmentTaskingView, TaskingAttachmentDownloadView, TaskingAttachmentUploadView, TaskingConsentView, TaskingDraftView, TaskingReturnView, TaskingSessionView

urlpatterns = [
    path("applications/", ApplicationListCreateView.as_view()),
    path("applications/<int:pk>/decision/", ApplicationDecisionView.as_view()),
    path("assignments/", AssignmentListCreateView.as_view()),
    path("assignments/<int:pk>/review/", AssignmentReviewView.as_view()),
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

