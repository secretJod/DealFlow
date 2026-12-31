"""Upsert, lookup and retention for market_price (ADR 0005 §2–§4)."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .clean import clean_market_row, norm
from .models import MarketPrice

FRESH_DAYS = 30
RETENTION_DAYS = 365


def market_text(f):
    bits = [f["display"], f["category"], f.get("city") or "", " ".join(f"{k} {v}" for k, v in f["specs"].items())]
    return " ".join(b for b in bits if b).strip()


def _embed(fields_list):
    """Best effort: rows are stored even if the encoder is unavailable."""
    try:
        from src.listings.embeddings import encode
        return encode(market_text(f) for f in fields_list)
    except Exception:  # noqa: BLE001 - embedding is only used for ranking
        return [None] * len(fields_list)


def upsert_rows(rows, origin, embed=True):
    """Clean, embed and upsert on source_url. Returns {added, updated, dropped}."""
    cleaned, dropped, seen = [], 0, set()
    for row in rows or []:
        f = clean_market_row(row, origin=origin)
        if f is None or f["source_url"] in seen:
            dropped += 1
            continue
        seen.add(f["source_url"])
        cleaned.append(f)
    vectors = _embed(cleaned) if (embed and cleaned) else [None] * len(cleaned)
    added = updated = 0
    with transaction.atomic():
        for f, v in zip(cleaned, vectors):
            if v is not None:
                f["embedding"] = v
            url = f.pop("source_url")
            existing = MarketPrice.objects.filter(source_url=url).first()
            if existing and existing.origin == "backfill" and origin == "live":
                f["origin"] = "live"
            _, created = MarketPrice.objects.update_or_create(source_url=url, defaults=f)
            added += created
            updated += not created
    return {"added": added, "updated": updated, "dropped": dropped}


def lookup(category=None, brand="", model="", year=None, age_months=None, storage=None, city=None,
           limit=40):
    """Fresh exact brand+model matches; year ±1 (or age ±12 months); storage equal when stated."""
    brand, model = norm(brand), norm(model)
    if not (brand and model):
        return []
    qs = MarketPrice.objects.filter(brand=brand, model=model,
                                    observed_at__gte=timezone.now() - timedelta(days=FRESH_DAYS))
    if category:
        from .clean import CATEGORIES
        qs = qs.filter(category=CATEGORIES.get(str(category).strip().lower(), category))
    if year:
        qs = qs.filter(Q(year__isnull=True) | Q(year__gte=year - 1, year__lte=year + 1))
    elif age_months is not None:
        qs = qs.filter(Q(age_months__isnull=True) | Q(age_months__gte=age_months - 12,
                                                     age_months__lte=age_months + 12))
    if storage:
        qs = qs.filter(specs__storage=str(storage).lower().replace(" ", ""))
    rows = list(qs.order_by("-observed_at")[:limit])
    if city:  # same city first, never widens the match
        c = city.strip().lower()
        rows.sort(key=lambda r: (r.city or "").lower() != c)
    return rows


def as_source(r):
    return {
        "url": r.source_url, "title": r.title or r.display, "price": r.price,
        "price_type": r.price_type, "source_name": r.source_name,
        "observed_at": r.observed_at.date().isoformat(), "city": r.city, "state": r.state,
        "year": r.year, "age_months": r.age_months, "km": r.km, "condition": r.condition,
        "specs": r.specs, "origin": r.origin,
        "age_known": r.year is not None or r.age_months is not None,  # only these count toward KB_MIN_MATCHES
    }


def purge_old():
    return MarketPrice.objects.filter(
        observed_at__lt=timezone.now() - timedelta(days=RETENTION_DAYS)).delete()[0]


def newest_observed(brand, model):
    r = MarketPrice.objects.filter(brand=norm(brand), model=norm(model)).order_by("-observed_at").first()
    return r.observed_at if r else None


