from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def healthz(request):
    """Minimal Railway liveness check; no internal details are exposed."""
    return JsonResponse({"status": "ok"})
