"""clarify: the broker turn (ADR 0003 §8.3.2 + §9).

Slot choice is deterministic: CRITICAL fields first, then ad-value fields, never a slot that is
known, unknown ("don't know") or already asked; at most 2 per turn; stop when every CRITICAL slot
is filled or unknown, after MAX_TURNS follow-ups, or when the seller says "that's all / bas".
The LLM (optional) only phrases the turn."""
from __future__ import annotations

import re

from .understand import BRANDS, summary

CRITICAL = {"Vehicles": ["brand", "model", "km"], "Mobiles": ["model", "storage"], "Electronics": ["model"]}
DEFAULT_CRITICAL = ["model"]
# REQUIRED: research never starts without these; "don't know" re-asks with chips + help (P0 2026-12-29)
REQUIRED = {"Vehicles": ["brand", "model"]}
VEHICLE_MAKES = ["Maruti", "Hyundai", "Tata", "Mahindra", "Honda", "Toyota", "Kia", "Hero", "Bajaj", "TVS",
                 "Royal Enfield"]
IDENTIFY_HELP = ("No problem. The make and model are printed on the RC card (\"Maker's name\" and \"Model\"), "
                 "on the badge at the back, or in the owner's manual. You can also pick one below or upload a "
                 "photo of the back.")
MAX_PER_TURN = 2
MAX_TURNS = 4
MAX_ASKS = 2
AD_VALUE = {"Mobiles": ["has_bill", "warranty_months", "accessories"],
            "Electronics": ["has_bill", "warranty_months", "accessories"],
            "Vehicles": ["accessories"]}
DEFAULT_AD_VALUE = ["accessories"]
STOP_RE = re.compile(r"\b(that'?s all|thats it|that'?s it|bas|bass|nothing else|bas itna|itna hi)\b", re.I)
STOP_MAX_WORDS = 4
DONT_KNOW_RE = re.compile(r"don'?t know|dont know|not sure|no idea|idk|pata nahi|pata nhi|pta nahi|maloom nahi|"
                          r"malum nahi|yaad nahi|nahi pata", re.I)


def critical_fields(u: dict) -> list[str]:
    return CRITICAL.get(u.get("category") or "", DEFAULT_CRITICAL)


def missing_critical(u: dict, asked: list[str] | None = None) -> list[str]:
    asked = set(asked or [])
    out = [f for f in critical_fields(u) if u.get(f) in (None, "", []) and f not in asked]
    if u.get("category") == "Furniture":      # furniture rarely has a "model"; brand/type is enough
        out = [f for f in out if f != "model"] if (u.get("brand") or u.get("variant")) else out
    return out[:MAX_PER_TURN]


FIELD_WORDS = {"km": r"\bkm|kilomet|chali|odometer", "storage": r"storage|\bgb\b|memory", "model": r"model",
               "has_bill": r"\bbill|invoice", "warranty_months": r"warrant|guarantee",
               "accessories": r"box|charger|accessor|papers|helmet"}


def dont_know_fields(text: str, asked: list[str], answered: dict) -> list[str]:
    """'km pata nahi' -> only km; a bare 'pata nahi' -> every unanswered field asked this turn."""
    if not DONT_KNOW_RE.search(text or ""):
        return []
    open_ = [f for f in asked if answered.get(f) in (None, "", [])]
    named = [f for f in open_ if re.search(FIELD_WORDS.get(f, re.escape(f)), text, re.I)]
    return named or open_


def is_stop(text: str, filled_new: bool) -> bool:
    """"bas" usually means "just/only" in Hinglish ("bas 2 saal purani hai"): a stop only when the
    message is basically the phrase (≤ 4 words) or it added no new details."""
    if not STOP_RE.search(text or ""):
        return False
    return len(text.split()) <= STOP_MAX_WORDS or not filled_new


def _empty(u, f):
    return u.get(f) in (None, "", [])


def required_missing(u: dict) -> list[str]:
    return [f for f in REQUIRED.get(u.get("category") or "", []) if _empty(u, f)]


def open_critical(u: dict, unknown=None) -> list[str]:
    """CRITICAL slots still empty and not marked unknown (the stop rule looks only at these)."""
    unknown = set(unknown or []) - set(REQUIRED.get(u.get("category") or "", []))
    out = [f for f in critical_fields(u) if f not in unknown and _empty(u, f)]
    if u.get("category") == "Furniture" and (u.get("brand") or u.get("variant")):
        out = [f for f in out if f != "model"]
    return out


def next_slots(u: dict, unknown=None, asked=None) -> list[str]:
    """Up to 2 slots to ask now, by price impact. [] = stop asking."""
    asked = list(asked or [])
    # a slot asked twice without an answer is dropped (no nagging); once is fine to re-ask
    req = required_missing(u)
    skip = (set(unknown or []) | {f for f in asked if asked.count(f) >= MAX_ASKS}) - set(req)
    crit = [f for f in open_critical(u, unknown) if f not in skip]
    if not crit:
        return []
    extra = [f for f in AD_VALUE.get(u.get("category") or "", DEFAULT_AD_VALUE) if f not in skip and _empty(u, f)]
    return (crit + extra)[:MAX_PER_TURN]


def ack(u: dict, corrected: bool = False) -> str:
    """'Got it, …' built only from what the seller said (no invented facts)."""
    return ("Updated: " if corrected else "Got it: ") + summary(u) + "."


def choices_for(field: str, u: dict) -> list[str]:
    if field == "brand" and u.get("category") == "Vehicles":
        return VEHICLE_MAKES[:8]
    if field == "model" and u.get("brand"):
        return list(BRANDS.get(str(u["brand"]).lower(), ("", []))[1])[:6]
    if field == "storage":
        return ["64GB", "128GB", "256GB", "512GB"]
    if field == "has_bill":
        return ["Yes", "No"]
    if field == "km":
        return ["under 10,000 km", "10,000–25,000 km", "25,000–50,000 km", "over 50,000 km"]
    return []


def question(fields: list[str], u: dict) -> tuple[str, dict]:
    parts = []
    choices = {}
    for f in fields:
        opts = choices_for(f, u)
        if opts:
            choices[f] = opts
        if f == "brand":
            parts.append("Which make is it" + (f": {', '.join(opts[:5])}…?" if opts else "?"))
        elif f == "model":
            who = u.get("brand") or "it"
            parts.append(f"Which {who} model is it" + (f": {', '.join(opts[:4])}?" if opts else "?"))
        elif f == "km":
            parts.append("Roughly how many km has it done?")
        elif f == "storage":
            parts.append("How much storage does it have (e.g. 128GB)?")
        elif f == "has_bill":
            parts.append("Do you still have the bill?")
        elif f == "warranty_months":
            parts.append("Is any warranty left?")
        elif f == "accessories":
            parts.append("Anything that comes with it (box, charger, papers…)?")
        else:
            parts.append(f"What's the {f.replace('_', ' ')}?")
    if len(parts) == 2:
        parts[1] = "And " + parts[1][0].lower() + parts[1][1:]
    return " ".join(parts), choices
