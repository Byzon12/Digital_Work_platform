from django.urls import path
from .views import DarajaCallbackView, LedgerHistoryView, PaymentModeView, WalletView

urlpatterns = [path("payment-mode/", PaymentModeView.as_view()), path("wallet/", WalletView.as_view()), path("ledger/", LedgerHistoryView.as_view()), path("payments/daraja/callback/<str:token>/<str:kind>/", DarajaCallbackView.as_view())]
