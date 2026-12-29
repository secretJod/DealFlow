"""plan_queries: 2-4 specific queries + include_domains; every retry is a new query set (ADR §8.3.3)."""
from __future__ import annotations

import datetime
from typing import Callable

from ..tools import PHONE_RE
from .understand import title_of, vehicle_type_of

DOMAINS = {
    "Vehicles": ["olx.in", "bikedekho.com", "bikewale.com", "cardekho.com", "carwale.com", "droom.in"],
    "Mobiles": ["olx.in", "cashify.in", "quikr.com", "smartprix.com"],
    "Electronics": ["olx.in", "cashify.in", "quikr.com", "smartprix.com"],
    "Furniture": ["olx.in", "quikr.com", "pepperfry.com"],
}
VEHICLE_DOMAINS = {
    "bike": ["olx.in", "bikedekho.com", "bikewale.com", "droom.in"],
    "scooter": ["olx.in", "bikedekho.com", "bikewale.com", "droom.in"],
    "car": ["olx.in", "cardekho.com", "carwale.com", "cars24.com", "spinny.com", "droom.in"],
}


def domains_for(u: dict) -> list[str] | None:
    if u.get("category") == "Vehicles":
        vt = u.get("vehicle_type") or vehicle_type_of(title_of(u), u.get("brand"))
        return VEHICLE_DOMAINS.get(vt) if vt else None     # unknown sub-type: never default to car sites
    return DOMAINS.get(u.get("category") or "")


def item_name(u: dict) -> str:
    """Searchable name: brand/model (+ the vehicle sub-type). Never just the category (P0 2026-12-29)."""
    name = title_of(u)
    vt = (u.get("vehicle_type") or vehicle_type_of(name, u.get("brand"))) if u.get("category") == "Vehicles" else None
    if vt and vt not in name.lower():
        name = f"{name} {vt}".strip()
    if u.get("fuel") and u.get("vehicle_type") == "car":
        name = f"{name} {u['fuel']}"
    return name if (u.get("brand") or u.get("model")) else ""


STRATEGY = {1: "specific: model + year + city, Indian marketplaces",
            2: "broader: drop the city, use a year range, any site",
            3: "broadest: model family + resale value / depreciation, any site"}


def _norm(q: str) -> str:
    return " ".join(q.lower().split())


def _year(u: dict) -> int | None:
    if u.get("year"):
        return int(u["year"])
    if u.get("age_months"):
        return datetime.date.today().year - round(int(u["age_months"]) / 12)
    return None


def template_queries(u: dict, attempt: int) -> tuple[list[str], str]:
    name = item_name(u)
    family = " ".join(filter(None, [u.get("brand"), u.get("model")])) or name
    y, city = _year(u), u.get("city")
    used_word = "second hand" if u.get("category") != "Vehicles" else "used"
    if attempt <= 1:
        qs = [f"{name} {y or ''} {used_word} price {city or 'India'}",
              f"{used_word} {name} {round(u['age_months'] / 12) if u.get('age_months') else ''} year old resale value India"]
        if u.get("km"):
            qs.append(f"{name} {y or ''} {u['km'] // 1000}k km used price")
    elif attempt == 2:
        yr = f"{y - 1}-{y + 1}" if y else ""
        qs = [f"{name} {yr} used price India", f"sell old {name} price {yr}", f"{name} resale price olx"]
    else:
        qs = [f"{family} resale value depreciation India", f"{family} second hand market price",
              f"how much can I sell my {family} for"]
    new_q = f"{name} new price India" if attempt <= 1 else (f"{name} ex-showroom price" if u.get("category") == "Vehicles"
                                                             else f"{name} launch price India")
    return [" ".join(q.split()) for q in qs], " ".join(new_q.split())


def plan(u: dict, attempt: int = 1, history: list[list[str]] | None = None,
         llm_json: Callable | None = None) -> tuple[list[str], list[str] | None, dict]:
    """Return (queries incl. the new-price query, include_domains or None, usage)."""
    history = history or []
    if not item_name(u):                                      # no brand/model: nothing specific to search for
        return [], None, {"llm": "none", "skipped": "no brand or model"}
    seen = {_norm(q) for qs in history for q in qs}
    usage = {"llm": "none"}
    queries, new_q = template_queries(u, attempt)
    if llm_json is not None:
        try:
            item = {k: v for k, v in u.items() if k != "confidence"}
            data, uu = llm_json("plan_queries", {"n": "2-3", "item": item, "attempt": str(attempt),
                                                 "strategy": STRATEGY.get(attempt, STRATEGY[3]),
                                                 "history": [q for qs in history for q in qs]})
            llm_q = [str(q)[:150] for q in data.get("queries") or [] if isinstance(q, str) and q.strip()]
            if llm_q:
                queries = llm_q[:3]
            if isinstance(data.get("new_price_query"), str) and data["new_price_query"].strip():
                new_q = data["new_price_query"][:150]
            usage = {"llm": "ok", **(uu or {})}
        except Exception as exc:
            usage = {"llm": f"fallback:{type(exc).__name__}"}
    out = []
    for q in queries + [new_q]:
        q = PHONE_RE.sub("", " ".join(str(q).split()))       # never send numbers that look like phones
        if q and _norm(q) not in seen and _norm(q) not in {_norm(x) for x in out}:
            out.append(q)
    if not [q for q in out if q != new_q]:                    # LLM/template repeated history: force new wording
        out = [f"{item_name(u)} price attempt {attempt} second hand India"] + out
    domains = domains_for(u) if attempt <= 1 else None
    return out[:4], domains, usage
