from math import radians, sin, cos, asin, sqrt, isfinite

from rest_framework.exceptions import ValidationError


def coordinates(data):
    try:
        lat, lon = (float(data[key]) for key in ("latitude", "longitude"))
        if isfinite(lat) and isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180:
            return lat, lon
    except (KeyError, ValueError, TypeError, OverflowError):
        pass
    raise ValidationError("A valid current location is required.")


def distance_metres(point, lat, lon):
    if lat is None or lon is None:
        return float("inf")
    a, b = map(radians, point)
    c, d = radians(lat), radians(lon)
    h = sin((a-c)/2)**2 + cos(a)*cos(c)*sin((b-d)/2)**2
    return 2 * 6371000 * asin(sqrt(min(1, h)))


def nearby(point, lat, lon):
    return distance_metres(point, lat, lon) <= 500


def require_nearby(data, listing):
    if not nearby(coordinates(data), listing.latitude, listing.longitude):
        raise ValidationError("You must be within 500 metres of the workplace.")
