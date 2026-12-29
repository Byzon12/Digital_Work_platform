"""One-shot geocoding and routing. Never persist or log a route origin."""
import json
import os
from urllib.request import Request, urlopen

from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView
from apps.accounts.permissions import IsEmployerAccount, IsWorkerAccount
from .proximity import coordinates


class LocationThrottle(UserRateThrottle):
    scope = "location"
    rate = "20/min"


class Unavailable(APIException):
    status_code = 503
    default_detail = "Maps service unavailable. Use device GPS or open Google Maps."


def google(url, payload, fields):
    key = os.getenv("GOOGLE_MAPS_SERVER_KEY")
    if not key:
        raise Unavailable()
    req = Request(url, data=json.dumps(payload).encode() if payload is not None else None, headers={
        "Content-Type": "application/json", "X-Goog-Api-Key": key, "X-Goog-FieldMask": fields})
    try:
        with urlopen(req, timeout=6) as response:
            return json.load(response)
    except (OSError, ValueError):
        raise Unavailable() from None


def waypoint(point):
    return {"location": {"latLng": {"latitude": point[0], "longitude": point[1]}}}


def route(origin, destination, mode):
    if mode not in ("DRIVE", "WALK", "TWO_WHEELER", "BICYCLE", "TRANSIT"):
        raise ValidationError("Unknown travel mode.")
    result = google("https://routes.googleapis.com/directions/v2:computeRoutes",
                    {"origin": waypoint(origin), "destination": waypoint(destination), "travelMode": mode},
                    "routes.distanceMeters,routes.duration,routes.polyline.encodedPolyline,routes.warnings")
    routes = result.get("routes", [])
    if not routes:
        raise ValidationError("No route available for this mode.")
    return routes[0]


class LocationView(APIView):
    throttle_classes = [LocationThrottle]

    def get_permissions(self):
        return [IsEmployerAccount() if self.kwargs["operation"] in ("search", "reverse") else IsWorkerAccount()]

    def post(self, request, operation):
        if operation == "reverse":
            lat, lon = coordinates(request.data)
            result = google(f"https://geocode.googleapis.com/v4/geocode/location/{lat},{lon}",
                            None, "results.formattedAddress")
            matches = result.get("results", [])
            return Response({"address": matches[0]["formattedAddress"] if matches else ""},
                            headers={"Cache-Control": "no-store"})
        if operation == "search":
            text = request.data.get("query")
            if not isinstance(text, str) or not 2 <= len(text.strip()) <= 200:
                raise ValidationError("Enter a building, address or area.")
            result = google("https://places.googleapis.com/v1/places:searchText",
                            {"textQuery": text, "pageSize": 5},
                            "places.formattedAddress,places.displayName,places.location")
            return Response({"places": result.get("places", [])})
        if operation == "route":
            from django.shortcuts import get_object_or_404
            from apps.work.models import Assignment
            if type(request.data.get("assignment")) is not int:
                raise ValidationError("Choose an assignment.")
            job = get_object_or_404(Assignment, pk=request.data["assignment"], worker=request.user,
                                    listing__work_mode="onsite", status__in=["active", "revision"])
            result = route(coordinates(request.data), coordinates(job.terms_snapshot), request.data.get("mode"))
            return Response(result, headers={"Cache-Control": "no-store"})
        raise ValidationError("Unknown location operation.")
