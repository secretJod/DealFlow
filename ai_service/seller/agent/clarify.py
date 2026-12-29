"""clarify: the broker turn (ADR 0003 §8.3.2 + §9).

Slot choice is deterministic: CRITICAL fields first, then ad-value fields, never a slot that is
known, unknown ("don't know") or already asked; at most 2 per turn; stop when every CRITICAL slot
is filled or unknown, after MAX_TURNS follow-ups, or when the seller says "that's all / bas".
The LLM (optional) only phrases the turn."""
from __future__ import annotations

import re

from .understand import BRANDS, summary
from .understand import title_of as title_of_u

# Client requirement 2026-12-29: REQUIRED details per item type before ANY price research.
# Virtual slots: "age" = year or age_months; "bill_box" = has_bill or a box in accessories; "item" = what it is;
# "size" = material or size/variant. A required slot is never skipped by "don't know": the seller gets help instead.
REQUIRED_BY_TYPE = {
    "bike": ["brand", "model", "age", "km", "condition", "city"],
    "scooter": ["brand", "model", "age", "km", "condition", "city"],
    "car": ["brand", "model", "age", "fuel", "transmission", "km", "city", "condition"],
    "Mobiles": ["brand", "model", "storage", "age", "condition", "bill_box"],
    "Electronics": ["brand", "model", "age", "condition", "working"],
    "Furniture": ["item", "size", "age", "condition", "city"],
    "Other": ["item", "size", "age", "condition", "city"],
}
NICE_TO_HAVE = {"bike": ["variant", "owners", "accessories", "insurance"],
                "scooter": ["variant", "owners", "accessories", "insurance"],
                "car": ["variant", "owners", "insurance", "accident"]}
LABELS = {"vehicle_type": "Type", "brand": "Brand", "model": "Model", "age": "Year / age", "km": "Kilometres",
          "condition": "Condition", "city": "City", "fuel": "Fuel", "transmission": "Transmission",
          "storage": "Storage", "bill_box": "Bill / box", "working": "Working?", "item": "What it is",
          "size": "Material / size", "variant": "Variant", "owners": "Owners", "insurance": "Insurance",
          "accident": "Accident history", "accessories": "Comes with"}
# kept for callers that ask what changes the price (decide-time re-research)
CRITICAL = {"Vehicles": ["brand", "model", "km"], "Mobiles": ["model", "storage"], "Electronics": ["model"]}
DEFAULT_CRITICAL = ["model"]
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


def type_key(u: dict) -> str | None:
    cat = u.get("category")
    if cat == "Vehicles":
        return u.get("vehicle_type")          # None -> ask bike / scooter / car first
    return cat if cat in REQUIRED_BY_TYPE else ("Other" if cat else None)


def required_slots(u: dict) -> list[str]:
    if not u.get("category"):
        return ["item"]
    if u.get("category") == "Vehicles" and not u.get("vehicle_type"):
        return ["vehicle_type", "brand", "model"]
    return REQUIRED_BY_TYPE.get(type_key(u) or "Other", REQUIRED_BY_TYPE["Other"])


def slot_filled(u: dict, f: str) -> bool:
    if f == "age":
        return bool(u.get("year") or u.get("age_months"))
    if f == "bill_box":
        return u.get("has_bill") not in (None, "") or "box" in (u.get("accessories") or [])
    if f == "item":
        return bool(u.get("model") or u.get("brand") or u.get("variant") or u.get("item"))
    if f == "size":
        return bool(u.get("material") or u.get("variant") or u.get("size"))
    return u.get(f) not in (None, "", [])


def details_view(u: dict) -> dict:
    """Summary-card rows: required + nice-to-have slots, display values (None = still missing)."""
    def val(f):
        if f == "age":
            return str(u["year"]) if u.get("year") else (f"{u['age_months']} months" if u.get("age_months") else None)
        if f == "bill_box":
            if not slot_filled(u, f):
                return None
            bits = [("bill" if u.get("has_bill") == "yes" else "no bill") if u.get("has_bill") else "",
                    "box" if "box" in (u.get("accessories") or []) else ""]
            return ", ".join(b for b in bits if b)
        if f == "item":
            return u.get("item") or title_of_u(u) or None
        if f == "size":
            return u.get("material") or u.get("size") or u.get("variant")
        v = u.get(f)
        if isinstance(v, list):
            return ", ".join(map(str, v)) or None
        return None if v in (None, "") else str(v).replace("_", " ")
    req = required_slots(u)
    nice = [f for f in NICE_TO_HAVE.get(type_key(u) or "", []) if f not in req]
    return {"details": {f: val(f) for f in req + nice}, "labels": {f: LABELS.get(f, f) for f in req + nice},
            "required": req}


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
    return [f for f in required_slots(u) if not slot_filled(u, f)]


def open_critical(u: dict, unknown=None) -> list[str]:
    """CRITICAL slots still empty and not marked unknown (the stop rule looks only at these)."""
    unknown = set(unknown or []) - set(required_slots(u))
    out = [f for f in critical_fields(u) if f not in unknown and _empty(u, f)]
    if u.get("category") == "Furniture" and (u.get("brand") or u.get("variant")):
        out = [f for f in out if f != "model"]
    return out


def next_slots(u: dict, unknown=None, asked=None) -> list[str]:
    """Up to 2 slots to ask now, by price impact. [] = stop asking."""
    asked = list(asked or [])
    # a slot asked twice without an answer is dropped (no nagging); once is fine to re-ask
    req = required_missing(u)
    if req:
        return req[:MAX_PER_TURN]
    skip = set(unknown or []) | {f for f in asked if asked.count(f) >= MAX_ASKS}
    crit = [f for f in open_critical(u, unknown) if f not in skip]
    if not crit:
        return []
    extra = [f for f in AD_VALUE.get(u.get("category") or "", DEFAULT_AD_VALUE) if f not in skip and _empty(u, f)]
    return (crit + extra)[:MAX_PER_TURN]


def ack(u: dict, corrected: bool = False) -> str:
    """'Got it, …' built only from what the seller said (no invented facts)."""
    return ("Updated: " if corrected else "Got it: ") + summary(u) + "."


BIKE_MAKES = ["Hero", "Honda", "Bajaj", "TVS", "Royal Enfield", "Yamaha", "Suzuki"]
CAR_MAKES = ["Maruti", "Hyundai", "Tata", "Mahindra", "Honda", "Toyota", "Kia"]


def help_for(fields: list[str]) -> str:
    tips = [HELP[f] for f in fields if f in HELP]
    return ("No problem. " + " ".join(tips) + " You can also pick from the options or upload a photo.") if tips \
        else IDENTIFY_HELP


def choices_for(field: str, u: dict) -> list[str]:
    if field == "vehicle_type":
        return ["Bike", "Scooter", "Car"]
    if field == "brand" and u.get("category") == "Vehicles":
        return CAR_MAKES if u.get("vehicle_type") == "car" else BIKE_MAKES if u.get("vehicle_type") else VEHICLE_MAKES[:8]
    if field == "condition":
        return ["Like new", "Good", "Fair", "Poor"]
    if field == "fuel":
        return ["Petrol", "Diesel", "CNG", "Electric"]
    if field == "transmission":
        return ["Manual", "Automatic"]
    if field == "age":
        return ["Under 1 year", "1-2 years", "3-5 years", "Over 5 years"]
    if field == "working":
        return ["Yes, fully working", "Minor issues", "Not working"]
    if field == "bill_box":
        return ["Bill + box", "Only bill", "Only box", "Neither"]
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
        if f == "vehicle_type":
            parts.append("Is it a bike, scooter or car?")
        elif f in ("age", "fuel", "transmission", "condition", "city", "working", "bill_box", "item", "size"):
            parts.append({"age": "Which year is it from (or how old)?", "fuel": "Petrol, diesel, CNG or electric?",
                          "transmission": "Manual or automatic?", "condition": "How's the condition overall?",
                          "city": "Which city is it in?", "working": "Is everything working fine?",
                          "bill_box": "Do you have the bill or the box?", "item": "What exactly are you selling?",
                          "size": "What's it made of, or what size is it?"}[f])
        elif f == "brand":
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


_FUEL = (("electric", r"electric|\bev\b|battery"), ("cng", r"\bcng\b"), ("diesel", r"diesel"), ("petrol", r"petrol"),
         ("hybrid", r"hybrid"))
_MATERIAL = r"wood(?:en)?|sheesham|teak|metal|steel|iron|plastic|glass|leather|fabric|cane|marble|plywood"


def parse_slot(field: str, text: str) -> dict:
    """A bare / chip answer for one asked slot -> understood updates (rules only; never guesses)."""
    import datetime
    t = (text or "").strip().lower()
    if not t or DONT_KNOW_RE.search(t):
        return {}
    if field == "vehicle_type":
        for vt in ("scooter", "car", "bike"):
            if re.search({"scooter": r"scoot", "car": r"\bcar\b|gaadi|gadi", "bike": r"bike|motorcycle"}[vt], t):
                return {"vehicle_type": vt}
    if field == "fuel":
        for name, pat in _FUEL:
            if re.search(pat, t):
                return {"fuel": name}
    if field == "transmission":
        if re.search(r"auto|\bamt\b|\bcvt\b|\bdct\b", t):
            return {"transmission": "automatic"}
        if re.search(r"manual|gear|clutch", t):
            return {"transmission": "manual"}
    if field == "condition":
        for c, pat in (("like_new", r"like new|mint|excellent|naya"), ("good", r"good|achha|accha|acha|theek"),
                       ("fair", r"fair|okay|ok\b|average"), ("poor", r"poor|bad|kharab")):
            if re.search(pat, t):
                return {"condition": c}
    if field == "age":
        m = re.search(r"\b(19[89]\d|20[0-3]\d)\b", t)
        if m:
            return {"year": int(m.group(1))}
        if "under 1" in t or "less than" in t:
            return {"age_months": 6}
        m = re.search(r"over\s*(\d+)", t)
        if m:
            return {"age_months": (int(m.group(1)) + 1) * 12}
        m = re.search(r"(\d+)\s*-\s*(\d+)", t)
        if m:
            return {"age_months": round((int(m.group(1)) + int(m.group(2))) / 2 * 12)}
        m = re.search(r"(\d+(?:\.\d)?)\s*(year|yr|saal|month|mahin)", t)
        if m:
            n = float(m.group(1))
            return {"age_months": int(n * 12) if m.group(2)[0] in "ys" else int(n)}
    if field == "working":
        if re.search(r"not working|kharab|dead|band", t):
            return {"working": "not working", "condition": "poor"}
        if re.search(r"minor|thoda|issue", t):
            return {"working": "minor issues"}
        if re.search(r"yes|working|chalu|haan|ha\b|fine|perfect", t):
            return {"working": "yes"}
    if field == "bill_box":
        bill = "yes" if re.search(r"bill|invoice|both", t) and not re.search(r"no bill|neither|without bill", t) else "no"
        box = bool(re.search(r"\bbox|both", t)) and not re.search(r"neither|no box|only bill", t)
        return {"has_bill": bill, **({"accessories": ["box"]} if box else {})}
    if field == "item":
        words = [w for w in t.split() if not w.isdigit()]
        if 0 < len(words) <= 4:
            return {"item": " ".join(words)[:40]}
    if field == "size":
        m = re.search(_MATERIAL, t)
        if m:
            return {"material": m.group(0)}
        if len(t.split()) <= 5:
            return {"size": text.strip()[:40]}
    if field == "km":
        m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|hazar|lakh)?", t)
        if m:
            n = float(m.group(1).replace(",", ""))
            n *= 1000 if m.group(2) in ("k", "thousand", "hazar") else 100000 if m.group(2) == "lakh" else 1
            if m.group(2) or n >= 100:
                return {"km": int(n)}
    if field == "city":
        from .understand import CITIES
        for c in CITIES:
            if c.lower() in t:
                return {"city": c}
        if len(t.split()) <= 2 and t.replace(" ", "").isalpha():
            return {"city": text.strip().title()}
    if field == "storage":
        m = re.search(r"(\d{2,4})\s*(gb|tb)", t)
        if m:
            return {"storage": f"{m.group(1)}{m.group(2).upper()}"}
    if field == "brand":
        from .understand import BRANDS
        for b in sorted(BRANDS, key=len, reverse=True):
            if re.search(rf"\b{re.escape(b)}\b", t):
                return {"brand": b.title() if b not in ("hp", "tvs") else b.upper()}
        if len(t.split()) <= 2 and t.replace(" ", "").isalpha():
            return {"brand": text.strip().title()}
    return {}
