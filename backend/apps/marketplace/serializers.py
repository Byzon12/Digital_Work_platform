from rest_framework import serializers
from django.core.exceptions import ObjectDoesNotExist
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.db.models import Count
from apps.organizations.models import Membership
from apps.work.models import Assignment
from .device_requirements import validate_device_requirements
from .models import Category, WorkListing

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]

class WorkListingSerializer(serializers.ModelSerializer):
    site_confirmed = serializers.BooleanField(write_only=True, required=False)
    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if instance.work_mode == "onsite":
            user = getattr(request, "user", None)
            if not (getattr(user, "account_type", None) == "employer" and
                    Membership.objects.filter(user=user, organization_id=instance.organization_id,
                                              is_active=True, role__in=["owner", "manager"]).exists()):
                for name in ("latitude", "longitude", "address", "building", "instructions"):
                    data.pop(name, None)
                if request and "latitude" in request.query_params:
                    from .proximity import coordinates, distance_metres
                    distance = distance_metres(coordinates(request.query_params), instance.latitude, instance.longitude)
                    if distance <= 500:
                        data["distance_band_m"] = max(100, int((distance + 99.999) // 100) * 100)
        return data

    organization_name = serializers.CharField(source="organization.name", read_only=True)
    created_by = serializers.PrimaryKeyRelatedField(read_only=True)
    escrow_status = serializers.SerializerMethodField()
    escrow_payment_mode = serializers.SerializerMethodField()
    application_count = serializers.SerializerMethodField()
    remaining_applicant_slots = serializers.SerializerMethodField()
    class Meta:
        model = WorkListing
        fields = ["id", "organization", "organization_name", "created_by", "category", "title", "description", "requirements", "task_guidelines", "compensation_minor", "per_worker_budget_minor", "performance_bonus_budget_minor", "payment_model", "hourly_rate_minor", "estimated_duration_hours", "max_payable_hours", "tracking_method", "allow_copy", "allow_paste", "max_applicants", "required_workers", "device_requirements", "currency", "access_mode", "work_mode", "site_confirmed", "latitude", "longitude", "address", "building", "instructions", "location", "deadline", "status", "close_reason", "application_count", "remaining_applicant_slots", "escrow_status", "escrow_payment_mode", "created_at", "updated_at"]
        read_only_fields = ["id", "created_by", "status", "close_reason", "per_worker_budget_minor", "application_count", "remaining_applicant_slots", "created_at", "updated_at"]
        extra_kwargs = {"compensation_minor": {"required": False}}

    def get_escrow_status(self, listing):
        try:
            return listing.escrow.status
        except ObjectDoesNotExist:
            return None

    def get_escrow_payment_mode(self, listing):
        try:
            return listing.escrow.payment_mode
        except ObjectDoesNotExist:
            return None

    def get_application_count(self, listing):
        count = getattr(listing, "application_count", None)
        return count if count is not None else listing.applications.count()

    def get_remaining_applicant_slots(self, listing):
        if listing.max_applicants is None:
            return None
        return max(0, listing.max_applicants - self.get_application_count(listing))
    def validate(self, attrs):
        request = self.context["request"]
        confirmed = attrs.pop("site_confirmed", False)
        private = {"latitude", "longitude", "address", "building", "instructions"}
        if attrs.get("work_mode", getattr(self.instance, "work_mode", None)) == "onsite":
            if (not self.instance or private.intersection(attrs) or self.instance.work_mode != "onsite") and not confirmed:
                raise serializers.ValidationError("Confirm the actual worksite location.")
            if attrs.get("access_mode", getattr(self.instance, "access_mode", None)) == "managed":
                raise serializers.ValidationError("On-site work requires nearby applications.")
            from .proximity import coordinates
            coordinates({k: attrs.get(k, getattr(self.instance, k, None)) for k in ("latitude", "longitude")})
            if attrs.get("tracking_method", getattr(self.instance, "tracking_method", "active_time")) != "active_time":
                raise serializers.ValidationError("On-site hourly work uses recorded attendance.")
        elif private.intersection(attrs) or (self.instance and self.instance.work_mode == "onsite"):
            attrs.update(latitude=None, longitude=None, address="", building="", instructions="")
        org = attrs.get("organization", getattr(self.instance, "organization", None))
        if org and not Membership.objects.filter(organization=org, user=request.user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists():
            raise serializers.ValidationError({"organization": "You need an active owner or manager membership."})
        # Recruitment edits must not recompute or backfill funded terms.
        if self.instance and self.partial and set(attrs) == {"max_applicants"}:
            return attrs
        if self.instance and self.instance.status == WorkListing.Status.OPEN and attrs.get("status") == WorkListing.Status.DRAFT:
            raise serializers.ValidationError({"status": "Use the listing lifecycle action to close or pause published work."})
        payment_model = attrs.get("payment_model", getattr(self.instance, "payment_model", WorkListing.PaymentModel.FIXED))
        hourly_rate_minor = attrs.get("hourly_rate_minor", getattr(self.instance, "hourly_rate_minor", None))
        estimated_hours = attrs.get("estimated_duration_hours", getattr(self.instance, "estimated_duration_hours", None))
        maximum_hours = attrs.get("max_payable_hours", getattr(self.instance, "max_payable_hours", None))
        workers_required = attrs.get("required_workers", getattr(self.instance, "required_workers", 1))
        max_applicants = attrs.get("max_applicants", getattr(self.instance, "max_applicants", None))
        bonus_budget = attrs.get("performance_bonus_budget_minor", getattr(self.instance, "performance_bonus_budget_minor", 0))
        tracking_method = attrs.get("tracking_method", getattr(self.instance, "tracking_method", WorkListing.TrackingMethod.ACTIVE_TIME))
        if estimated_hours is None and payment_model == WorkListing.PaymentModel.FIXED:
            estimated_hours = Decimal("1")
            attrs["estimated_duration_hours"] = estimated_hours
        if maximum_hours is None and payment_model == WorkListing.PaymentModel.FIXED:
            maximum_hours = estimated_hours
            attrs["max_payable_hours"] = maximum_hours
        if estimated_hours is None or estimated_hours <= 0:
            raise serializers.ValidationError({"estimated_duration_hours": "Enter an estimated duration greater than zero hours."})
        if maximum_hours is None or maximum_hours <= 0:
            raise serializers.ValidationError({"max_payable_hours": "Enter a maximum payable duration greater than zero hours."})
        if estimated_hours > maximum_hours:
            raise serializers.ValidationError({"estimated_duration_hours": "Estimated duration cannot exceed maximum payable hours."})
        if workers_required < 1:
            raise serializers.ValidationError({"required_workers": "At least one worker must be required."})
        if max_applicants is not None and max_applicants < workers_required:
            raise serializers.ValidationError({"max_applicants": "Applicant capacity must be at least the required worker headcount."})
        if bonus_budget < 0:
            raise serializers.ValidationError({"performance_bonus_budget_minor": "The performance bonus reserve cannot be negative."})
        if payment_model == WorkListing.PaymentModel.HOURLY:
            if not hourly_rate_minor or hourly_rate_minor <= 0:
                raise serializers.ValidationError({"hourly_rate_minor": "Enter a positive hourly rate."})
            per_worker_budget = (Decimal(hourly_rate_minor) * maximum_hours).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            attrs["per_worker_budget_minor"] = int(per_worker_budget)
            attrs["compensation_minor"] = int((per_worker_budget + bonus_budget) * workers_required)
        elif payment_model == WorkListing.PaymentModel.FIXED:
            supplied_budget = attrs.get("compensation_minor", getattr(self.instance, "compensation_minor", None))
            if supplied_budget is None or supplied_budget <= 0:
                raise serializers.ValidationError({"compensation_minor": "Enter a positive fixed project budget."})
            if self.instance:
                per_worker_budget = self.instance.per_worker_budget_minor or int(Decimal(supplied_budget) / Decimal(workers_required))
                attrs["compensation_minor"] = supplied_budget
            else:
                per_worker_budget = supplied_budget
                attrs["compensation_minor"] = (supplied_budget + bonus_budget) * workers_required
            attrs["per_worker_budget_minor"] = per_worker_budget
            attrs["hourly_rate_minor"] = None
        else:
            raise serializers.ValidationError({"payment_model": "Choose hourly or fixed-price payment."})
        if tracking_method not in WorkListing.TrackingMethod.values:
            raise serializers.ValidationError({"tracking_method": "Choose active-time tracking or agreed task duration."})
        final_budget_minor = attrs.get("compensation_minor", getattr(self.instance, "compensation_minor", 0))
        if attrs.get("currency", getattr(self.instance, "currency", "KES")) == "KES" and final_budget_minor % 100:
            raise serializers.ValidationError({"compensation_minor": "The funded KES budget must be a whole shilling amount."})
        if "device_requirements" in attrs:
            attrs["device_requirements"] = validate_device_requirements(attrs["device_requirements"])
        if self.instance:
            application_count = self.instance.applications.count()
            if max_applicants is not None and max_applicants < application_count:
                raise serializers.ValidationError({"max_applicants": "Capacity cannot be lower than the number of applications already received."})
            try:
                escrow = self.instance.escrow
            except ObjectDoesNotExist:
                escrow = None
            if escrow and escrow.status != "funding_failed":
                protected_fields = {"required_workers", "device_requirements", "performance_bonus_budget_minor", "payment_model", "hourly_rate_minor", "estimated_duration_hours", "max_payable_hours", "tracking_method", "allow_copy", "allow_paste", "currency", "organization", "category", "title", "description", "requirements", "task_guidelines", "deadline", "work_mode", "latitude", "longitude", "address", "building", "instructions", "location", "access_mode"}
                changed = [name for name in protected_fields if name in attrs and getattr(self.instance, name) != attrs[name]]
                if changed:
                    raise serializers.ValidationError("Funded work conditions cannot be changed after funding. Increase applicant capacity using the recruitment controls.")
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        if set(validated_data) == {"max_applicants"}:
            # Serialize against incoming applications before closing or reopening.
            instance = WorkListing.objects.select_for_update().get(pk=instance.pk)
            cap = validated_data["max_applicants"]
            minimum = max(instance.required_workers, instance.applications.count())
            if cap is not None and cap < minimum:
                raise serializers.ValidationError({"max_applicants": f"Choose at least {minimum} or leave blank for no cap."})
        max_applicants = validated_data.get("max_applicants", instance.max_applicants)
        recruitment_can_continue = max_applicants is None or max_applicants > instance.applications.count()
        if instance.close_reason in [WorkListing.CloseReason.CAPACITY, WorkListing.CloseReason.HEADCOUNT] and recruitment_can_continue:
            active_assignments = instance.assignments.exclude(status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED]).count()
            if active_assignments < instance.required_workers:
                try:
                    funded = instance.escrow.status == "held"
                except ObjectDoesNotExist:
                    funded = False
                if funded:
                    validated_data["status"] = WorkListing.Status.OPEN
                    validated_data["close_reason"] = ""
        updated = super().update(instance, validated_data)
        if updated.status == WorkListing.Status.OPEN and updated.max_applicants is not None and updated.applications.count() >= updated.max_applicants:
            updated.status = WorkListing.Status.CLOSED
            updated.close_reason = WorkListing.CloseReason.CAPACITY
            updated.save(update_fields=["status", "close_reason", "updated_at"])
        return updated

