"""AI Seller Assistant drafts (#108, ADR 0003).

A draft is a Listing with status=draft, visible only to its owner. It's filled
field by field (by the seller or the AI), then published only by an explicit
POST .../publish/. The AI service is stateless: Django keeps `agent_state` and
proxies each step. Phone and WhatsApp numbers never reach the AI.
"""
import logging
import os
import re
import uuid

import requests
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from .models import Listing
from .serializers import ListingSerializer, SellerFieldsMixin
from .validators import validate_listing_image
from .ad_facts import invented_numbers

logger = logging.getLogger(__name__)

MAX_RESEARCH_ATTEMPTS = 3
PUBLISH_REQUIRED = ("title", "category", "condition", "price", "location", "image", "phone")
# Fields the AI may fill. Never phone/whatsapp/status/owner/consent.
AI_WRITABLE_FIELDS = ("title", "description", "category", "location", "condition", "brand",
                      "age_months", "price", "price_source", "ai_title", "ai_description", "text_source")
RESERVE_ACTION = "reserve_research_attempt"
SYNC_ATTEMPTS_ACTION = "sync_research_attempts"  # a retry found nothing new: refund (Architect, demo fix)
PRIVATE_KEYS = {"phone", "whatsapp"}


class DraftSerializer(SellerFieldsMixin, serializers.ModelSerializer):
    require_listing_fields = False
    # The owner may read back their own numbers on their own draft.
    phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    whatsapp = serializers.CharField(required=False, allow_blank=True, max_length=20)
    missing_for_publish = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = ("id", "title", "description", "price", "category", "location", "condition", "brand",
                  "age_months", "image", "phone", "whatsapp", "contact_consent", "price_source",
                  "status", "research_attempts", "has_phone", "has_whatsapp", "has_contact",
                  "missing_for_publish", "created_at",
                  "ai_title", "ai_description", "text_source", "original_title", "original_description",
                  "understood")
        # ai_* and text_source are written by the AI step proxy only: the preview buttons are
        # graph events (use_ai_text / keep_original / edit / rewrite), one write path.
        # understood: the graph owns it; seller corrections go through the edit_understood step event
        # (a PATCH would be overwritten by the next _save_state). Architect review of #174.
        read_only_fields = ("research_attempts", "created_at", "original_title", "original_description", "understood")

    def __init__(self, *args, ai_writer=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not ai_writer:
            for name in ("ai_title", "ai_description", "text_source"):
                self.fields[name].read_only = True

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.get("text_source") == Listing.TextSource.AI:
            ai_title = attrs.get("ai_title", getattr(self.instance, "ai_title", ""))
            if not ai_title:
                raise serializers.ValidationError({"text_source": "There's no AI-written text to use yet."})
        return attrs

    def validate_image(self, value):
        return validate_listing_image(value)

    def get_missing_for_publish(self, obj):
        return missing_for_publish(obj)


UNDERSTOOD_KEYS = ("category", "brand", "model", "variant", "year", "age_months", "km", "usage",
                   "condition", "defects", "city", "accessories", "storage", "notes",
                   "has_bill", "warranty_months", "reason_for_selling", "expected_price")  # broker slots (ADR 0003 §9)
UNDERSTOOD_MAX = 120
# `confidence` ({field: 0-1}) is dropped on purpose: it's graph-internal (decides what clarify asks)
# and stays in agent_state; the draft column holds only seller-facing details.


def clean_understood(value):
    """Whitelist + size-cap the understood details; phone numbers are scrubbed like chat text."""
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise serializers.ValidationError("understood must be an object.")
    unknown = sorted(set(value) - set(UNDERSTOOD_KEYS))
    if unknown:
        raise serializers.ValidationError(f"Unknown keys: {', '.join(unknown)}.")
    out = {}
    for key, v in value.items():
        if v is None or v == "" or v == []:
            continue
        if isinstance(v, bool):
            raise serializers.ValidationError({key: "Must be text, a number or a list of text."})
        if isinstance(v, (int, float)):
            if not 0 <= v <= 10_000_000:
                raise serializers.ValidationError({key: "Out of range."})
            out[key] = v
        elif isinstance(v, str):
            out[key] = scrub_phone_text(v.strip())[:UNDERSTOOD_MAX]
        elif isinstance(v, list) and all(isinstance(i, str) for i in v):
            out[key] = [scrub_phone_text(i.strip())[:UNDERSTOOD_MAX] for i in v[:10] if i.strip()]
        else:
            raise serializers.ValidationError({key: "Must be text, a number or a list of text."})
    return out


def missing_for_publish(listing):
    missing = [f for f in PUBLISH_REQUIRED if not getattr(listing, f)]
    if listing.price is not None and listing.price <= 0:
        missing.append("price")
    return sorted(set(missing), key=PUBLISH_REQUIRED.index)


def owner_drafts(user):
    return Listing.objects.filter(owner=user, status=Listing.Status.DRAFT)


class DraftListCreateView(generics.ListCreateAPIView):
    permission_classes = (permissions.IsAuthenticated,)
    serializer_class = DraftSerializer

    def get_queryset(self):
        return owner_drafts(self.request.user).order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user, status=Listing.Status.DRAFT)


class DraftDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Another user's draft is a 404: it doesn't exist for them."""
    permission_classes = (permissions.IsAuthenticated,)
    serializer_class = DraftSerializer

    def get_queryset(self):
        return owner_drafts(self.request.user)


class DraftPublishView(APIView):
    """Explicit Publish button only. For an AI-assisted draft, the LangGraph publish
    node must agree first: we resume the thread with {type:"publish"} and publish only
    if it answers with the publish_draft action (Architect, ADR 0003). Drafts filled in
    by hand (no AI thread) publish directly."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, pk):
        draft = get_object_or_404(owner_drafts(request.user), pk=pk)
        missing = missing_for_publish(draft)
        if missing:
            return self._incomplete(missing)

        if draft.agent_state:  # AI-assisted: ask the graph first (outside any DB lock)
            request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
            try:
                ai = call_seller_ai(request.user, draft, {"type": "publish"}, request_id)
            except (requests.RequestException, ValueError) as exc:
                logger.warning("[%s] publish check failed: %s", request_id, exc)
                return Response({"reply": "Couldn't confirm with the assistant. Please try Publish again.",
                                 "error": {"code": "ai_unavailable", "request_id": request_id, "retryable": True}},
                                status=status.HTTP_503_SERVICE_UNAVAILABLE)
            if isinstance(ai.get("state"), dict):
                draft.agent_state = scrub(ai["state"])
                draft.save(update_fields=["agent_state"])
            ad_text = ai.get("ad_text") if isinstance(ai.get("ad_text"), dict) else {}
            if not has_action(ai, "publish_draft"):
                return Response({"reply": ai.get("reply"), "ui": ai.get("ui"), "actions": ai.get("actions") or [],
                                 "error": {"code": "not_ready", "message": "The assistant needs something first.",
                                           "request_id": request_id}},
                                status=status.HTTP_409_CONFLICT)

        else:
            ad_text = {}

        with transaction.atomic():
            draft = get_object_or_404(owner_drafts(request.user).select_for_update(), pk=pk)
            missing = missing_for_publish(draft)  # re-check: fields may have changed meanwhile
            if missing:
                return self._incomplete(missing)
            if ad_text.get("publish_title"):
                apply_publish_text(draft, ad_text)
            else:
                apply_chosen_text(draft)
            draft.status = Listing.Status.PUBLISHED
            draft.save()
        return Response(ListingSerializer(draft, context={"request": request}).data, status=status.HTTP_200_OK)

    def _incomplete(self, missing):
        return Response({"error": {"code": "incomplete", "message": "Fill in the missing details first.",
                                   "missing": missing}}, status=status.HTTP_400_BAD_REQUEST)


def apply_publish_text(draft, ad_text):
    """AI-assisted draft: the graph says which text to publish (use_ai_text / keep_original /
    edited). Re-checked for invented numbers; the seller's text is kept in original_*."""
    title = str(ad_text.get("publish_title") or "").strip()[:200]
    description = str(ad_text.get("publish_description") or "").strip()
    if not title or (title, description) == (draft.title, draft.description):
        return
    invented = invented_numbers(draft, title, description)
    if invented:
        logger.warning("draft %s: publish text adds numbers %s; using the seller's text", draft.pk, sorted(invented))
        draft.text_source = Listing.TextSource.ORIGINAL
        return
    if not (draft.original_title or draft.original_description):  # keep the seller's first wording
        draft.original_title, draft.original_description = draft.title, draft.description
    draft.title, draft.description = title, scrub_phone_text(description or draft.description)


def apply_chosen_text(draft):
    """At publish: put the chosen text into the public title/description (#145).
    AI text is used only if it adds no numbers the seller never gave; otherwise we
    fall back to the seller's original text."""
    if draft.text_source != Listing.TextSource.AI or not draft.ai_title:
        return
    invented = invented_numbers(draft, draft.ai_title, draft.ai_description)
    if invented:
        logger.warning("draft %s: AI text adds numbers %s not in the seller's input; using original",
                       draft.pk, sorted(invented))
        draft.text_source = Listing.TextSource.ORIGINAL
        return
    if not (draft.original_title or draft.original_description):  # keep the seller's first wording
        draft.original_title, draft.original_description = draft.title, draft.description
    draft.title = draft.ai_title
    draft.description = draft.ai_description or draft.description


def sync_research_attempts(draft, value):
    """Copy the graph's attempt count (idempotent). It may only LOWER the count: the graph
    can refund an attempt Django reserved, never spend one Django didn't reserve."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return
    Listing.objects.filter(pk=draft.pk, research_attempts__gt=value).update(research_attempts=value)
    draft.refresh_from_db(fields=["research_attempts"])


def consume_research_attempt(listing_id, user):
    """Atomically take one research attempt. Returns the new count, or None if exhausted."""
    updated = (owner_drafts(user).filter(pk=listing_id, research_attempts__lt=MAX_RESEARCH_ATTEMPTS)
               .update(research_attempts=F("research_attempts") + 1))
    if not updated:
        return None
    return Listing.objects.values_list("research_attempts", flat=True).get(pk=listing_id)


class ResearchAttemptView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, pk):
        get_object_or_404(owner_drafts(request.user), pk=pk)
        used = consume_research_attempt(pk, request.user)
        if used is None:
            return Response({"error": {"code": "research_exhausted",
                                       "message": "You've used all 3 price checks. Set your own price instead.",
                                       "max": MAX_RESEARCH_ATTEMPTS}}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        return Response({"research_attempts": used, "remaining": MAX_RESEARCH_ATTEMPTS - used,
                         "max": MAX_RESEARCH_ATTEMPTS})


# --- POST /api/seller/step: proxy to the stateless AI graph ---------------------------

class SellerStepThrottle(UserRateThrottle):
    scope = "seller_step"

    def get_rate(self):
        return os.getenv("SELLER_STEP_RATE", "30/min")


def ai_seller_url():
    base = os.getenv("FLASK_AI_URL", "http://127.0.0.1:5001").rstrip("/")
    for suffix in ("/v2/chat", "/chat"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    return f"{base}/v2/seller/step"


def seller_timeout():
    try:
        value = float(os.getenv("AI_CHAT_TIMEOUT_SECONDS", "25"))
    except ValueError:
        return 25.0
    return value if value > 0 else 25.0


def state_for_ai(draft):
    """The AI's view: saved agent_state plus DB-authoritative facts, never numbers."""
    state = scrub(draft.agent_state)
    fields = dict(state.get("fields") or {})
    fields["has_phone"] = bool(draft.phone)
    fields["has_whatsapp"] = bool(draft.whatsapp or draft.phone)
    fields["has_photo"] = bool(draft.image)
    state["fields"] = fields
    state["research_attempts"] = draft.research_attempts
    return state


_PHONE_IN_TEXT = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
PHONE_PLACEHOLDER = "[number hidden]"


def scrub_phone_text(text):
    """Hide Indian mobile numbers in free text (contact privacy, ADR 0003 §6)."""
    return _PHONE_IN_TEXT.sub(PHONE_PLACEHOLDER, text) if isinstance(text, str) else text


def _no_numbers(d):
    # Booleans are fine (e.g. contact_saved{phone: true}); actual numbers are not.
    return {k: v for k, v in d.items() if k not in PRIVATE_KEYS or isinstance(v, bool)}


def scrub(state):
    """Never store numbers in agent_state, even if the AI echoes them."""
    if not isinstance(state, dict):
        return {}
    clean = _no_numbers(state)
    if isinstance(clean.get("fields"), dict):
        clean["fields"] = _no_numbers(clean["fields"])
    return clean


def seller_thread_id(draft):
    """LangGraph thread for this draft (client decision: LangGraph + Postgres checkpointer)."""
    return f"seller:{draft.pk}"


def call_seller_ai(user, draft, event, request_id):
    """One /v2/seller/step call. The graph resumes from its checkpointer by thread_id;
    the state we send is only a cache/snapshot (ADR 0003, LangGraph)."""
    payload = {"user_id": user.id, "draft_id": draft.pk, "thread_id": seller_thread_id(draft),
               "state": state_for_ai(draft), "event": event}
    headers = {"X-Request-ID": request_id}
    if os.getenv("INTERNAL_API_TOKEN"):  # the AI service checks it (ADR 0002)
        headers["Authorization"] = f"Bearer {os.getenv('INTERNAL_API_TOKEN')}"
    resp = requests.post(ai_seller_url(), json=payload, timeout=seller_timeout(), headers=headers)
    resp.raise_for_status()
    ai = resp.json()
    if not isinstance(ai, dict):
        raise ValueError("AI returned a non-object")
    return ai


def has_action(ai, name):
    return any(a == name or (isinstance(a, dict) and a.get("type") == name) for a in (ai.get("actions") or []))


def ai_wants_research(ai):
    """The graph is ready to research: top-level event research (PR #133), or the
    reserve_research_attempt action. Returns the follow-up event type, or None."""
    event = ai.get("event") if isinstance(ai.get("event"), dict) else {}
    if event.get("type") == "research":
        return "research"
    actions = ai.get("actions") or []
    if any(a == RESERVE_ACTION or (isinstance(a, dict) and a.get("type") == RESERVE_ACTION) for a in actions):
        return "run_research"
    return None


class SellerStepView(APIView):
    permission_classes = (permissions.IsAuthenticated,)
    throttle_classes = (SellerStepThrottle,)

    def post(self, request):
        event = request.data.get("event")
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            return Response({"error": {"code": "bad_request", "message": "event {type, ...} is required"}},
                            status=status.HTTP_400_BAD_REQUEST)
        event = {k: scrub_phone_text(v) for k, v in _no_numbers(event).items()}
        edit = self._edit_from_event(event)
        draft_id = request.data.get("draft_id")
        if draft_id in (None, ""):
            draft = Listing.objects.create(owner=request.user, status=Listing.Status.DRAFT)
        else:
            try:
                draft = owner_drafts(request.user).get(pk=int(draft_id))
            except (ValueError, TypeError, Listing.DoesNotExist):
                return Response({"error": {"code": "not_found", "message": "Draft not found."}},
                                status=status.HTTP_404_NOT_FOUND)

        if edit:  # the seller's own edit: stored (number-scrubbed) before the graph sees it
            if not (draft.original_title or draft.original_description):  # keep the first wording
                draft.original_title, draft.original_description = draft.title, draft.description
            setattr(draft, edit[0], edit[1])
            draft.text_source = Listing.TextSource.EDITED
            draft.save(update_fields=[edit[0], "text_source", "original_title", "original_description"])
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        consumed = 0
        # Only an explicit research event takes an attempt. A retry may first ask
        # for missing details, so it must not cost one (Architect, PR #133).
        if event.get("type") == "research":
            if consume_research_attempt(draft.pk, request.user) is None:
                event = {"type": "research_exhausted"}
            else:
                consumed += 1
        try:
            ai = self._call_ai(request, draft, event, request_id)
            follow_up = ai_wants_research(ai)
            if follow_up:
                self._save_state(draft, ai)
                if consume_research_attempt(draft.pk, request.user) is None:
                    follow_up = "research_exhausted"
                else:
                    consumed += 1
                ai = self._call_ai(request, draft, {"type": follow_up}, request_id)
        except requests.Timeout:
            self._refund(draft, consumed)
            return self._error(draft, "ai_timeout", "The assistant is taking too long. Please try again.",
                               status.HTTP_504_GATEWAY_TIMEOUT, request_id)
        except (requests.RequestException, ValueError) as exc:
            self._refund(draft, consumed)
            logger.warning("[%s] seller step failed: %s", request_id, exc)
            return self._error(draft, "ai_unavailable", "The assistant is unavailable right now. "
                               "You can still fill in the form yourself.", status.HTTP_503_SERVICE_UNAVAILABLE,
                               request_id)

        self._save_state(draft, ai)
        if has_action(ai, SYNC_ATTEMPTS_ACTION):
            sync_research_attempts(draft, (ai.get("state") or {}).get("research_attempts"))
        return Response({
            "draft_id": draft.pk,
            "node": draft.agent_state.get("node"),
            "reply": ai.get("reply"),
            "card": ai.get("card"),
            "proposal": ai.get("proposal"),
            "actions": ai.get("actions") or [],
            "ui": ai.get("ui"),
            "ad_text": ai.get("ad_text"),
            "usage": ai.get("usage"),
            "request_id": ai.get("request_id") or request_id,
            "draft": DraftSerializer(draft, context={"request": request}).data,
        })

    @staticmethod
    def _edit_from_event(event):
        if event.get("type") != "edit" or event.get("field") not in ("title", "description"):
            return None
        text = event.get("text")
        if not isinstance(text, str) or not text.strip():
            return None
        limit = Listing._meta.get_field(event["field"]).max_length
        return event["field"], text.strip()[:limit] if limit else text.strip()

    def _save_state(self, draft, ai):
        """Save the AI's state and copy its fields onto real columns so publish validates them."""
        new_state = scrub(ai.get("state"))
        fields = dict(new_state.get("fields") or {})
        ad_text = ai.get("ad_text") if isinstance(ai.get("ad_text"), dict) else {}
        fields.update({k: ad_text[k] for k in ("ai_title", "ai_description", "text_source") if k in ad_text})
        # The graph keeps the seller's ORIGINAL wording in fields.title/description; an
        # edit lives in its edited_text. Once the seller has edited, never copy those
        # back over the edited columns (Architect review of #146).
        if Listing.TextSource.EDITED in (fields.get("text_source"), draft.text_source):
            fields.pop("title", None)
            fields.pop("description", None)
        self._apply_ai_fields(draft, fields)
        understood = new_state.get("understood")
        if isinstance(understood, dict):
            try:
                draft.understood = clean_understood(understood)
            except serializers.ValidationError:  # keep the valid keys only
                kept = {}
                for k, v in understood.items():
                    try:
                        kept.update(clean_understood({k: v}))
                    except serializers.ValidationError:
                        pass
                draft.understood = kept
        draft.agent_state = new_state
        draft.save()

    def _call_ai(self, request, draft, event, request_id):
        draft.refresh_from_db()
        return call_seller_ai(request.user, draft, event, request_id)

    def _refund(self, draft, consumed):
        """A failed AI call shouldn't cost the seller one of their 3 price checks."""
        if consumed:
            Listing.objects.filter(pk=draft.pk, research_attempts__gte=consumed).update(
                research_attempts=F("research_attempts") - consumed)

    def _apply_ai_fields(self, draft, fields):
        data = {k: fields[k] for k in AI_WRITABLE_FIELDS if k in fields and fields[k] not in (None, "")}
        if not data:
            return
        ser = DraftSerializer(draft, data=data, partial=True, ai_writer=True)
        if ser.is_valid():
            for key, value in ser.validated_data.items():
                setattr(draft, key, value)
        else:  # keep the valid ones; the AI re-asks for the rest
            for key in data:
                if key not in ser.errors:
                    single = DraftSerializer(draft, data={key: data[key]}, partial=True, ai_writer=True)
                    if single.is_valid():
                        setattr(draft, key, single.validated_data[key])

    def _error(self, draft, code, message, http_status, request_id):
        return Response({"draft_id": draft.pk, "reply": message,
                         "error": {"code": code, "message": message, "request_id": request_id,
                                   "retryable": True}}, status=http_status)
