"""understand node logic: free text (any phrasing) -> structured `understood` dict (ADR 0003 §8.2).

Two layers, merged: a deterministic rule extractor (always runs, handles Hinglish/typos for the common
cases, never guesses) and Groq JSON mode (richer, but may fail or hallucinate). Rule values for numbers
(age, km, year, storage) win over the LLM when both exist, because rules only fire on literal text.
"""
from __future__ import annotations

import re
from typing import Callable

KEYS = ("category", "brand", "model", "variant", "year", "age_months", "km", "usage", "condition", "defects",
        "city", "accessories", "storage", "has_bill", "warranty_months", "reason_for_selling", "expected_price",
        "confidence", "item_type", "fuel", "transmission", "working", "material_or_size", "what", "owners",
        "insurance", "papers", "accident_history", "has_bill_box")
CONDITIONS = ("new", "like_new", "good", "fair", "poor")
CATEGORIES = ("Vehicles", "Mobiles", "Electronics", "Furniture", "Fashion", "Home", "Books", "Sports", "Other")

# brand -> (category, known models for clarify choices / model detection)
BRANDS = {
    "honda": ("Vehicles", ["Shine", "Unicorn", "Activa", "SP 125", "Hornet", "Dio", "City", "Amaze"]),
    "hero": ("Vehicles", ["Splendor", "HF Deluxe", "Passion", "Glamour", "Xtreme", "Destini"]),
    "bajaj": ("Vehicles", ["Pulsar", "Platina", "CT 100", "Avenger", "Dominar", "Chetak"]),
    "tvs": ("Vehicles", ["Apache", "Jupiter", "Ntorq", "Raider", "XL100", "Star City"]),
    "royal enfield": ("Vehicles", ["Classic 350", "Bullet 350", "Hunter 350", "Meteor 350", "Himalayan"]),
    "yamaha": ("Vehicles", ["FZ", "R15", "MT-15", "Fascino", "Ray ZR"]),
    "suzuki": ("Vehicles", ["Access", "Gixxer", "Burgman"]),
    "maruti": ("Vehicles", ["Swift", "Baleno", "Alto", "Wagon R", "Dzire", "Brezza"]),
    "hyundai": ("Vehicles", ["i20", "Creta", "Venue", "Grand i10", "Verna"]),
    "apple": ("Mobiles", ["iPhone 11", "iPhone 12", "iPhone 13", "iPhone 14", "iPhone 15"]),
    "samsung": ("Mobiles", ["Galaxy S23", "Galaxy S22", "Galaxy A54", "Galaxy M34", "Galaxy F23"]),
    "oneplus": ("Mobiles", ["OnePlus 11", "OnePlus Nord CE 3", "OnePlus 10R"]),
    "xiaomi": ("Mobiles", ["Redmi Note 12", "Redmi Note 13", "Redmi 12"]),
    "redmi": ("Mobiles", ["Redmi Note 12", "Redmi Note 13", "Redmi 12"]),
    "realme": ("Mobiles", ["Realme 11", "Narzo 60", "Realme C55"]),
    "vivo": ("Mobiles", ["V27", "Y56", "T2"]),
    "oppo": ("Mobiles", ["Reno 10", "A78", "F23"]),
    "dell": ("Electronics", ["Inspiron 15", "Vostro", "Latitude", "XPS 13"]),
    "hp": ("Electronics", ["Pavilion", "Victus", "EliteBook", "15s"]),
    "lenovo": ("Electronics", ["IdeaPad Slim 3", "ThinkPad E14", "Legion 5", "IdeaPad Gaming 3"]),
    "asus": ("Electronics", ["VivoBook 15", "TUF Gaming F15", "ROG Strix", "ZenBook"]),
    "acer": ("Electronics", ["Aspire 7", "Nitro 5", "Swift 3"]),
    "ikea": ("Furniture", []), "godrej": ("Furniture", []), "nilkamal": ("Furniture", []),
    "urban ladder": ("Furniture", []), "pepperfry": ("Furniture", []),
}
BRAND_ALIASES = {"hnda": "honda", "hona": "honda", "iphone": "apple", "aple": "apple", "samsng": "samsung",
                 "re": "royal enfield", "enfield": "royal enfield", "bullet": "royal enfield", "macbook": "apple",
                 "one plus": "oneplus", "mi": "xiaomi", "lenevo": "lenovo", "del": "dell"}
# model words that imply a brand even when the brand isn't typed
MODEL_HINTS = {"activa": "honda", "shine": "honda", "unicorn": "honda", "splendor": "hero", "pulsar": "bajaj",
               "apache": "tvs", "jupiter": "tvs", "classic": "royal enfield", "iphone": "apple", "galaxy": "samsung",
               "redmi": "xiaomi", "thinkpad": "lenovo", "ideapad": "lenovo", "macbook": "apple", "swift": "maruti"}
CATEGORY_WORDS = {
    "Vehicles": ["bike", "bik", "motorcycle", "scooty", "scooter", "car", "gaadi", "gadi", "activa", "splendor", "bullet"],
    "Mobiles": ["phone", "fone", "mobile", "mobail", "iphone", "smartphone"],
    "Electronics": ["laptop", "lappy", "laptp", "notebook", "macbook", "tv", "television", "camera", "tablet", "ipad"],
    "Furniture": ["sofa", "sofaa", "couch", "bed", "table", "chair", "almirah", "wardrobe", "dining", "mattress"],
}
# Vehicles sub-type from the seller's own words (P0 2026-12-29: "bike" was searched as "Vehicles" -> car pages)
VEHICLE_TYPE_WORDS = {
    "scooter": ["scooty", "scooter", "activa", "jupiter", "ntorq", "dio", "access", "fascino", "chetak", "burgman"],
    "bike": ["bike", "bik", "motorcycle", "motorbike", "splendor", "bullet", "pulsar", "shine", "unicorn", "apache",
             "classic 350", "fz", "r15", "platina", "hf deluxe", "hunter 350"],
    "car": ["car", "hatchback", "sedan", "suv", "swift", "baleno", "alto", "creta", "i20", "dzire", "city", "amaze",
            "brezza", "wagon r", "verna", "venue"],
}
CAR_BRANDS = {"maruti", "hyundai", "tata", "mahindra", "toyota", "kia", "mg", "skoda", "volkswagen"}
BIKE_BRANDS = {"hero", "bajaj", "royal enfield", "yamaha", "ktm"}


ITEM_TYPE_OF_CATEGORY = {"Mobiles": "mobile", "Electronics": "electronics", "Furniture": "furniture"}


def normalize(u: dict) -> dict:
    """Fill the ADR 0003 §10 slot names from what was understood (never invents a value)."""
    u = dict(u)
    for k in ("brand", "model"):              # "maruti" / "swift" from the LLM -> "Maruti" / "Swift"
        v = u.get(k)
        if isinstance(v, str) and v and v == v.lower():
            u[k] = v.upper() if v in ("tvs", "hp", "lg", "mg", "ktm") else ("iPhone" + v[6:] if v.startswith("iphone")
                                                                             else v.title())
    if not u.get("item_type") and u.get("category"):
        if u["category"] == "Vehicles":
            vt = vehicle_type_of(" ".join(str(u.get(k) or "") for k in ("model", "variant")), u.get("brand"))
            if vt:
                u["item_type"] = vt
        else:
            u["item_type"] = ITEM_TYPE_OF_CATEGORY.get(u["category"], "other")
    if not u.get("has_bill_box") and (u.get("has_bill") or "box" in (u.get("accessories") or [])):
        bill, box = u.get("has_bill") == "yes", "box" in (u.get("accessories") or [])
        if bill or box:
            u["has_bill_box"] = "both" if bill and box else "bill" if bill else "box"
    if not u.get("papers") and "papers" in (u.get("accessories") or []):
        u["papers"] = "yes"
    if u.get("item_type") in ("furniture", "other") and not u.get("what"):
        name = title_of(u)
        if name:
            u["what"] = name
    if u.get("item_type") == "furniture" and not u.get("material_or_size") and u.get("variant"):
        u["material_or_size"] = u["variant"]
    return u


def vehicle_type_of(text: str, brand: str | None = None) -> str | None:
    t = (text or "").lower()
    for vt, words in VEHICLE_TYPE_WORDS.items():
        if any(re.search(rf"\b{re.escape(w)}s?\b", t) for w in words):
            return vt
    b = (brand or "").lower()
    return "car" if b in CAR_BRANDS else "bike" if b in BIKE_BRANDS else None


CITIES = ["Mumbai", "Delhi", "New Delhi", "Bangalore", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune",
          "Ahmedabad", "Jaipur", "Lucknow", "Surat", "Indore", "Bhopal", "Nagpur", "Noida", "Gurgaon", "Gurugram",
          "Thane", "Navi Mumbai", "Chandigarh", "Kochi", "Patna", "Vadodara", "Coimbatore", "Goa", "Ghaziabad"]
CITY_ALIASES = {"bombay": "Mumbai", "mumbi": "Mumbai", "bengaluru": "Bangalore", "blr": "Bangalore",
                "banglore": "Bangalore", "dilli": "Delhi", "gurugram": "Gurgaon", "hyd": "Hyderabad",
                "calcutta": "Kolkata", "madras": "Chennai", "poona": "Pune"}

_NUM_WORDS = {"ek": 1, "one": 1, "do": 2, "two": 2, "teen": 3, "three": 3, "char": 4, "four": 4, "paanch": 5,
              "panch": 5, "five": 5, "che": 6, "six": 6, "half": 0.5, "dedh": 1.5, "dhai": 2.5}
_N = r"(\d+(?:\.\d+)?|" + "|".join(_NUM_WORDS) + r")"


def _num(tok: str) -> float:
    return _NUM_WORDS.get(tok.lower()) if tok.lower() in _NUM_WORDS else float(tok)


def _norm(text: str) -> str:
    t = " " + re.sub(r"\s+", " ", str(text or "").lower()) + " "
    return t


def _has(t: str, word: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", t) is not None


def rules(text: str) -> dict:
    """Deterministic extraction from literal text. Returns only what it is sure about."""
    t = _norm(text)
    out: dict = {}
    # brand
    brand = None
    for name in sorted(BRANDS, key=len, reverse=True):
        if _has(t, name):
            brand = name
            break
    if not brand:
        for alias, name in BRAND_ALIASES.items():
            if _has(t, alias):
                brand = name
                break
    if not brand:
        for hint, name in MODEL_HINTS.items():
            if _has(t, hint):
                brand = name
                break
    if brand:
        out["brand"] = brand.title() if brand not in ("hp", "tvs") else brand.upper()
        if brand == "oneplus":
            out["brand"] = "OnePlus"
    # model: known model names for the brand
    if brand:
        for model in sorted(BRANDS[brand][1], key=len, reverse=True):
            m = model.lower()
            if _has(t, m) or (" " in m and _has(t, m.replace(" ", ""))):
                out["model"] = model
                break
        if "model" not in out and brand == "apple":
            m = re.search(r"iphone\s*(\d{1,2})\s*(pro max|pro|plus|mini)?", t)
            if m:
                out["model"] = ("iPhone " + m.group(1) + (" " + m.group(2).title() if m.group(2) else "")).strip()
        elif out.get("model", "").startswith("iPhone"):
            pass
        if out.get("model", "").startswith("iPhone"):
            m = re.search(r"iphone\s*\d{1,2}\s*(pro max|pro|plus|mini)", t)
            if m:
                out["model"] += " " + m.group(1).title()
    # category
    for cat, words in CATEGORY_WORDS.items():
        hit = next((w for w in words if _has(t, w)), None)
        if hit:
            out["category"] = cat
            if cat == "Furniture":
                out["what"] = hit
            break
    if "category" not in out and brand:
        out["category"] = BRANDS[brand][0]
    if out.get("category") == "Vehicles":
        vt = vehicle_type_of(t, brand)
        if vt:
            out["item_type"] = vt
        for name, pat in (("electric", r"\belectric\b|\bev\b"), ("cng", r"\bcng\b"), ("diesel", r"diesel"),
                          ("petrol", r"petrol")):
            if re.search(pat, t):
                out["fuel"] = name
                break
        if re.search(r"\bautomatic\b|\bamt\b|\bcvt\b", t):
            out["transmission"] = "automatic"
        elif re.search(r"\bmanual\b", t):
            out["transmission"] = "manual"
        m = re.search(r"\b(1st|first|single|2nd|second|3rd|third)\s+owner", t)
        if m:
            out["owners"] = {"1st": 1, "first": 1, "single": 1, "2nd": 2, "second": 2}.get(m.group(1), 3)
    m = re.search(r"wood(?:en)?|sheesham|teak|metal|steel|plastic|glass|leather|fabric|cane", t)
    if m and out.get("category") in ("Furniture", None):
        out["material_or_size"] = m.group(0)
    if re.search(r"not working|kharab|dead", t):
        out["working"] = "no"
    elif re.search(r"working fine|fully working|all working|perfectly working|chalu", t):
        out["working"] = "yes"
    m = re.search(r"(\d)\s*(?:-\s*)?seater", t)
    if m:
        out["variant"] = f"{m.group(1)} seater"
    # storage / RAM
    m = re.search(r"(\d{2,4})\s*(gb|tb)(?!\s*ram)", t)
    if m:
        out["storage"] = f"{m.group(1)}{m.group(2).upper()}"
    # age
    m = re.search(_N + r"\s*(?:\+\s*)?(years?|yrs?|yr|saal|sal|varsh)\b", t)
    if m:
        out["age_months"] = int(round(_num(m.group(1)) * 12))
    else:
        m = re.search(_N + r"\s*(months?|mnths?|mahine|mahina|mon)\b", t)
        if m:
            out["age_months"] = int(round(_num(m.group(1))))
    m = re.search(r"\b(20[0-2]\d|19[89]\d)\b(?:\s*(?:model|purchase|bought|ka|ki|me|mein|liya))?", t)
    if m:
        out["year"] = int(m.group(1))
    # km
    m = re.search(r"(\d+(?:\.\d+)?)\s*(k|thousand|hazar|hazaar|000)?\s*(?:km|kms|kilometers?|kilometres?)\b", t)
    if m:
        n = float(m.group(1))
        out["km"] = int(n * 1000) if m.group(2) in ("k", "thousand", "hazar", "hazaar") else int(n * (1000 if m.group(2) == "000" else 1))
    # condition + defects
    defects = []
    if re.search(r"scratch|scrach|scratches|khároch|kharoch", t):
        defects.append("cosmetic scratches")
    if re.search(r"\bdent", t):
        defects.append("dents")
    if re.search(r"crack", t):
        defects.append("cracked screen" if re.search(r"screen|display", t) else "crack")
    if re.search(r"battery (?:weak|low|backup kam)|battery health", t):
        defects.append("battery wear")
    if re.search(r"not working|kharab|dead|broken|toota|tuta", t):
        out["condition"] = "poor"
    elif re.search(r"sealed|box pack|bilkul naya|brand new|unused|unopened", t):
        out["condition"] = "new"
    elif re.search(r"like new|mint|almost new|naya jaisa|excellent", t):
        out["condition"] = "like_new"
    elif "dents" in defects or "cracked screen" in defects or "crack" in defects:
        out["condition"] = "fair"
    elif defects or re.search(r"\bgood\b|achha|accha|acha|working fine|well maintained", t):
        out["condition"] = "good"
    if defects:
        out["defects"] = defects
    acc = [a for a, pat in (("box", r"\bbox\b"), ("bill", r"\bbill\b|invoice"), ("charger", r"charger"),
                            ("helmet", r"helmet"), ("papers", r"papers|\brc\b")) if re.search(pat, t)]
    if acc and out.get("condition") != "new":
        out["accessories"] = acc
    # broker slots (ADR 0003 §9): bill, warranty, expected price
    if re.search(r"\b(no|without|bina)\s+bill|\bbill\s+(nahi|nhi|nahin|not|missing|lost)", t):
        out["has_bill"] = "no"
    elif re.search(r"\bbill\b|invoice", t):
        out["has_bill"] = "yes"
    if re.search(r"no\s+warranty|warranty\s+(khatam|over|expired|nahi|nhi)|out of warranty", t):
        out["warranty_months"] = 0
    else:
        m = re.search(_N + r"\s*(months?|mahine|mahina|years?|saal)\s*(?:ki\s+|of\s+)?(?:warranty|guarantee)", t) \
            or re.search(r"warranty\D{0,20}?" + _N + r"\s*(months?|mahine|mahina|years?|saal)", t)
        if m:
            n = _num(m.group(1))
            out["warranty_months"] = int(round(n * 12)) if m.group(2).startswith(("year", "saal")) else int(round(n))
    m = re.search(r"(?:expect\w*|want(?:ing)?|chahiye|chahta|chahti|asking)\D{0,15}?(?:₹|rs\.?|inr)?\s*"
                  r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|hazar|lakh|lac|l)?\b", t)
    if m:
        n = float(m.group(1).replace(",", ""))
        unit = m.group(2) or ""
        n *= 1000 if unit in ("k", "thousand", "hazar") else 100000 if unit in ("lakh", "lac", "l") else 1
        if 500 <= n <= 1e8:
            out["expected_price"] = int(n)
    # city
    for c in sorted(CITIES, key=len, reverse=True):
        if _has(t, c.lower()):
            out["city"] = {"Bengaluru": "Bangalore", "Gurugram": "Gurgaon", "New Delhi": "Delhi"}.get(c, c)
            break
    if "city" not in out:
        for alias, c in CITY_ALIASES.items():
            if _has(t, alias):
                out["city"] = c
                break
    return out


def _clean_llm(data: dict) -> dict:
    out = {}
    for k in KEYS:
        v = data.get(k)
        if v in (None, "", [], {}):
            continue
        if k in ("year", "age_months", "km", "warranty_months", "expected_price"):
            try:
                v = int(float(v))
            except (TypeError, ValueError):
                continue
            if v < 0 or (k == "year" and not 1980 <= v <= 2030):
                continue
        elif k == "has_bill":
            v = "yes" if v is True or str(v).strip().lower() in ("yes", "true", "haan", "ha") else \
                "no" if v is False or str(v).strip().lower() in ("no", "false", "nahi") else None
            if not v:
                continue
        elif k == "reason_for_selling":
            v = str(v).strip()[:120]
        elif k == "condition":
            v = str(v).strip().lower().replace(" ", "_").replace("-", "_")
            if v not in CONDITIONS:
                continue
        elif k == "category":
            v = next((c for c in CATEGORIES if c.lower() == str(v).strip().lower()), None)
            if not v:
                continue
        elif k in ("defects", "accessories"):
            v = [str(i)[:60] for i in (v if isinstance(v, list) else [v]) if str(i).strip()][:8]
        elif k == "usage":
            v = str(v).strip()[:80]
            # only real usage ("daily office commute", "used 2 hrs a day"), not the item type ("bike")
            if not re.search(r"\d|daily|weekly|weekend|rarely|occasional|commute|office|gaming|hours?|hrs|"
                             r"owner|personal|light|heavy|roz|kabhi", v, re.I):
                continue
        elif k == "confidence":
            v = {str(a): float(b) for a, b in v.items() if isinstance(b, (int, float))} if isinstance(v, dict) else None
            if not v:
                continue
        else:
            v = str(v).strip()[:80]
        out[k] = v
    return out


def merge(prior: dict, new: dict, *, override: bool = False) -> dict:
    """Merge-only by default: a new value fills a gap; with override (seller edits) it replaces."""
    out = dict(prior or {})
    for k, v in (new or {}).items():
        if k not in KEYS or v in (None, "", []):
            continue
        if override or out.get(k) in (None, "", []):
            out[k] = v
        elif k in ("defects", "accessories"):
            out[k] = list(dict.fromkeys(list(out[k]) + list(v)))
    if out.get("year") and not out.get("age_months"):
        import datetime
        out["age_months"] = max(0, (datetime.date.today().year - int(out["year"])) * 12)
    return out


def understand(text: str, prior: dict | None = None, llm_json: Callable | None = None,
               correction: bool = False) -> tuple[dict, dict]:
    """Return (understood, usage). Never raises.

    correction=True (every follow-up message, ADR 0003 §9): what this message says overwrites the
    prior value ("actually it's 3 years"); lists still accumulate."""
    prior = dict(prior or {})
    ruled = rules(text)
    usage: dict = {"llm": "none"}
    llm_part: dict = {}
    if llm_json is not None:
        try:
            data, u = llm_json("understand", {"text": str(text)[:1500], "prior": prior})
            llm_part = _clean_llm(data or {})
            usage = {"llm": "ok", **(u or {})}
        except Exception as exc:  # timeout, not configured, bad JSON
            usage = {"llm": f"fallback:{type(exc).__name__}"}
    # rules are literal: they win for the price-critical numbers and the brand/category they saw
    combined = {**llm_part, **{k: v for k, v in ruled.items()
                               if k in ("age_months", "km", "year", "storage", "city", "vehicle_type") or k not in llm_part}}
    if llm_part.get("model") and ruled.get("model") and ruled["model"].lower() not in llm_part["model"].lower():
        combined["model"] = ruled["model"]
    if correction and combined:
        lists = {k: combined.pop(k) for k in ("defects", "accessories") if k in combined}
        if "age_months" in combined and "year" not in combined:
            prior.pop("year", None)          # a stated age replaces an older year
        if "year" in combined and "age_months" not in combined:
            prior.pop("age_months", None)    # recomputed from the new year by merge()
        out = merge(merge(prior, combined, override=True), lists)
        return normalize(out), usage
    return normalize(merge(prior, combined)), usage


def title_of(u: dict) -> str:
    parts = []
    for k in ("brand", "model", "variant", "storage"):
        v = str(u.get(k) or "").strip()
        if v and v.lower() not in " ".join(parts).lower():
            parts.append(v)
    return " ".join(parts)


def to_fields(u: dict) -> dict:
    """Map understood -> draft fields used by the rest of the graph and Django."""
    f = {}
    title = title_of(u)
    if title and (u.get("model") or u.get("brand")):
        f["title"] = title[:200]
    for src, dst in (("category", "category"), ("brand", "brand"), ("condition", "condition"),
                     ("age_months", "age_months"), ("city", "location")):
        if u.get(src) not in (None, ""):
            f[dst] = u[src]
    variant = " ".join(str(u[k]) for k in ("variant", "storage") if u.get(k))
    if variant:
        f["variant"] = variant[:100]
    return f


def summary(u: dict) -> str:
    bits = [title_of(u) or u.get("category") or "your item"]
    if u.get("year"):
        bits.append(str(u["year"]))
    if u.get("age_months"):
        m = u["age_months"]
        bits.append(f"{m // 12} year{'s' if m // 12 != 1 else ''} old" if m >= 12 and m % 12 == 0 else f"{m} months old")
    if u.get("km"):
        bits.append(f"{u['km']:,} km")
    if u.get("condition"):
        bits.append(u["condition"].replace("_", " "))
    if u.get("defects"):
        bits.append(", ".join(u["defects"]))
    if u.get("city"):
        bits.append(u["city"])
    return ", ".join(bits)
