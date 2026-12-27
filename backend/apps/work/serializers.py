from rest_framework import serializers
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from apps.marketplace.models import WorkListing
from apps.organizations.models import Membership
from apps.finance import daraja
from apps.finance.models import ListingEscrow
from .models import Application, Assignment, AssignmentEvent, Submission, TaskingAttachment, TaskingWorkspace, TaskingActivityEvent

class ApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Application
        fields = ["id", "listing", "worker", "proposal", "status", "created_at"]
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

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError as exc:
            if Application.objects.filter(
                listing=validated_data["listing"], worker=validated_data["worker"]
            ).exists():
                raise serializers.ValidationError({"listing": "You already applied for this opportunity."}) from exc
            raise

class AssignmentSerializer(serializers.ModelSerializer):
    worker_amount_minor = serializers.SerializerMethodField()
    platform_fee_minor = serializers.SerializerMethodField()
    payout_phone = serializers.SerializerMethodField()
    payment_mode = serializers.SerializerMethodField()
    consent_status = serializers.SerializerMethodField()
    active_time_seconds = serializers.SerializerMethodField()
    return_reason = serializers.SerializerMethodField()
    class Meta:
        model = Assignment
        fields = ["id", "listing", "worker", "assigned_by", "application", "status", "payment_status", "payment_reference", "payment_mode", "worker_amount_minor", "platform_fee_minor", "payout_phone", "consent_status", "active_time_seconds", "return_reason", "payment_updated_at", "payment_updated_by", "created_at", "updated_at"]
        read_only_fields = ["id", "assigned_by", "status", "payment_status", "payment_reference", "payment_updated_at", "payment_updated_by", "created_at", "updated_at"]

    def get_worker_amount_minor(self, assignment):
        try:
            return assignment.listing.escrow.worker_amount_minor
        except ObjectDoesNotExist:
            return 0

    def get_platform_fee_minor(self, assignment):
        try:
            return assignment.listing.escrow.platform_fee_minor
        except ObjectDoesNotExist:
            return 0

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
        state = self._tasking(assignment)
        return state.active_time_seconds if state else 0

    def get_return_reason(self, assignment):
        state = self._tasking(assignment)
        return state.return_reason if state else ""
    def validate(self, attrs):
        listing = attrs["listing"]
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
        return attrs

class SubmissionSerializer(serializers.ModelSerializer):
    payout_phone = serializers.CharField(max_length=20, required=False, allow_blank=True, write_only=True)
    attachment_ids = serializers.PrimaryKeyRelatedField(queryset=TaskingAttachment.objects.all(), many=True, required=False, write_only=True)
    files = serializers.SerializerMethodField()
    class Meta:
        model = Submission
        fields = ["id", "assignment", "worker", "message", "deliverable_url", "revision_number", "created_at", "payout_phone", "attachment_ids", "files"]
        read_only_fields = ["id", "worker", "revision_number", "created_at"]

    def get_files(self, submission):
        request = self.context.get("request")
        return [{
            "id": item.id,
            "file_name": item.file_name,
            "content_type": item.content_type,
            "size_bytes": item.size_bytes,
            "download_url": request.build_absolute_uri(f"/api/v1/tasking-attachments/{item.id}/download/") if request else f"/api/v1/tasking-attachments/{item.id}/download/",
        } for item in submission.attachments.all()]

    def validate_assignment(self, assignment):
        if assignment.worker_id != self.context["request"].user.id:
            raise serializers.ValidationError("Only the assigned worker can submit work.")
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION]:
            raise serializers.ValidationError("This assignment is not accepting a submission.")
        try:
            consented = assignment.tasking.consent_status == TaskingWorkspace.ConsentStatus.ACCEPTED
        except TaskingWorkspace.DoesNotExist:
            consented = False
        if not consented:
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

