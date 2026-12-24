from django.urls import path
from .views import LedgerHistoryView, WalletView

urlpatterns = [path("wallet/", WalletView.as_view()), path("ledger/", LedgerHistoryView.as_view())]
