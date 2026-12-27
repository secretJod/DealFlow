"""Internal market-price endpoints (ADR 0005 §3–§4). Internal bearer token only.

GET  /api/internal/market-prices/?category&brand&model&year&age_months&storage&city
     -> {count, rows:[source…]}  (fresh ≤30 days, exact brand+model)
POST /api/internal/market-prices/ {rows:[…], origin:"live"|"backfill"}
     -> {added, updated, dropped}
"""
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from src.listings.search_usage import internal_token_ok

from .store import as_source, lookup, upsert_rows

MAX_ROWS_PER_POST = 200


def _forbidden():
    return Response({"error": {"code": "forbidden", "message": "internal token required"}},
                    status=status.HTTP_403_FORBIDDEN)


def _bad(msg):
    return Response({"error": {"code": "bad_request", "message": msg}}, status=status.HTTP_400_BAD_REQUEST)


def _opt_int(v):
    try:
        return int(v) if v not in (None, "") else None
    except ValueError:
        return None


class MarketPricesView(APIView):
    authentication_classes = ()
    permission_classes = ()
    throttle_classes = ()

    def get(self, request):
        if not internal_token_ok(request):
            return _forbidden()
        q = request.query_params
        if not (q.get("brand") and q.get("model")):
            return _bad("brand and model are required")
        rows = lookup(category=q.get("category"), brand=q["brand"], model=q["model"],
                      year=_opt_int(q.get("year")), age_months=_opt_int(q.get("age_months")),
                      storage=q.get("storage"), city=q.get("city"))
        return Response({"count": len(rows), "rows": [as_source(r) for r in rows]})

    def post(self, request):
        if not internal_token_ok(request):
            return _forbidden()
        rows, origin = request.data.get("rows"), request.data.get("origin", "live")
        if not isinstance(rows, list) or len(rows) > MAX_ROWS_PER_POST:
            return _bad(f"rows must be a list of at most {MAX_ROWS_PER_POST}")
        if origin not in ("live", "backfill"):
            return _bad("origin must be live or backfill")
        return Response(upsert_rows(rows, origin=origin))
