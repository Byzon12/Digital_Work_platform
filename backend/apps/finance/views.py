from django.db.models import Q, Sum
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.organizations.models import Membership
from .models import LedgerAccount, LedgerEntry
from .serializers import LedgerEntrySerializer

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
