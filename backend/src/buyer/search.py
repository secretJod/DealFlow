"""Buyer listing search (ADR 0006 §3): published only, hybrid pgvector + full-text, hard filters, ≤ 30 rows."""
from decimal import Decimal

from src.listings.models import Listing
from src.listings.search import filtered_listings, hybrid_search

MAX_ROWS = 30
OVERFETCH = 100   # owner/condition/price filters run after retrieval: fetch the retriever's full candidate set
BUDGET_SLACK = Decimal("1.1")
CONDITION_ORDER = ["poor", "fair", "good", "like_new", "new"]


def conditions_at_least(minimum):
    if minimum not in CONDITION_ORDER:
        return None
    return CONDITION_ORDER[CONDITION_ORDER.index(minimum):]


def row(listing, score, city=None, request=None):
    image = None
    if listing.image:
        image = request.build_absolute_uri(listing.image.url) if request else listing.image.url
    return {
        "listing_id": listing.pk, "title": listing.title, "price": int(listing.price) if listing.price is not None else None,
        "category": listing.category, "brand": listing.brand, "condition": listing.condition or None,
        "age_months": listing.age_months, "city": listing.location, "image": image,
        "created_at": listing.created_at.isoformat(), "score": round(float(score), 6),
        "same_city": bool(city) and city.lower() in (listing.location or "").lower(),
        "distance_km": None,   # listings have no coordinates yet; same_city is the locality signal
    }


def search(q="", *, category=None, budget_min=None, budget_max=None, condition_min=None, city=None,
           exclude_owner=None, limit=MAX_ROWS, request=None):
    limit = max(1, min(int(limit or MAX_ROWS), MAX_ROWS))
    filters = {"category": category or None, "location": city or None,
               "min_price": budget_min, "max_price": (budget_max * BUDGET_SLACK) if budget_max is not None else None}
    allowed = conditions_at_least(condition_min)

    def keep(listing):
        if exclude_owner is not None and listing.owner_id == exclude_owner:
            return False
        if listing.price is None:
            return False
        return allowed is None or listing.condition in allowed

    if (q or "").strip():
        # over-fetch: owner/condition filters run after fusion
        pairs = hybrid_search(q.strip(), limit=OVERFETCH, **filters)
    else:
        qs = filtered_listings(**filters).order_by("-created_at")[:OVERFETCH]
        pairs = [(lst, 0.0) for lst in qs]
    rows = [row(lst, s, city, request) for lst, s in pairs if keep(lst)]
    return rows[:limit]


def published_ids(ids):
    return set(Listing.objects.filter(pk__in=ids, status=Listing.Status.PUBLISHED).values_list("pk", flat=True))
