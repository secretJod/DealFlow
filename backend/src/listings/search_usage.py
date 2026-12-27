"""POST /api/internal/search-usage/ {calls: n} -> {allowed, used, limit} (#108).

Used by the AI Research node before spending Tavily credits. Internal bearer
token only (INTERNAL_API_TOKEN, same as /api/search from the AI). The counter
is a per-month row incremented atomically, so concurrent AI workers can never
overshoot SEARCH_MONTHLY_LIMIT (default 900, under Tavily's 1,000 free tier).
"""
import hmac
import os

from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SearchUsage

# Credits per reservation: help-path research = up to 4 advanced searches (2 credits each),
# doubled for an open retry when a domain-restricted query is empty, plus /extract.
MAX_CALLS_PER_REQUEST = 20


def monthly_limit():
    try:
        return max(0, int(os.getenv("SEARCH_MONTHLY_LIMIT") or os.getenv("TAVILY_MAX_MONTHLY") or "900"))
    except ValueError:
        return 900


def internal_token_ok(request):
    token = os.getenv("INTERNAL_API_TOKEN")
    if not token:
        return False  # fail closed: no token configured, no paid searches
    return hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {token}")


def reserve(calls, limit):
    month = timezone.now().strftime("%Y-%m")
    SearchUsage.objects.get_or_create(month=month)
    allowed = bool(SearchUsage.objects.filter(month=month, used__lte=limit - calls)
                   .update(used=F("used") + calls))
    used = SearchUsage.objects.values_list("used", flat=True).get(month=month)
    return allowed, used


class SearchUsageView(APIView):
    authentication_classes = ()
    permission_classes = ()
    throttle_classes = ()

    def post(self, request):
        if not internal_token_ok(request):
            return Response({"error": {"code": "forbidden", "message": "internal token required"}},
                            status=status.HTTP_403_FORBIDDEN)
        calls = request.data.get("calls", 1)
        if isinstance(calls, bool) or not isinstance(calls, int) or not 1 <= calls <= MAX_CALLS_PER_REQUEST:
            return Response({"error": {"code": "bad_request",
                                       "message": f"calls must be an integer 1..{MAX_CALLS_PER_REQUEST}"}},
                            status=status.HTTP_400_BAD_REQUEST)
        limit = monthly_limit()
        allowed, used = reserve(calls, limit)
        return Response({"allowed": allowed, "used": used, "limit": limit})
