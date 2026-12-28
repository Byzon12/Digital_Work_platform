from rest_framework import serializers


DEVICE_LABELS = {
    "desktop": "Desktop computer",
    "laptop": "Laptop",
    "android_phone": "Android smartphone",
    "iphone": "iPhone",
    "tablet": "Tablet",
    "webcam": "Webcam",
    "microphone": "Microphone",
    "headphones": "Headphones",
    "external_monitor": "External monitor",
    "stable_internet": "Stable internet connection",
}


def validate_device_requirements(value):
    if value in (None, ""):
        return {"mandatory": [], "alternatives": [], "optional": []}
    if not isinstance(value, dict):
        raise serializers.ValidationError("Device requirements must be an object.")
    if set(value) - {"mandatory", "alternatives", "optional"}:
        raise serializers.ValidationError("Device requirements contain an unsupported field.")

    mandatory = value.get("mandatory", [])
    optional = value.get("optional", [])
    alternatives = value.get("alternatives", [])
    if not isinstance(mandatory, list) or not isinstance(optional, list) or not isinstance(alternatives, list):
        raise serializers.ValidationError("Mandatory, optional, and alternative device requirements must be lists.")
    if any(not isinstance(item, str) or item not in DEVICE_LABELS for item in mandatory + optional):
        raise serializers.ValidationError("Choose a supported device or equipment type.")
    if len(set(mandatory)) != len(mandatory) or len(set(optional)) != len(optional):
        raise serializers.ValidationError("A device cannot be listed more than once in the same requirement group.")
    if set(mandatory) & set(optional):
        raise serializers.ValidationError("A device cannot be both mandatory and optional.")
    seen = set(mandatory) | set(optional)
    normalized_groups = []
    for group in alternatives:
        if not isinstance(group, list) or len(group) < 2:
            raise serializers.ValidationError("Each alternative group must contain at least two devices.")
        if any(not isinstance(item, str) or item not in DEVICE_LABELS for item in group):
            raise serializers.ValidationError("Alternative groups must use supported device types.")
        if len(set(group)) != len(group) or seen.intersection(group):
            raise serializers.ValidationError("Devices must be unique across mandatory, optional, and alternative groups.")
        seen.update(group)
        normalized_groups.append(group)
    return {"mandatory": mandatory, "alternatives": normalized_groups, "optional": optional}


def device_eligibility(requirements, available_devices):
    requirements = validate_device_requirements(requirements)
    available = set(available_devices or [])
    missing_mandatory = [item for item in requirements["mandatory"] if item not in available]
    missing_alternatives = [group for group in requirements["alternatives"] if not available.intersection(group)]
    return {
        "eligible": not missing_mandatory and not missing_alternatives,
        "missing_mandatory": missing_mandatory,
        "missing_alternatives": missing_alternatives,
    }
