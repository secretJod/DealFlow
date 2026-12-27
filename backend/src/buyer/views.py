"""Buyer deal agent endpoints (ADR 0006 §3, #200).

* GET  /api/internal/buyer/search   internal bearer token (the ai_service listing_search tool)
* POST /api/buyer/step              logged-in proxy to ai_service /v2/buyer/step (thread buyer:<session_id>)
* GET  /api/buyer/saved/ , DELETE /api/buyer/saved/<listing_id>/
"""
import logging
import os
import uuid
from decimal import Decimal, InvalidOperation

import requests
from django.db import IntegrityError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from src.listings.drafts import scrub, scrub_phone_text, seller_timeout, _no_numbers
from src.listings.models import Listing
from src.listings.search_usage import internal_token_ok

from . import search as buyer_search
from .models import BuyerSession, SavedListing

logger = logging.getLogger(__name__)
EVENTS = ("start", "answer", "skip", "refine", "save", "unsave", "contact")


def _err(code, message, http, **extra):
    return Response({"error": {"code": code, "message": message}, **extra}, status=http)


def _money(v):
    if v in (None, ""):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise ValueError
    if d < 0:
        raise ValueError
    return d


class BuyerSearchView(APIView):
    authentication_classes = ()
    permission_classes = ()

    def get(self, request):
        if not internal_token_ok(request):
            return _err("unauthorized", "internal token required", status.HTTP_401_UNAUTHORIZED)
        p = request.query_params
        try:
            budget_min, budget_max = _money(p.get("budget_min")), _money(p.get("budget_max"))
            exclude = int(p["exclude_owner"]) if p.get("exclude_owner") else None
            limit = int(p.get("limit") or buyer_search.MAX_ROWS)
        except (ValueError, TypeError):
            return _err("bad_request", "budget_min/budget_max/exclude_owner/limit must be numbers",
                        status.HTTP_400_BAD_REQUEST)
        rows = buyer_search.search(
            p.get("q", ""), category=p.get("category") or None, budget_min=budget_min, budget_max=budget_max,
            condition_min=p.get("condition_min") or None, city=p.get("city") or None,
            exclude_owner=exclude, limit=limit, request=request)
        return Response({"results": rows, "count": len(rows)})


class BuyerStepThrottle(UserRateThrottle):
    scope = "buyer_step"

    def get_rate(self):
        return os.getenv("BUYER_STEP_RATE", "30/min")


def ai_buyer_url():
    base = os.getenv("FLASK_AI_URL", "http://127.0.0.1:5001").rstrip("/")
    for suffix in ("/v2/chat", "/chat"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    return f"{base}/v2/buyer/step"


def saved_ids(user):
    return list(SavedListing.objects.filter(owner=user).values_list("listing_id", flat=True))


def call_buyer_ai(user, session, event, request_id):
    state = scrub(session.state)
    state["saved_ids"] = saved_ids(user)
    payload = {"user_id": user.id, "session_id": str(session.pk), "thread_id": session.thread_id(),
               "state": state, "event": event}
    headers = {"X-Request-ID": request_id}
    if os.getenv("INTERNAL_API_TOKEN"):
        headers["Authorization"] = f"Bearer {os.getenv('INTERNAL_API_TOKEN')}"
    resp = requests.post(ai_buyer_url(), json=payload, timeout=seller_timeout(), headers=headers)
    resp.raise_for_status()
    ai = resp.json()
    if not isinstance(ai, dict):
        raise ValueError("AI returned a non-object")
    return ai


def _listing_event(user, event):
    """save / unsave / contact: validate the listing in Django (published, not the buyer's own). -> (notice, error)"""
    try:
        lid = int(event.get("listing_id"))
        listing = Listing.objects.get(pk=lid, status=Listing.Status.PUBLISHED)
    except (TypeError, ValueError, Listing.DoesNotExist):
        return None, _err("not_found", "Listing not found.", status.HTTP_404_NOT_FOUND)
    kind = event["type"]
    if kind == "save":
        if listing.owner_id == user.id:
            return None, _err("bad_request", "You can't save your own listing.", status.HTTP_400_BAD_REQUEST)
        try:
            SavedListing.objects.get_or_create(owner=user, listing=listing)
        except IntegrityError:
            pass
        return "Saved. You'll find it under Saved listings.", None
    if kind == "unsave":
        SavedListing.objects.filter(owner=user, listing=listing).delete()
        return "Removed from your saved listings.", None
    # contact: the number is only ever revealed by GET /api/listings/<id>/contact/ (consent + rate limit)
    if listing.contact_consent and (listing.phone or listing.whatsapp):
        return "Tap “Show number” on the deal to see the seller's contact.", None
    return "This seller hasn't shared a number. You can still save the listing.", None


class BuyerStepView(APIView):
    permission_classes = (permissions.IsAuthenticated,)
    throttle_classes = (BuyerStepThrottle,)

    def post(self, request):
        event = request.data.get("event")
        if not isinstance(event, dict) or event.get("type") not in EVENTS:
            return _err("bad_request", f"event.type must be one of {', '.join(EVENTS)}", status.HTTP_400_BAD_REQUEST)
        event = {k: scrub_phone_text(v) for k, v in _no_numbers(event).items()}
        sid = request.data.get("session_id")
        if sid in (None, ""):
            session = BuyerSession.objects.create(owner=request.user)
        else:
            try:
                session = BuyerSession.objects.get(pk=uuid.UUID(str(sid)), owner=request.user)
            except (ValueError, BuyerSession.DoesNotExist):
                return _err("not_found", "Session not found.", status.HTTP_404_NOT_FOUND)

        notice = None
        if event["type"] in ("save", "unsave", "contact"):
            notice, error = _listing_event(request.user, event)
            if error:
                return error
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        try:
            ai = call_buyer_ai(request.user, session, event, request_id)
        except requests.Timeout:
            return _err("ai_timeout", "The assistant is taking too long. Please try again.",
                        status.HTTP_504_GATEWAY_TIMEOUT, session_id=str(session.pk), notice=notice)
        except (requests.RequestException, ValueError) as exc:
            logger.warning("[%s] buyer step failed: %s", request_id, exc)
            return _err("ai_unavailable", "The assistant is unavailable right now.",
                        status.HTTP_503_SERVICE_UNAVAILABLE, session_id=str(session.pk), notice=notice)

        state = scrub(ai.get("state"))
        buyer = dict(state.get("buyer") or {})
        buyer["saved_ids"] = saved_ids(request.user)   # DB is authoritative
        state["buyer"] = buyer
        ui = ai.get("ui") if isinstance(ai.get("ui"), dict) else {}
        ui = self._only_real_deals(ui)
        session.state = state
        session.save(update_fields=["state", "updated_at"])
        return Response({
            "session_id": str(session.pk), "state": state, "reply": ai.get("reply"), "ui": ui,
            "notice": ai.get("notice") or notice, "usage": ai.get("usage"),
            "request_id": ai.get("request_id") or request_id,
        })

    @staticmethod
    def _only_real_deals(ui):
        """Never invent listings (ADR 0006 §3): drop any deal whose id isn't a published listing."""
        deals = ui.get("deals")
        if not isinstance(deals, list) or not deals:
            return ui
        ids = [d.get("listing_id") for d in deals if isinstance(d, dict)]
        ok = buyer_search.published_ids([i for i in ids if isinstance(i, int)])
        kept = [d for d in deals if isinstance(d, dict) and d.get("listing_id") in ok]
        if len(kept) != len(deals):
            logger.warning("buyer step: dropped %d deal(s) with unknown listing ids", len(deals) - len(kept))
        return {**ui, "deals": kept}


class SavedListView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        rows = [buyer_search.row(s.listing, 0, request=request) for s in
                SavedListing.objects.filter(owner=request.user, listing__status=Listing.Status.PUBLISHED)
                .select_related("listing")]
        for r in rows:
            r.pop("score", None)
        return Response({"results": rows, "count": len(rows)})


class SavedDetailView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def delete(self, request, listing_id):
        SavedListing.objects.filter(owner=request.user, listing_id=listing_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
