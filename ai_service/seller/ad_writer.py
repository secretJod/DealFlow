"""write_ad: the AI writes the ad in good words, without adding or changing facts (client requirement 2026-12-24).

Used by the LangGraph ``write_ad`` node for both seller paths. The LLM gets the validated draft fields and
returns ``{"title", "description"}``. A code post-check rejects any output that introduces a number or a
claim (warranty, bill, box, accessories, ...) that is not in the seller's input; then the original text is used.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time

MAX_TITLE = 70
MAX_REWRITES = 3
TEMPERATURE = float(os.getenv("AD_WRITER_TEMPERATURE", "0.4"))
TIMEOUT = float(os.getenv("AD_WRITER_TIMEOUT_SECONDS", "8"))

# Claims the seller must have stated themselves before the AI may mention them.
CLAIM_TERMS = {
    "warranty": ("warranty", "guarantee", "guaranteed"),
    "bill": ("bill", "invoice", "receipt"),
    "box": ("box", "packaging", "sealed"),
    "charger": ("charger", "cable", "adapter"),
    "accessories": ("accessories", "accessory", "earphones", "headphones", "cover", "case"),
    "original": ("original", "genuine", "authentic"),
    "unused": ("unused", "never used", "brand new"),
    "scratch-free": ("scratchless", "scratch-free", "no scratches", "zero scratches", "flawless"),
    "service": ("serviced", "service record", "service history"),
    "negotiable": ("negotiable", "fixed price", "non-negotiable"),
}
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}")
_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF☀-➿]")

WRITE_PROMPT = """You are writing a second-hand marketplace ad (India) for a seller on DealFlow.
Rewrite the seller's details into a clear, friendly, honest ad in English (the seller may write Hinglish or with typos).

STRICT RULES:
- Use ONLY facts in SELLER_INPUT. Never add, guess or change any fact: price, brand, model, storage/size, age,
  condition, accessories, bill/box/warranty, location. If something is not stated, do not mention it.
- Do not include prices, phone numbers, links or contact details in the text (price is shown separately).
- No emoji, no ALL CAPS, no hype words like "best deal ever".
- title: at most 70 characters, e.g. "<Brand> <Model> <key spec> - <Condition>".
- description: 1-2 short paragraphs, then 3-6 bullet points of key specs (only stated facts, "- " bullets),
  then one line "Condition: ..." that restates the seller's condition honestly.

Return JSON only: {{"title": "...", "description": "..."}}

SELLER_INPUT: {facts}"""


def ad_facts(fields: dict, photos: int = 0) -> dict:
    """The only facts the writer may use (never contact numbers)."""
    keys = ("title", "category", "brand", "model", "variant", "condition", "age_months", "year", "km", "defects",
            "accessories", "has_bill", "warranty_months", "price", "location", "description")
    # ADR 0003 §9: never expected_price, reason_for_selling or unknown slots
    facts = {k: fields[k] for k in keys if fields.get(k) not in (None, "", [])}   # help path: full understood details
    if "age_months" in facts:
        facts["age"] = f"{facts.pop('age_months')} months"
    if photos:
        facts["photos"] = photos
    return facts


def facts_key(facts: dict) -> str:
    return hashlib.sha256(json.dumps(facts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _numbers(text: str) -> set[str]:
    out = set()
    for m in _NUM_RE.findall(text or ""):
        n = m.replace(",", "")
        out.add(n.rstrip("0").rstrip(".") if "." in n else n.lstrip("0") or "0")
    return out


def _input_text(facts: dict) -> str:
    return " ".join(str(v) for v in facts.values())


def check_facts(facts: dict, title: str, description: str) -> list[str]:
    """Return a list of violations (empty = facts preserved)."""
    problems = []
    src = _input_text(facts)
    src_lower = src.lower()
    out = f"{title}\n{description}"
    out_lower = out.lower()
    allowed = _numbers(src)
    for n in sorted(_numbers(out) - allowed):
        problems.append(f"new number: {n}")
    for claim, words in CLAIM_TERMS.items():
        if any(w in out_lower for w in words) and not any(w in src_lower for w in words):
            problems.append(f"new claim: {claim}")
    if _PHONE_RE.search(out):
        problems.append("contact number")
    if "http" in out_lower or "www." in out_lower:
        problems.append("link")
    if len(_EMOJI_RE.findall(out)) > 0:
        problems.append("emoji")
    if not title.strip() or len(title) > MAX_TITLE:
        problems.append("title length")
    if not description.strip():
        problems.append("empty description")
    return problems


def original_text(fields: dict) -> dict:
    return {"title": fields.get("title", ""), "description": fields.get("description", "") or ""}


def write_ad(fields: dict, photos: int, writer) -> dict:
    """Return {"ai": {title, description} | None, "status": ok|fallback:<reason>|none, "usage": {...}}."""
    facts = ad_facts(fields, photos)
    if writer is None:
        return {"ai": None, "status": "none", "usage": {}, "facts_key": facts_key(facts)}
    try:
        title, description, usage = writer(facts)
    except Exception as exc:  # timeout, API error, bad JSON
        return {"ai": None, "status": f"fallback:{type(exc).__name__}", "usage": {}, "facts_key": facts_key(facts)}
    title, description = (title or "").strip(), (description or "").strip()
    problems = check_facts(facts, title, description)
    if problems:
        return {"ai": None, "status": "fallback:facts", "problems": problems, "usage": usage or {},
                "facts_key": facts_key(facts)}
    return {"ai": {"title": title, "description": description}, "status": "ok", "usage": usage or {},
            "facts_key": facts_key(facts)}


# --------------------------------------------------------------------------- Groq writer
def groq_writer(facts: dict):
    from .llm import _get_client

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    kwargs = {"reasoning_effort": os.getenv("GROQ_REASONING_EFFORT", "low")} if "gpt-oss" in model else {}
    start = time.monotonic()
    resp = _get_client().chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": WRITE_PROMPT.format(facts=json.dumps(facts, ensure_ascii=False))}],
        temperature=TEMPERATURE, max_completion_tokens=600, timeout=TIMEOUT,
        response_format={"type": "json_object"}, **kwargs)
    data = json.loads(resp.choices[0].message.content or "{}")
    u = getattr(resp, "usage", None)
    usage = {"model": model, "llm_latency_ms": int((time.monotonic() - start) * 1000),
             "prompt_tokens": getattr(u, "prompt_tokens", None), "completion_tokens": getattr(u, "completion_tokens", None)}
    return data.get("title", ""), data.get("description", ""), usage
