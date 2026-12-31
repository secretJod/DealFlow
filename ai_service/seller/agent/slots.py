"""Per-type slot schema (ADR 0003 §10). The single source of truth: clarify, the gate and the summary card read from here."""
from __future__ import annotations

ITEM_TYPES = ("bike", "scooter", "car", "mobile", "electronics", "furniture", "other")
CATEGORY_OF = {"bike": "Vehicles", "scooter": "Vehicles", "car": "Vehicles", "mobile": "Mobiles",
               "electronics": "Electronics", "furniture": "Furniture", "other": "Other"}

_TWO_WHEELER = (["brand", "model", "year", "km", "condition", "city"], ["variant", "owners", "papers", "insurance"])
SCHEMA: dict[str, tuple[list[str], list[str]]] = {   # item_type -> (REQUIRED, NICE)
    "bike": _TWO_WHEELER,
    "scooter": _TWO_WHEELER,
    "car": (["brand", "model", "year", "fuel", "transmission", "km", "condition", "city"],
            ["variant", "owners", "insurance", "accident_history"]),
    "mobile": (["brand", "model", "storage", "age_months", "condition", "has_bill_box"], []),
    "electronics": (["brand", "model", "age_months", "condition", "working"], []),
    "furniture": (["what", "material_or_size", "age_months", "condition", "city"], []),
    "other": (["what", "material_or_size", "age_months", "condition", "city"], []),
}
# "year" is satisfied by age_months too (and vice versa for types that ask age).
EQUIVALENT = {"year": ("year", "age_months"), "age_months": ("age_months", "year")}

CHOICES = {
    "item_type": ["bike", "scooter", "car"],
    "condition": ["new", "like_new", "good", "fair", "poor"],
    "fuel": ["petrol", "diesel", "cng", "electric", "hybrid"],
    "transmission": ["manual", "automatic"],
    "working": ["yes", "partly", "no"],
    "has_bill_box": ["both", "bill", "box", "none"],
    "storage": ["64", "128", "256", "512"],
    "age_months": ["<1y", "1-2y", "2-3y", "3-5y", "5y+"],
    "km": ["<10k", "10-25k", "25-50k", "50k+"],
    "papers": ["yes", "no"], "insurance": ["yes", "no"], "accident_history": ["yes", "no"],
}
HELP = {   # shown when the seller says "don't know" for a REQUIRED slot (never skipped, §10.4)
    "model": "It's usually written on the side panel, the RC or the bill. Pick one below or upload a photo.",
    "year": "Check the registration date on the RC or the insurance paper.",
    "km": "Check the odometer on the dashboard. A rough range is fine.",
    "storage": "Open Settings → About phone.",
    "age_months": "A rough range is fine.",
}
LABELS = {"brand": "Brand", "model": "Model", "year": "Year", "km": "Km driven", "condition": "Condition",
          "city": "City", "fuel": "Fuel", "transmission": "Transmission", "storage": "Storage (GB)",
          "age_months": "Age", "has_bill_box": "Bill / box", "working": "Working", "what": "Item",
          "material_or_size": "Material / size", "variant": "Variant", "owners": "Owners", "papers": "Papers (RC)",
          "insurance": "Insurance", "accident_history": "Accident history", "item_type": "Type"}


def _filled(u: dict, f: str) -> bool:
    return any(u.get(k) not in (None, "", []) for k in EQUIVALENT.get(f, (f,)))


def required(item_type: str | None) -> list[str]:
    return SCHEMA.get(item_type or "", ([], []))[0]


def nice(item_type: str | None) -> list[str]:
    return SCHEMA.get(item_type or "", ([], []))[1]


def missing_required(u: dict) -> list[str]:
    """Open REQUIRED slots in ask order. item_type comes first when it is unknown."""
    t = u.get("item_type")
    if t not in ITEM_TYPES:
        return ["item_type"]
    return [f for f in required(t) if not _filled(u, f)]


def ready_for_research(u: dict, confirmed: bool) -> bool:
    """The §10.3 gate: every REQUIRED slot filled AND the summary card confirmed."""
    return confirmed and not missing_required(u)


def summary_card(u: dict) -> dict:
    """ui for the confirm_details interrupt (ADR 0003 §10.5): details/labels keyed by slot."""
    t = u.get("item_type")
    keys = ["item_type"] + required(t) + [f for f in nice(t) if _filled(u, f)]
    details = {f: u.get(f) for f in keys}
    if "year" in details and not u.get("year") and u.get("age_months"):   # an age, not a year (#233 review)
        import datetime
        details["year"] = datetime.date.today().year - round(int(u["age_months"]) / 12)
    return {"type": "details_summary", "item_type": t, "details": details,
            "labels": {f: LABELS.get(f, f) for f in keys}, "required": ["item_type"] + required(t),
            "nice_to_have": [f for f in nice(t) if not _filled(u, f)], "missing": missing_required(u),
            "options": ["confirm", "edit"]}
