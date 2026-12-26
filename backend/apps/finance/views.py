import hmac
import os
from django.db.models import Q, Sum
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.organizations.models import Membership
from . import daraja
from .models import ListingEscrow
from .models import LedgerAccount, LedgerEntry
from .serializers import LedgerEntrySerializer
from .services import process_b2c_result, process_stk_callback


class PaymentModeView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        try:
            mode = daraja.payment_mode()
        except daraja.DarajaError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({
            "payment_mode": mode,
            "mock": mode == ListingEscrow.PaymentMode.MOCK,
            "real_money_moves": mode == ListingEscrow.PaymentMode.DARAJA,
        })

def visible_accounts(user):
    return LedgerAccount.objects.filter(Q(user=user) | Q(organization__memberships__user=user, organization__memberships__is_active=True, organization__memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER])).distinct()

class WalletView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    def get(self, request):
        result = []
        for account in visible_accounts(request.user):
            totals = account.entries.aggregate(debits=Sum("debit_minor"), credits=Sum("credit_minor"))
            result.append({"id": account.id, "currency": account.currency, "balance_minor": (totals["credits"] or 0) - (totals["debits"] or 0), "organization": account.organization_id})
        return Response(result)

class LedgerHistoryView(generics.ListAPIView):
    serializer_class = LedgerEntrySerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_queryset(self):
        if self.request.query_params.get("scope") == "personal":
            return LedgerEntry.objects.filter(account__user=self.request.user).select_related("transaction", "account").order_by("-created_at")
        if self.request.query_params.get("scope") == "organization":
            accounts = visible_accounts(self.request.user).filter(organization__isnull=False)
            return LedgerEntry.objects.filter(account__in=accounts).select_related("transaction", "account").order_by("-created_at")
        return LedgerEntry.objects.filter(account__in=visible_accounts(self.request.user)).select_related("transaction", "account").order_by("-created_at")


class DarajaCallbackView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = []

    def post(self, request, token, kind):
        expected = os.getenv("DARAJA_CALLBACK_TOKEN", "")
        if not expected or not hmac.compare_digest(token, expected):
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            if kind == "stk":
                process_stk_callback(request.data)
            elif kind == "b2c-result":
                process_b2c_result(request.data)
            elif kind == "b2c-timeout":
                process_b2c_result(request.data, timed_out=True)
            else:
                return Response(status=status.HTTP_404_NOT_FOUND)
        except (ValueError, KeyError):
            return Response({"detail": "Callback payload could not be matched to a payment."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            # Do not disclose internal records or secrets to the provider callback caller.
            return Response({"detail": "Callback processing failed; the payment remains pending reconciliation."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response({"ResultCode": 0, "ResultDesc": "Accepted"})
