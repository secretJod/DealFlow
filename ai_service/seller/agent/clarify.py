"""clarify: ask only price-critical fields that are missing and not yet asked (ADR 0003 §8.3.2)."""
from __future__ import annotations

from .understand import BRANDS

CRITICAL = {"Vehicles": ["model", "km"], "Mobiles": ["model", "storage"], "Electronics": ["model"]}
DEFAULT_CRITICAL = ["model"]
MAX_PER_TURN = 2


def critical_fields(u: dict) -> list[str]:
    return CRITICAL.get(u.get("category") or "", DEFAULT_CRITICAL)


def missing_critical(u: dict, asked: list[str] | None = None) -> list[str]:
    asked = set(asked or [])
    out = [f for f in critical_fields(u) if u.get(f) in (None, "", []) and f not in asked]
    if u.get("category") == "Furniture":      # furniture rarely has a "model"; brand/type is enough
        out = [f for f in out if f != "model"] if (u.get("brand") or u.get("variant")) else out
    return out[:MAX_PER_TURN]


def choices_for(field: str, u: dict) -> list[str]:
    if field == "model" and u.get("brand"):
        return list(BRANDS.get(str(u["brand"]).lower(), ("", []))[1])[:6]
    if field == "storage":
        return ["64GB", "128GB", "256GB", "512GB"]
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
        if f == "model":
            who = u.get("brand") or "it"
            parts.append(f"Which {who} model is it" + (f": {', '.join(opts[:4])}?" if opts else "?"))
        elif f == "km":
            parts.append("Roughly how many km has it done?")
        elif f == "storage":
            parts.append("How much storage does it have (e.g. 128GB)?")
        else:
            parts.append(f"What's the {f.replace('_', ' ')}?")
    if len(parts) == 2:
        parts[1] = "And " + parts[1][0].lower() + parts[1][1:]
    return " ".join(parts), choices
