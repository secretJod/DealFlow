"""No-new-facts guard for the AI-written ad (#145, client rule).

The write_ad node (AI service) already checks its own output; Django checks again
before the AI text goes public: every number in the AI title and description must
appear in what the seller gave us. Otherwise the seller's original text is used.
"""
import re

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _normalise(token):
    token = token.replace(",", "")
    whole, _, frac = token.partition(".")
    whole = whole.lstrip("0") or "0"
    frac = frac.rstrip("0")
    return f"{whole}.{frac}" if frac else whole


def numbers_in(text):
    return {_normalise(m) for m in _NUMBER.findall(text or "")}


def seller_numbers(listing):
    """Numbers the seller actually provided (their own text and structured fields)."""
    parts = [listing.original_title or listing.title, listing.original_description or listing.description,
             listing.brand, listing.location, listing.category]
    found = set().union(*(numbers_in(p) for p in parts))
    if listing.price is not None:
        found |= numbers_in(str(listing.price))
    if listing.age_months is not None:
        found.add(str(listing.age_months))
        if listing.age_months % 12 == 0:          # "24 months" may be written as "2 years"
            found.add(str(listing.age_months // 12))
    # Help path: details the seller stated in free text (km, year, storage, model "SP 125" ...).
    for key, value in (getattr(listing, "understood", None) or {}).items():
        if key in ("expected_price", "reason_for_selling"):   # never in the ad (ADR 0003 §9)
            continue
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, (str, int, float)) and not isinstance(item, bool):
                found |= numbers_in(str(item))
    return found


def invented_numbers(listing, ai_title, ai_description):
    """Numbers in the AI text that the seller never gave. Empty set = safe."""
    return (numbers_in(ai_title) | numbers_in(ai_description)) - seller_numbers(listing)
