from rest_framework import serializers
from .models import Membership, Organization

class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "country_code", "is_verified", "created_at"]
        read_only_fields = ["id", "is_verified", "created_at"]

class MembershipSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    class Meta:
        model = Membership
        fields = ["id", "organization", "organization_name", "role", "is_active", "created_at"]
        read_only_fields = fields

