from rest_framework import generics, permissions
from django.db.models import Q, Count
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.organizations.models import Membership
from apps.accounts.permissions import EmployerWritesOnly, IsEmployerAccount
from apps.finance import daraja
from apps.finance.models import ListingEscrow
from apps.finance.services import ensure_mock_funding
from .models import Category, WorkListing
from .serializers import CategorySerializer, WorkListingSerializer

def discoverable(request):
    from .proximity import coordinates, nearby
    public = Q(status="open", escrow__status="held")
    allowed = ~Q(work_mode="onsite")
    if getattr(request.user, "account_type", None) == "worker" and "latitude" in request.query_params:
        point = coordinates(request.query_params)
        sites = WorkListing.objects.filter(public, work_mode="onsite",
            latitude__range=(point[0] - .005, point[0] + .005))
        allowed |= Q(pk__in=[pk for pk, lat, lon in sites.values_list("pk", "latitude", "longitude")
                             if nearby(point, lat, lon)])
    return public & allowed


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
        qs = WorkListing.objects.select_related("organization", "category", "created_by").annotate(application_count=Count("applications", distinct=True))
        if self.request.method == "GET" and not self.request.user.is_authenticated:
            return qs.filter(discoverable(self.request)).order_by("-created_at", "id")
        if self.request.method == "GET":
            if self.request.query_params.get("work_mode") == "onsite" and "latitude" in self.request.query_params:
                return qs.filter(discoverable(self.request)).order_by("-created_at", "id")
            return qs.filter(
                discoverable(self.request)
                | Q(organization__memberships__user=self.request.user, organization__memberships__is_active=True)
                | Q(applications__worker=self.request.user)
                | Q(assignments__worker=self.request.user)
            ).distinct().order_by("-created_at", "id")
        return qs.order_by("-created_at", "id")
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, status=WorkListing.Status.DRAFT)

class ListingDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = WorkListingSerializer
    def get_permissions(self):
        return [permissions.AllowAny()] if self.request.method == "GET" else [permissions.IsAuthenticated(), IsEmployerAccount()]
    def get_queryset(self):
        if not self.request.user.is_authenticated:
            return WorkListing.objects.filter(discoverable(self.request)).select_related("organization", "category").annotate(application_count=Count("applications", distinct=True))
        return WorkListing.objects.select_related("organization", "category").annotate(application_count=Count("applications", distinct=True)).filter(
            discoverable(self.request)
            | Q(organization__memberships__user=self.request.user, organization__memberships__is_active=True)
            | Q(applications__worker=self.request.user)
            | Q(assignments__worker=self.request.user)
        ).distinct()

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
        if listing.status != WorkListing.Status.DRAFT:
            return Response({"detail": "Only draft listings can be submitted. Work becomes visible after funding is confirmed and admin approves it."}, status=400)
        try:
            mode = daraja.payment_mode()
        except daraja.DarajaError as exc:
            return Response({"detail": str(exc)}, status=503)
        if mode == ListingEscrow.PaymentMode.MOCK:
            funded, detail = ensure_mock_funding(listing)
            if not funded:
                escrow = ListingEscrow.objects.filter(listing=listing).first()
                return Response({"detail": detail, "escrow_status": escrow.status if escrow else None, "payment_mode": mode}, status=409)
            listing.refresh_from_db()
            return Response({**WorkListingSerializer(listing, context={"request": request}).data, "detail": detail, "payment_mode": mode})
        try:
            escrow = listing.escrow
        except ListingEscrow.DoesNotExist:
            return Response({"detail": "Fund the full work budget through the configured payment method before submitting for admin review."}, status=400)
        if escrow.status != ListingEscrow.Status.HELD:
            return Response({"detail": "The M-Pesa funding callback has not confirmed the full work budget yet.", "escrow_status": escrow.status}, status=400)
        listing.status = WorkListing.Status.PENDING_REVIEW
        listing.save(update_fields=["status", "updated_at"])
        return Response(WorkListingSerializer(listing, context={"request": request}).data)


class ListingFundingView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsEmployerAccount]

    def post(self, request, pk):
        try:
            listing = WorkListing.objects.select_related("organization").get(pk=pk)
        except WorkListing.DoesNotExist:
            return Response(status=404)
        allowed = Membership.objects.filter(organization=listing.organization, user=request.user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists()
        if not allowed:
            return Response({"detail": "Organization manager access required."}, status=403)
        if listing.status != WorkListing.Status.DRAFT or listing.currency != "KES" or listing.compensation_minor < 400 or listing.compensation_minor % 100:
            return Response({"detail": "Funded work must be a draft with a budget of at least KES 4 in whole shillings."}, status=400)
        try:
            mode = daraja.payment_mode()
            supplied_phone = request.data.get("phone_number")
            if mode == ListingEscrow.PaymentMode.DARAJA:
                phone = daraja.normalize_msisdn(supplied_phone)
                if not phone:
                    raise ValueError("Enter the employer's Kenyan M-Pesa number to fund this work.")
                # Validate configuration before storing a payment intent.
                daraja._config()
            else:
                phone = ""
        except (ValueError, daraja.DarajaError) as exc:
            return Response({"detail": str(exc)}, status=503 if isinstance(exc, daraja.DarajaError) else 400)

        escrow, created = ListingEscrow.objects.get_or_create(
            listing=listing,
            defaults={"amount_minor": listing.compensation_minor, "currency": listing.currency, "employer_phone": phone, "payment_mode": mode, "status": ListingEscrow.Status.FUNDING_PENDING},
        )
        if not created:
            if escrow.payment_mode != mode:
                return Response({"detail": "This listing was started in a different payment mode. It cannot be switched safely; contact support before retrying.", "payment_mode": escrow.payment_mode, "escrow_status": escrow.status}, status=409)
            if mode == ListingEscrow.PaymentMode.MOCK and escrow.status in [ListingEscrow.Status.FUNDING_PENDING, ListingEscrow.Status.FUNDING_FAILED, ListingEscrow.Status.HELD]:
                completed, detail = ensure_mock_funding(listing)
                if not completed:
                    return Response({"detail": detail, "escrow_status": escrow.status, "payment_mode": mode}, status=409)
                listing.refresh_from_db()
                escrow.refresh_from_db()
                return Response({"listing_id": listing.pk, "escrow_status": escrow.status, "listing_status": listing.status, "payment_mode": mode, "detail": detail})
            if escrow.status in [ListingEscrow.Status.HELD, ListingEscrow.Status.PAYOUT_PENDING, ListingEscrow.Status.PAID]:
                detail = "This mock escrow was already settled; no money was transferred." if escrow.payment_mode == ListingEscrow.PaymentMode.MOCK and escrow.status == ListingEscrow.Status.PAID else "Mock funding is recorded; no money was moved." if escrow.payment_mode == ListingEscrow.PaymentMode.MOCK else "Funding is already confirmed."
                return Response({"listing_id": listing.pk, "escrow_status": escrow.status, "listing_status": listing.status, "payment_mode": escrow.payment_mode, "detail": detail})
            if escrow.status == ListingEscrow.Status.FUNDING_PENDING and escrow.checkout_request_id:
                return Response({"detail": "The M-Pesa prompt is already awaiting a result.", "escrow_status": escrow.status}, status=202)
            if escrow.status not in [ListingEscrow.Status.FUNDING_FAILED]:
                return Response({"detail": "This budget has a payment requiring reconciliation before another charge can be started.", "escrow_status": escrow.status}, status=409)
            escrow.amount_minor = listing.compensation_minor
            escrow.currency = listing.currency
            escrow.employer_phone = phone
            escrow.payment_mode = mode
            escrow.status = ListingEscrow.Status.FUNDING_PENDING
            escrow.checkout_request_id = None
            escrow.merchant_request_id = ""
            escrow.last_error = ""
            escrow.save(update_fields=["amount_minor", "currency", "employer_phone", "payment_mode", "status", "checkout_request_id", "merchant_request_id", "last_error", "updated_at"])

        if mode == ListingEscrow.PaymentMode.MOCK:
            completed, detail = ensure_mock_funding(listing)
            if not completed:
                escrow.refresh_from_db()
                return Response({"detail": detail, "escrow_status": escrow.status, "payment_mode": mode}, status=409)
            escrow.refresh_from_db()
            return Response({"listing_id": listing.pk, "escrow_status": escrow.status, "listing_status": listing.status, "payment_mode": mode, "detail": detail}, status=200)

        try:
            provider = daraja.stk_push(phone, listing.compensation_minor, listing.pk)
            if provider.get("ResponseCode") != "0" or not provider.get("CheckoutRequestID"):
                raise daraja.DarajaError(provider.get("ResponseDescription", "Daraja did not accept the funding request."))
        except daraja.DarajaError as exc:
            state = ListingEscrow.Status.REVIEW_REQUIRED if getattr(exc, "may_have_succeeded", False) else ListingEscrow.Status.FUNDING_FAILED
            ListingEscrow.objects.filter(pk=escrow.pk).update(status=state, last_error=str(exc), checkout_request_id=None, merchant_request_id="")
            return Response({"detail": str(exc), "escrow_status": state}, status=502)

        ListingEscrow.objects.filter(pk=escrow.pk).update(
            checkout_request_id=provider["CheckoutRequestID"],
            merchant_request_id=provider.get("MerchantRequestID", ""),
        )
        return Response({"listing_id": listing.pk, "escrow_status": ListingEscrow.Status.FUNDING_PENDING, "detail": "An M-Pesa prompt was sent. After payment succeeds, the work will enter the admin review queue."}, status=202)

