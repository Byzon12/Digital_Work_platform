from django.db import transaction
from rest_framework import generics, permissions
from apps.accounts.permissions import IsEmployerAccount
from .models import Membership, Organization
from .serializers import MembershipSerializer, OrganizationSerializer

class OrganizationListCreateView(generics.ListCreateAPIView):
    serializer_class = OrganizationSerializer
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]
    def get_queryset(self):
        return Organization.objects.filter(memberships__user=self.request.user, memberships__is_active=True).distinct()
    def perform_create(self, serializer):
        with transaction.atomic():
            org = serializer.save(created_by=self.request.user)
            Membership.objects.create(organization=org, user=self.request.user, role=Membership.Role.OWNER)

class MembershipListView(generics.ListAPIView):
    serializer_class = MembershipSerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_queryset(self):
        return Membership.objects.filter(user=self.request.user, is_active=True).select_related("organization")

