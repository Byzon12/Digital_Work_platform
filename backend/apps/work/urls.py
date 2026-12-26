from django.urls import path
from .views import ApplicationDecisionView, ApplicationListCreateView, AssignmentHistoryView, AssignmentListCreateView, AssignmentPaymentView, AssignmentReviewView, SubmissionListCreateView

urlpatterns = [
    path("applications/", ApplicationListCreateView.as_view()),
    path("applications/<int:pk>/decision/", ApplicationDecisionView.as_view()),
    path("assignments/", AssignmentListCreateView.as_view()),
    path("assignments/<int:pk>/review/", AssignmentReviewView.as_view()),
    path("assignments/<int:pk>/payment/", AssignmentPaymentView.as_view()),
    path("assignments/<int:pk>/history/", AssignmentHistoryView.as_view()),
    path("submissions/", SubmissionListCreateView.as_view()),
]

