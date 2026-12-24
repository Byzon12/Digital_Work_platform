from rest_framework import serializers
from apps.organizations.models import Membership
from .models import Category, WorkListing

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]

class WorkListingSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    created_by = serializers.PrimaryKeyRelatedField(read_only=True)
    class Meta:
        model = WorkListing
        fields = ["id", "organization", "organization_name", "created_by", "category", "title", "description", "requirements", "compensation_minor", "currency", "access_mode", "work_mode", "location", "deadline", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "created_by", "status", "created_at", "updated_at"]
    def validate(self, attrs):
        request = self.context["request"]
        org = attrs.get("organization", getattr(self.instance, "organization", None))
        if org and not Membership.objects.filter(organization=org, user=request.user, is_active=True, role__in=[Membership.Role.OWNER, Membership.Role.MANAGER]).exists():
            raise serializers.ValidationError({"organization": "You need an active owner or manager membership."})
        if self.instance and self.instance.status == WorkListing.Status.OPEN and attrs.get("status") == WorkListing.Status.DRAFT:
            raise serializers.ValidationError({"status": "Use the listing lifecycle action to close or pause published work."})
        return attrs

