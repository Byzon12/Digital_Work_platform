from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.organizations.models import Membership
from apps.accounts.permissions import EmployerWritesOnly, IsEmployerAccount
from .models import Category, WorkListing
from .serializers import CategorySerializer, WorkListingSerializer

class CategoryListView(generics.ListAPIView):
    queryset = Category.objects.filter(is_active=True).order_by("name")
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]

class ListingListCreateView(generics.ListCreateAPIView):
    serializer_class = WorkListingSerializer
    search_fields = ["title", "description", "requirements", "location"]
    filterset_fields = ["category", "currency", "work_mode", "access_mode"]
    ordering_fields = ["created_at", "compensation_minor", "deadline"]
    def get_permissions(self):
        return [permissions.AllowAny()] if self.request.method == "GET" else [permissions.IsAuthenticated(), EmployerWritesOnly()]
    def get_queryset(self):
        qs = WorkListing.objects.select_related("organization", "category", "created_by")
        if self.request.method == "GET" and not self.request.user.is_authenticated:
            return qs.filter(status=WorkListing.Status.OPEN)
        if self.request.method == "GET":
            from django.db.models import Q
            return qs.filter(Q(status=WorkListing.Status.OPEN) | Q(organization__memberships__user=self.request.user, organization__memberships__is_active=True)).distinct()
        return qs
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, status=WorkListing.Status.DRAFT)

class ListingDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = WorkListingSerializer
    def get_permissions(self):
        return [permissions.AllowAny()] if self.request.method == "GET" else [permissions.IsAuthenticated(), IsEmployerAccount()]
    def get_queryset(self):
        if not self.request.user.is_authenticated:
            return WorkListing.objects.filter(status=WorkListing.Status.OPEN).select_related("organization", "category")
        from django.db.models import Q
        return WorkListing.objects.select_related("organization", "category").filter(Q(status=WorkListing.Status.OPEN) | Q(organization__memberships__user=self.request.user, organization__memberships__is_active=True)).distinct()

class ListingPublishView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]
    def post(self, request, pk):
        try:
            listing = WorkListing.objects.select_related("organization", "category").get(pk=pk)
        except WorkListing.DoesNotExist:
            return Response(status=404)
        allowed = Membership.objects.filter(organization=listing.organization, user=request.user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists()
        if not allowed:
            return Response({"detail": "Organization manager access required."}, status=403)
        if listing.status not in [WorkListing.Status.DRAFT, WorkListing.Status.PAUSED]:
            return Response({"detail": "Only draft or paused listings can be published."}, status=400)
        listing.status = WorkListing.Status.OPEN
        listing.save(update_fields=["status", "updated_at"])
        return Response(WorkListingSerializer(listing, context={"request": request}).data)

