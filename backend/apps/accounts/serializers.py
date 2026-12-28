import re

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from .models import InAppNotification, User

DEFAULT_PREFERENCES = {
    "theme": "system",
    "language": "en",
    "timezone": "Africa/Nairobi",
    "profile_visibility": "platform",
    "discoverable": True,
    "notifications": {
        "applications": True,
        "assignments": True,
        "messages": True,
        "payments": True,
        "product_updates": False,
    },
}


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "display_name", "phone_number", "account_type", "preferences", "date_joined"]
        read_only_fields = ["id", "username", "account_type", "date_joined"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        stored = instance.preferences if isinstance(instance.preferences, dict) else {}
        preferences = {**DEFAULT_PREFERENCES, **stored}
        preferences["notifications"] = {
            **DEFAULT_PREFERENCES["notifications"],
            **(stored.get("notifications") if isinstance(stored.get("notifications"), dict) else {}),
        }
        data["preferences"] = preferences
        return data

    def validate_email(self, value):
        return value.strip().lower()

    def validate_phone_number(self, value):
        value = value.strip()
        if value and not re.fullmatch(r"[0-9+() -]{7,32}", value):
            raise serializers.ValidationError("Enter a valid phone number.")
        return value

    def validate_preferences(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Preferences must be an object.")
        allowed = {"theme", "language", "timezone", "profile_visibility", "discoverable", "notifications"}
        unknown = set(value) - allowed
        if unknown:
            raise serializers.ValidationError(f"Unsupported preferences: {', '.join(sorted(unknown))}.")
        current = self.to_representation(self.instance)["preferences"] if self.instance else DEFAULT_PREFERENCES
        merged = {**current, **value}
        choices = {
            "theme": ({"system", "light", "dark"}, "Choose system, light, or dark."),
            "language": ({"en", "sw"}, "Choose English or Kiswahili."),
            "timezone": ({"Africa/Nairobi", "UTC"}, "Choose Africa/Nairobi or UTC."),
            "profile_visibility": ({"public", "platform", "private"}, "Choose public, platform, or private."),
        }
        for field, (allowed_values, message) in choices.items():
            if not isinstance(merged[field], str) or merged[field] not in allowed_values:
                raise serializers.ValidationError({field: message})
        if not isinstance(merged["discoverable"], bool):
            raise serializers.ValidationError({"discoverable": "This preference must be true or false."})
        if "notifications" in value:
            notifications = value["notifications"]
            if not isinstance(notifications, dict):
                raise serializers.ValidationError({"notifications": "Notifications must be an object."})
            known = set(DEFAULT_PREFERENCES["notifications"])
            if set(notifications) - known or any(not isinstance(flag, bool) for flag in notifications.values()):
                raise serializers.ValidationError({"notifications": "Choose valid notification switches."})
            merged["notifications"] = {**current["notifications"], **notifications}
        return merged

class RegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=10)
    class Meta:
        model = User
        fields = ["id", "username", "email", "password", "first_name", "last_name", "display_name", "account_type"]
        read_only_fields = ["id"]
    def validate_email(self, value):
        return value.strip().lower()
    def validate_password(self, value):
        validate_password(value)
        return value
    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, min_length=10, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, min_length=10, trim_whitespace=False)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Current password is incorrect."})
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "The new passwords do not match."})
        if user.check_password(attrs["new_password"]):
            raise serializers.ValidationError({"new_password": "Choose a password you have not been using."})
        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"new_password": error.messages}) from error
        return attrs


class InAppNotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = InAppNotification
        fields = ["id", "category", "title", "message", "source_key", "is_read", "read_at", "created_at"]
        read_only_fields = fields

