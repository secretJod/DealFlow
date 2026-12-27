"""``clean_market_row``: the only way a row enters ``market_price`` (ADR 0005 §2).

Whitelist: unknown keys (seller_name, phone, email, photo, address, owner…) are
dropped, phone/email patterns are scrubbed from free text, and numbers must be in
range. Returns a dict of model fields, or ``None`` when the row is unusable.
"""
import re
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.utils import timezone
from django.utils.dateparse import parse_datetime

CATEGORIES = {
    "vehicles": "Vehicles", "bikes": "Vehicles", "cars": "Vehicles", "mobiles": "Mobiles",
    "phones": "Mobiles", "electronics": "Electronics", "laptops": "Electronics", "tvs": "Electronics",
    "furniture": "Furniture",
}
CONDITIONS = {"new", "like_new", "good", "fair", "poor"}
PRICE_TYPES = {"used_asking", "new"}
ORIGINS = {"backfill", "live", "listing"}
SPEC_KEYS = {"storage", "ram", "screen", "fuel", "transmission", "processor", "size", "material",
             "seats", "cc", "owners", "colour", "color"}
ID_PARAMS = {"id", "pid", "itemid", "adid"}  # identify the item; other params are tracking
MIN_PRICE, MAX_PRICE = 500, 100_000_000

_PHONE = re.compile(r"(?:\+?91[\s-]?)?(?<!\d)[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def scrub(text, limit):
    text = _EMAIL.sub("", _PHONE.sub("", str(text or "")))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def norm(text, limit=80):
    return scrub(text, limit).lower()


def canonical_url(url):
    try:
        parts = urlsplit(str(url or "").strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    path = parts.path.rstrip("/") or "/"
    host = parts.hostname.lower()
    host = host[4:] if host.startswith("www.") else host
    keep = sorted((k, v) for k, v in parse_qsl(parts.query) if k.lower() in ID_PARAMS)
    out = urlunsplit(("https", host, path, urlencode(keep), ""))
    return out if len(out) <= 500 else None


def source_name_of(url):
    host = urlsplit(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def _int(value, lo, hi):
    if isinstance(value, bool):
        return None
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def _when(value):
    if isinstance(value, datetime):
        dt = value
    else:
        dt = parse_datetime(str(value)) if value else None
    if dt is None:
        return timezone.now()
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt)
    return min(dt, timezone.now())


def clean_market_row(row, origin=None):
    if not isinstance(row, dict):
        return None
    url = canonical_url(row.get("source_url") or row.get("url"))
    price = _int(row.get("price"), MIN_PRICE, MAX_PRICE)
    category = CATEGORIES.get(str(row.get("category") or "").strip().lower())
    brand, model = norm(row.get("brand")), norm(row.get("model"))
    price_type = row.get("price_type") or "used_asking"
    origin = origin or row.get("origin")
    if not (url and price and category and brand and model) or price_type not in PRICE_TYPES \
            or origin not in ORIGINS:
        return None
    specs = {}
    if isinstance(row.get("specs"), dict):
        for k, v in row["specs"].items():
            if k in SPEC_KEYS and isinstance(v, (str, int, float)) and not isinstance(v, bool):
                specs[k] = scrub(v, 40) if isinstance(v, str) else v
    if row.get("storage") and "storage" not in specs:
        specs["storage"] = scrub(row["storage"], 40)
    if "storage" in specs:
        specs["storage"] = str(specs["storage"]).lower().replace(" ", "")
    condition = row.get("condition") if row.get("condition") in CONDITIONS else None
    variant = norm(row.get("variant"))
    return {
        "category": category, "brand": brand, "model": model, "variant": variant,
        "display": scrub(row.get("display") or f"{row.get('brand')} {row.get('model')} {row.get('variant') or ''}", 160),
        "year": _int(row.get("year"), 1980, timezone.now().year + 1),
        "age_months": _int(row.get("age_months"), 0, 600),
        "condition": condition,
        "km": _int(row.get("km"), 0, 2_000_000),
        "specs": specs,
        "city": scrub(row.get("city"), 60).title() or None,
        "state": scrub(row.get("state"), 60).title() or None,
        "price": price, "price_type": price_type,
        "source_name": scrub(row.get("source_name") or source_name_of(url), 40).lower(),
        "source_url": url,
        "title": scrub(row.get("title"), 160),
        "observed_at": _when(row.get("observed_at")),
        "origin": origin,
    }
