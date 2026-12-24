from rest_framework import serializers
from apps.marketplace.models import WorkListing
from apps.organizations.models import Membership
from .models import Application, Assignment, AssignmentEvent, Submission

class ApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Application
        fields = ["id", "listing", "worker", "proposal", "status", "created_at"]
        read_only_fields = ["id", "worker", "status", "created_at"]
    def validate_listing(self, listing):
        if listing.status != WorkListing.Status.OPEN or listing.access_mode == WorkListing.AccessMode.MANAGED:
            raise serializers.ValidationError("This listing is not accepting applications.")
        return listing

class AssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assignment
        fields = ["id", "listing", "worker", "assigned_by", "application", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "assigned_by", "status", "created_at", "updated_at"]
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
        if application and (application.listing_id != listing.id or application.worker_id != attrs["worker"].id or application.status != Application.Status.ACCEPTED):
            raise serializers.ValidationError({"application": "The accepted application must match this worker and listing."})
        return attrs

class SubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Submission
        fields = ["id", "assignment", "worker", "message", "deliverable_url", "revision_number", "created_at"]
        read_only_fields = ["id", "worker", "revision_number", "created_at"]
    def validate_assignment(self, assignment):
        if assignment.worker_id != self.context["request"].user.id:
            raise serializers.ValidationError("Only the assigned worker can submit work.")
        if assignment.status not in [Assignment.Status.ACTIVE, Assignment.Status.REVISION]:
            raise serializers.ValidationError("This assignment is not accepting a submission.")
        return assignment

class AssignmentEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssignmentEvent
        fields = ["id", "actor", "from_status", "to_status", "note", "created_at"]

