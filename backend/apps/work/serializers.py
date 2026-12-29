from rest_framework import serializers
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from apps.marketplace.models import WorkListing
from apps.marketplace.device_requirements import DEVICE_LABELS, device_eligibility
from apps.organizations.models import Membership
from apps.finance import daraja
from apps.finance.models import ListingEscrow
from .models import Application, Assignment, AssignmentEvent, Submission, SubmissionReview, ReturnedWorkCase, ReturnedWorkEvent, TaskingAttachment, TaskingWorkspace, TaskingActivityEvent
from .terms import snapshot_listing_terms

class ApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Application
        fields = ["id", "listing", "worker", "proposal", "available_devices", "status", "created_at"]
        read_only_fields = ["id", "worker", "status", "created_at"]
    def validate_listing(self, listing):
        if listing.status != WorkListing.Status.OPEN or listing.access_mode == WorkListing.AccessMode.MANAGED:
            raise serializers.ValidationError("This listing is not accepting applications.")
        request = self.context.get("request")
        if request and request.user.is_authenticated and Application.objects.filter(listing=listing, worker=request.user).exists():
            raise serializers.ValidationError("You already applied for this opportunity.")
        try:
            if listing.escrow.status != ListingEscrow.Status.HELD:
                raise serializers.ValidationError("This listing's budget is not available for applications.")
        except ListingEscrow.DoesNotExist:
            raise serializers.ValidationError("This listing has no verified work-budget escrow.")
        return listing

    def validate_available_devices(self, devices):
        if not isinstance(devices, list) or any(not isinstance(item, str) or item not in DEVICE_LABELS for item in devices):
            raise serializers.ValidationError("Choose available devices from the supported equipment list.")
        if len(set(devices)) != len(devices):
            raise serializers.ValidationError("Each available device may be selected once.")
        return devices

    def validate(self, attrs):
        listing = attrs.get("listing")
        devices = attrs.get("available_devices", [])
        if listing:
            eligibility = device_eligibility(listing.device_requirements, devices)
            if not eligibility["eligible"]:
                missing = [DEVICE_LABELS[item] for item in eligibility["missing_mandatory"]]
                missing.extend("one of: " + ", ".join(DEVICE_LABELS[item] for item in group) for group in eligibility["missing_alternatives"])
                raise serializers.ValidationError({"available_devices": "You do not meet these device requirements: " + "; ".join(missing)})
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                listing = WorkListing.objects.select_for_update().get(pk=validated_data["listing"].pk)
                if listing.status != WorkListing.Status.OPEN:
                    raise serializers.ValidationError({"listing": "This listing is no longer accepting applications."})
                if listing.work_mode == "onsite":
                    from apps.marketplace.proximity import require_nearby
                    require_nearby(self.initial_data, listing)
                if listing.max_applicants is not None:
                    existing = Application.objects.filter(listing=listing).count()
                    if existing >= listing.max_applicants:
                        listing.status = WorkListing.Status.CLOSED
                        listing.close_reason = WorkListing.CloseReason.CAPACITY
                        listing.save(update_fields=["status", "close_reason", "updated_at"])
                        full = True
                        application = None
                    else:
                        full = False
                else:
                    full = False
                if not full:
                    validated_data["listing"] = listing
                    application = super().create(validated_data)
                    if listing.max_applicants is not None and Application.objects.filter(listing=listing).count() >= listing.max_applicants:
                        listing.status = WorkListing.Status.CLOSED
                        listing.close_reason = WorkListing.CloseReason.CAPACITY
                        listing.save(update_fields=["status", "close_reason", "updated_at"])
            if full:
                raise serializers.ValidationError({"listing": "This opportunity has reached its applicant capacity."})
            return application
        except IntegrityError as exc:
            if Application.objects.filter(
                listing=validated_data["listing"], worker=validated_data["worker"]
            ).exists():
                raise serializers.ValidationError({"listing": "You already applied for this opportunity."}) from exc
            raise

class AssignmentSerializer(serializers.ModelSerializer):
    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if (instance.listing.work_mode == "onsite" and instance.status not in ("active", "revision")
                and getattr(getattr(request, "user", None), "id", None) == instance.worker_id):
            private = {"latitude", "longitude", "address", "building", "instructions"}
            data["terms_snapshot"] = {key: value for key, value in (instance.terms_snapshot or {}).items()
                                      if key not in private}
        return data

    work_mode = serializers.CharField(source="listing.work_mode", read_only=True)
    attendance = serializers.SerializerMethodField()

    def get_attendance(self, job):
        return [{"id": s.pk, "started_at": s.started_at, "ended_at": s.ended_at}
                for s in job.attendance.all()] if job.listing.work_mode == "onsite" else []

    worker_available_devices = serializers.ListField(child=serializers.CharField(), required=False, write_only=True)
    worker_amount_minor = serializers.SerializerMethodField()
    platform_fee_minor = serializers.SerializerMethodField()
    payout_phone = serializers.SerializerMethodField()
    payment_mode = serializers.SerializerMethodField()
    consent_status = serializers.SerializerMethodField()
    active_time_seconds = serializers.SerializerMethodField()
    return_reason = serializers.SerializerMethodField()
    return_case = serializers.SerializerMethodField()
    class Meta:
        model = Assignment
        fields = ["id", "listing", "worker", "assigned_by", "travel_state", "arrived_at", "application", "worker_available_devices", "work_mode", "attendance", "status", "payment_status", "payment_reference", "payment_mode", "worker_amount_minor", "platform_fee_minor", "terms_snapshot", "payout_phone", "consent_status", "active_time_seconds", "return_reason", "return_case", "payment_updated_at", "payment_updated_by", "created_at", "updated_at"]
        read_only_fields = ["id", "assigned_by", "travel_state", "arrived_at", "status", "payment_status", "payment_reference", "terms_snapshot", "payment_updated_at", "payment_updated_by", "created_at", "updated_at"]

    def get_worker_amount_minor(self, assignment):
        return assignment.worker_amount_minor

    def get_platform_fee_minor(self, assignment):
        return assignment.platform_fee_minor

    def get_payout_phone(self, assignment):
        request = self.context.get("request")
        if request is None or request.user.id != assignment.worker_id:
            return ""
        return assignment.payout_phone or (assignment.application.payout_phone if assignment.application_id else "")

    def get_payment_mode(self, assignment):
        try:
            return assignment.listing.escrow.payment_mode
        except ListingEscrow.DoesNotExist:
            return None

    def _tasking(self, assignment):
        try:
            return assignment.tasking
        except TaskingWorkspace.DoesNotExist:
            return None

    def get_consent_status(self, assignment):
        state = self._tasking(assignment)
        return state.consent_status if state else TaskingWorkspace.ConsentStatus.PENDING

    def get_active_time_seconds(self, assignment):
        if assignment.listing.work_mode == "onsite":
            from .attendance import seconds
            return seconds(assignment)
        state = self._tasking(assignment)
        return state.active_time_seconds if state else 0

    def get_return_reason(self, assignment):
        state = self._tasking(assignment)
        return state.return_reason if state else ""

    def get_return_case(self, assignment):
        try:
            case = assignment.return_case
        except ReturnedWorkCase.DoesNotExist:
            return None
        return ReturnedWorkCaseSerializer(case, context=self.context).data
    def validate(self, attrs):
        listing = attrs["listing"]
        if listing.work_mode == "onsite":
            raise serializers.ValidationError("Accept a nearby worker's application to assign on-site work.")
        user = self.context["request"].user
        if not Membership.objects.filter(organization=listing.organization, user=user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists():
            raise serializers.ValidationError("Only organization owners and managers can assign work.")
        if listing.status != WorkListing.Status.OPEN:
            raise serializers.ValidationError({"listing": "Only open listings can be assigned."})
        if listing.access_mode == WorkListing.AccessMode.APPLICATION:
            raise serializers.ValidationError({"listing": "This listing only accepts worker applications."})
        application = attrs.get("application")
        if not application:
            raise serializers.ValidationError({"application": "Accept a worker application. The worker adds their M-Pesa payout number before submitting work."})
        if application and (application.listing_id != listing.id or application.worker_id != attrs["worker"].id or application.status != Application.Status.ACCEPTED):
            raise serializers.ValidationError({"application": "The accepted application must match this worker and listing."})
        devices = attrs.get("worker_available_devices", application.available_devices if application else [])
        if any(device not in DEVICE_LABELS for device in devices):
            raise serializers.ValidationError({"worker_available_devices": "Choose supported equipment types."})
        if not device_eligibility(listing.device_requirements, devices)["eligible"]:
            raise serializers.ValidationError({"worker_available_devices": "The worker does not meet this listing's device requirements."})
        assigned_count = Assignment.objects.filter(listing=listing).exclude(status__in=[Assignment.Status.RETURNED, Assignment.Status.CANCELLED, Assignment.Status.REJECTED]).count()
        if assigned_count >= listing.required_workers:
            raise serializers.ValidationError({"listing": "The required worker headcount has already been reached."})
        return attrs

    def create(self, validated_data):
        devices = validated_data.pop("worker_available_devices", None)
        application = validated_data.get("application")
        if devices is None:
            devices = application.available_devices if application else []
        validated_data["terms_snapshot"] = snapshot_listing_terms(validated_data["listing"], worker_devices=devices)
        return super().create(validated_data)

class SubmissionSerializer(serializers.ModelSerializer):
    payout_phone = serializers.CharField(max_length=20, required=False, allow_blank=True, write_only=True)
    attachment_ids = serializers.PrimaryKeyRelatedField(queryset=TaskingAttachment.objects.all(), many=True, required=False, write_only=True)
    files = serializers.SerializerMethodField()
    review = serializers.SerializerMethodField()
    class Meta:
        model = Submission
        fields = ["id", "assignment", "worker", "message", "deliverable_url", "revision_number", "created_at", "payout_phone", "attachment_ids", "files", "review"]
        read_only_fields = ["id", "worker", "revision_number", "created_at"]
        validators = []

    def get_files(self, submission):
        request = self.context.get("request")
        return [{
            "id": item.id,
            "file_name": item.file_name,
            "content_type": item.content_type,
            "size_bytes": item.size_bytes,
            "download_url": request.build_absolute_uri(f"/api/v1/tasking-attachments/{item.id}/download/") if request else f"/api/v1/tasking-attachments/{item.id}/download/",
        } for item in submission.attachments.all()]

    def get_review(self, submission):
        try:
            review = submission.review
        except SubmissionReview.DoesNotExist:
            return None
        return SubmissionReviewSerializer(review, context=self.context).data

    def validate_assignment(self, assignment):
        if assignment.worker_id != self.context["request"].user.id:
            raise serializers.ValidationError("Only the assigned worker can submit work.")
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION]:
            raise serializers.ValidationError("This assignment is not accepting a submission.")
        try:
            consented = assignment.tasking.consent_status == TaskingWorkspace.ConsentStatus.ACCEPTED
        except TaskingWorkspace.DoesNotExist:
            consented = False
        if not consented and assignment.listing.work_mode != "onsite":
            raise serializers.ValidationError("Accept the task consent before submitting work.")
        return assignment

    def validate(self, attrs):
        assignment = attrs["assignment"]
        attachments = attrs.get("attachment_ids", [])
        if any(item.assignment_id != assignment.id or item.uploaded_by_id != self.context["request"].user.id for item in attachments):
            raise serializers.ValidationError({"attachment_ids": "Each file must belong to this assignment and be uploaded by you."})
        supplied = attrs.pop("payout_phone", "").strip()
        existing = assignment.payout_phone or (assignment.application.payout_phone if assignment.application_id else "")
        try:
            escrow = assignment.listing.escrow
        except ListingEscrow.DoesNotExist as exc:
            raise serializers.ValidationError({"assignment": "This work has no funding record."}) from exc
        candidate = supplied or existing
        if escrow.payment_mode == ListingEscrow.PaymentMode.MOCK:
            phone = ""
        else:
            try:
                phone = daraja.normalize_msisdn(candidate)
            except ValueError as exc:
                raise serializers.ValidationError({"payout_phone": str(exc)}) from exc
        attrs["_validated_payout_phone"] = phone
        return attrs

    def create(self, validated_data):
        attachments = validated_data.pop("attachment_ids", [])
        payout_phone = validated_data.pop("_validated_payout_phone")
        assignment = validated_data["assignment"]
        if assignment.payout_phone != payout_phone:
            assignment.payout_phone = payout_phone
            assignment.save(update_fields=["payout_phone", "updated_at"])
        submission = super().create(validated_data)
        submission.attachments.set(attachments)
        return submission


class TaskingAttachmentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()
    class Meta:
        model = TaskingAttachment
        fields = ["id", "file_name", "content_type", "size_bytes", "created_at", "download_url"]

    def get_download_url(self, attachment):
        request = self.context.get("request")
        path = f"/api/v1/tasking-attachments/{attachment.id}/download/"
        return request.build_absolute_uri(path) if request else path


class TaskingActivityEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskingActivityEvent
        fields = ["id", "event_type", "details", "created_at"]

class AssignmentEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssignmentEvent
        fields = ["id", "actor", "from_status", "to_status", "note", "created_at"]


class SubmissionReviewSerializer(serializers.ModelSerializer):
    bonus_payment = serializers.SerializerMethodField()

    class Meta:
        model = SubmissionReview
        fields = ["id", "submission", "assignment", "reviewer", "classification", "quality_score", "decision", "feedback", "created_at", "bonus_payment"]
        read_only_fields = fields

    def get_bonus_payment(self, review):
        try:
            payment = review.bonus_payment
        except ObjectDoesNotExist:
            return None
        return {
            "gross_amount_minor": payment.gross_amount_minor,
            "platform_fee_minor": payment.platform_fee_minor,
            "worker_amount_minor": payment.worker_amount_minor,
            "status": payment.status,
            "payment_reference": payment.payment_reference,
        }


class ReturnedWorkEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReturnedWorkEvent
        fields = ["id", "actor", "action", "message", "created_at"]


class ReturnedWorkCaseSerializer(serializers.ModelSerializer):
    events = ReturnedWorkEventSerializer(many=True, read_only=True)
    saved_progress = serializers.SerializerMethodField()

    class Meta:
        model = ReturnedWorkCase
        fields = ["id", "assignment", "reason", "status", "employer_notes", "created_at", "updated_at", "events", "saved_progress"]
        read_only_fields = fields

    def get_saved_progress(self, case):
        try:
            return case.assignment.tasking.draft
        except TaskingWorkspace.DoesNotExist:
            return {}

