"""clarify: the broker turn (ADR 0003 §8.3.2 + §9).

Slot choice is deterministic: CRITICAL fields first, then ad-value fields, never a slot that is
known, unknown ("don't know") or already asked; at most 2 per turn; stop when every CRITICAL slot
is filled or unknown, after MAX_TURNS follow-ups, or when the seller says "that's all / bas".
The LLM (optional) only phrases the turn."""
from __future__ import annotations

import re

from .understand import BRANDS, normalize, summary
from . import slots as S

# kept for callers that ask what changes the price (decide-time re-research)
CRITICAL = {"Vehicles": ["brand", "model", "km"], "Mobiles": ["model", "storage"], "Electronics": ["model"]}
DEFAULT_CRITICAL = ["model"]
VEHICLE_MAKES = ["Maruti", "Hyundai", "Tata", "Mahindra", "Honda", "Toyota", "Kia", "Hero", "Bajaj", "TVS",
                 "Royal Enfield"]
IDENTIFY_HELP = ("No problem. The make and model are printed on the RC card (\"Maker's name\" and \"Model\"), "
                 "on the badge at the back, or in the owner's manual. You can also pick one below or upload a photo.")
HELP = {   # extra tips; slots.HELP wins where both exist
    "brand": "The make is on the RC card (\"Maker's name\"), the badge on the body, or the bill.",
    "model": "The model is on the RC card (\"Model\"), the badge at the back, or in Settings > About for phones.",
    "year": "The year is on the RC card (\"Date of registration\"), the bill or the warranty card.",
    "fuel": "It's on the RC card (\"Fuel used\") or the fuel-lid sticker.",
    "transmission": "Is there a clutch pedal? Then it's manual; no clutch means automatic.",
    "condition": "Pick the closest: like new, good, fair or poor.",
    "city": "The city where the buyer can see it.",
    "has_bill_box": "Just say if you still have the bill and/or the box.",
    "working": "Does it switch on and work normally?",
    "what": "Just tell me what it is, e.g. sofa, study table, cycle.",
    "material_or_size": "Material or size is enough, e.g. wooden, 3 seater, 6 ft.",
    "item_type": "Bike, scooter or car?",
}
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
    """Open REQUIRED slots (ADR 0003 §10, slots.py is the source of truth)."""
    return S.missing_required(normalize(u))


def required_slots(u: dict) -> list[str]:
    return ["item_type"] + S.required(normalize(u).get("item_type"))


def slot_filled(u: dict, f: str) -> bool:
    return S._filled(normalize(u), f)


def open_critical(u: dict, unknown=None) -> list[str]:
    """CRITICAL slots still empty and not marked unknown (the stop rule looks only at these)."""
    unknown = set(unknown or []) - set(required_slots(u))
    out = [f for f in critical_fields(u) if f not in unknown and _empty(u, f)]
    if u.get("category") == "Furniture" and (u.get("brand") or u.get("variant")):
        out = [f for f in out if f != "model"]
    return out


def next_slots(u: dict, unknown=None, asked=None) -> list[str]:
    """Up to 2 REQUIRED slots to ask now (ADR 0003 §10). [] = stop asking. "don't know" never skips one;
    nice-to-haves are edited on the summary card. ``unknown``/``asked`` are kept for callers."""
    return required_missing(u)[:MAX_PER_TURN]


def ack(u: dict, corrected: bool = False) -> str:
    """'Got it, …' built only from what the seller said (no invented facts)."""
    return ("Updated: " if corrected else "Got it: ") + summary(u) + "."


BIKE_MAKES = ["Hero", "Honda", "Bajaj", "TVS", "Royal Enfield", "Yamaha", "Suzuki"]
CAR_MAKES = ["Maruti", "Hyundai", "Tata", "Mahindra", "Honda", "Toyota", "Kia"]


def help_tips(fields: list[str], item_type: str | None = None) -> list[str]:
    """ADR §10.5: a list of short where-to-look tips (no repeat of the reply), only ones that fit the item type."""
    vehicle = item_type in ("bike", "scooter", "car")
    out = []
    for f in fields:
        for tip in filter(None, [S.HELP.get(f), HELP.get(f)]):
            for t in re.split(r"(?<=[.!?])\s+", tip):
                t = t.strip().rstrip(".")
                if vehicle:
                    t = re.sub(r",? or in Settings.*$", "", t)
                if t and not re.search(r"pick one|upload a photo|options", t, re.I) and t not in out:
                    out.append(t)
    return out[:4]


def help_for(fields: list[str]) -> str:
    """Short reply prefix for help mode; the tips go in ui.help.tips."""
    return "No problem, let's find it together." if fields else ""


def choices_for(field: str, u: dict) -> list[str]:
    if field == "item_type" and u.get("category") == "Vehicles":
        return ["bike", "scooter", "car"]
    if field == "item_type":
        return list(S.ITEM_TYPES)
    if field == "brand" and u.get("category") == "Vehicles":
        return CAR_MAKES if u.get("item_type") == "car" else BIKE_MAKES if u.get("item_type") else VEHICLE_MAKES[:8]
    if field in S.CHOICES and field not in ("km", "storage"):
        return list(S.CHOICES[field])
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
        if f == "item_type":
            parts.append("Is it a bike, scooter or car?" if u.get("category") == "Vehicles"
                         else "What kind of item is it?")
        elif f in ("year", "age_months", "fuel", "transmission", "condition", "city", "working", "has_bill_box",
                   "what", "material_or_size"):
            parts.append({"year": "Which year is it from (or how old)?", "age_months": "How old is it roughly?", "fuel": "Petrol, diesel, CNG or electric?",
                          "transmission": "Manual or automatic?", "condition": "How's the condition overall?",
                          "city": "Which city is it in?", "working": "Is everything working fine?",
                          "has_bill_box": "Do you have the bill or the box?", "what": "What exactly are you selling?",
                          "material_or_size": "What's it made of, or what size is it?"}[f])
        elif f == "brand":
            parts.append("Which make is it" + (f": {', '.join(opts[:5])}…?" if opts else "?"))
        elif f == "model":
            who = f"{u['brand']} " if u.get("brand") else ""
            parts.append(f"Which {who}model is it" + (f": {', '.join(opts[:4])}?" if opts else "?"))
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
    if field == "item_type":
        for vt, pat in (("scooter", r"scoot"), ("car", r"\bcar\b|gaadi|gadi"), ("bike", r"bike|motorcycle"),
                        ("mobile", r"mobile|phone"), ("electronics", r"laptop|tv|camera|electronic"),
                        ("furniture", r"furniture|sofa|table|chair|bed"), ("other", r"other")):
            if re.search(pat, t):
                return {"item_type": vt, "category": S.CATEGORY_OF[vt]}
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
        for c, pat in (("new", r"^new$|sealed|unused"), ("like_new", r"like.new|mint|excellent|naya"), ("good", r"good|achha|accha|acha|theek"),
                       ("fair", r"fair|okay|ok\b|average"), ("poor", r"poor|bad|kharab")):
            if re.search(pat, t):
                return {"condition": c}
    if field in ("year", "age_months"):
        m = re.search(r"\b(19[89]\d|20[0-3]\d)\b", t)
        if m:
            return {"year": int(m.group(1))}
        if "under 1" in t or "less than" in t or t.startswith("<1"):
            return {"age_months": 6}
        m = re.search(r"(?:over\s*)?(\d+)\s*y?\s*\+|over\s*(\d+)", t)
        if m:
            return {"age_months": (int(m.group(1) or m.group(2)) + 1) * 12}
        m = re.search(r"(\d+)\s*-\s*(\d+)", t)
        if m and field in ("year", "age_months"):
            return {"age_months": round((int(m.group(1)) + int(m.group(2))) / 2 * 12)}
        m = re.search(r"(\d+(?:\.\d)?)\s*(year|yr|saal|month|mahin)", t)
        if m:
            n = float(m.group(1))
            return {"age_months": int(n * 12) if m.group(2)[0] in "ys" else int(n)}
    if field == "working":
        if re.search(r"not working|kharab|dead|band", t):
            return {"working": "no", "condition": "poor"}
        if re.search(r"partly|minor|thoda|issue", t):
            return {"working": "partly"}
        if re.search(r"^no$|\bno\b", t):
            return {"working": "no", "condition": "poor"}
        if re.search(r"yes|working|chalu|haan|ha\b|fine|perfect", t):
            return {"working": "yes"}
    if field == "has_bill_box":
        if re.search(r"none|neither|nothing|kuch nahi|no\b", t) and not re.search(r"bill|box", t.replace("no bill", "")):
            return {"has_bill_box": "none", "has_bill": "no"}
        bill = bool(re.search(r"bill|invoice|both", t)) and not re.search(r"no bill|without bill", t)
        box = bool(re.search(r"\bbox|both", t)) and not re.search(r"no box|only bill", t)
        v = "both" if bill and box else "bill" if bill else "box" if box else None
        return {"has_bill_box": v, "has_bill": "yes" if bill else "no"} if v else {}
    if field == "what":
        words = [w for w in t.split() if not w.isdigit()]
        if 0 < len(words) <= 4:
            return {"what": " ".join(words)[:40]}
    if field == "material_or_size":
        m = re.search(_MATERIAL, t)
        if m or len(t.split()) <= 5:
            return {"material_or_size": (m.group(0) if m else text.strip())[:40]}
    if field == "km":
        if t.startswith("<10"):
            return {"km": 5000}
        m = re.search(r"(\d+)\s*-\s*(\d+)\s*k", t)
        if m:
            return {"km": (int(m.group(1)) + int(m.group(2))) * 500}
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
        m = re.search(r"(\d{2,4})\s*(gb|tb)?\b", t)
        if m:
            return {"storage": f"{m.group(1)}{(m.group(2) or 'gb').upper()}"}
    if field == "brand":
        from .understand import BRANDS
        for b in sorted(BRANDS, key=len, reverse=True):
            if re.search(rf"\b{re.escape(b)}\b", t):
                return {"brand": b.title() if b not in ("hp", "tvs") else b.upper()}
        if len(t.split()) <= 2 and t.replace(" ", "").isalpha():
            return {"brand": text.strip().title()}
    return {}
