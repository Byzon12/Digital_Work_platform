from rest_framework import serializers


FIXED_QUALITY_SCORES = {
    "no_errors": 100,
    "minor": 75,
    "simple": 65,
    "moderate": 40,
}


def quality_score(classification, supplied_score=None):
    """Return a score allowed by DWP's shared review classification rules."""
    if classification in FIXED_QUALITY_SCORES:
        expected = FIXED_QUALITY_SCORES[classification]
        if supplied_score not in (None, "", expected, str(expected)):
            raise serializers.ValidationError({"quality_score": f"{classification.replace('_', ' ').title()} must score {expected}%."})
        return expected

    if classification not in {"human_error", "major"}:
        raise serializers.ValidationError({"classification": "Choose a supported quality error classification."})

    if isinstance(supplied_score, bool):
        raise serializers.ValidationError({"quality_score": "Choose a whole-number quality score."})
    try:
        score = int(supplied_score)
    except (TypeError, ValueError):
        raise serializers.ValidationError({"quality_score": "Choose a whole-number quality score."})
    if str(score) != str(supplied_score).strip():
        raise serializers.ValidationError({"quality_score": "Choose a whole-number quality score."})

    if classification == "human_error" and not 90 <= score <= 99:
        raise serializers.ValidationError({"quality_score": "Human errors must score from 90% through 99%."})
    if classification == "major" and not 0 <= score <= 19:
        raise serializers.ValidationError({"quality_score": "Major errors must score below 20%."})
    return score
