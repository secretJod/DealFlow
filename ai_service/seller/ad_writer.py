"""write_ad: the AI writes the ad in good words, without adding or changing facts (client requirement 2026-12-24).

Used by the LangGraph ``write_ad`` node for both seller paths. The LLM gets the validated draft fields and
returns ``{"title", "description"}``. A code post-check rejects any output that introduces a number or a
claim (warranty, bill, box, accessories, ...) that is not in the seller's input. Then: one retry with the problems as
feedback, then the offending sentences are dropped; only if that still fails is the original text used.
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
    "keys": ("key", "keys", "spare key"),
    "papers": ("papers", "documents", "rc", "registration"),
    "helmet": ("helmet",),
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


def ad_facts(fields: dict, photos: int = 0, notes: list[str] | None = None) -> dict:
    """The only facts the writer may use (never contact numbers). ``notes``: the seller's own chat text (P0 #1)."""
    keys = ("title", "category", "brand", "model", "variant", "condition", "age_months", "year", "km", "defects",
            "accessories", "has_bill", "warranty_months", "price", "location", "description")
    # ADR 0003 §9: never expected_price, reason_for_selling or unknown slots
    facts = {k: fields[k] for k in keys if fields.get(k) not in (None, "", [])}   # help path: full understood details
    if "age_months" in facts:
        facts["age"] = f"{facts.pop('age_months')} months"
    if photos:
        facts["photos"] = photos
    notes = [n for n in (notes or []) if n and n != "(edited)" and not _PHONE_RE.search(n)]
    if notes:
        facts["seller_notes"] = " | ".join(notes)[:2000]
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
    return " ".join(" ".join(map(str, v)) if isinstance(v, list) else str(v) for v in facts.values())


def _has(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}(?:s|es)?\b", text) is not None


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
        if any(_has(out_lower, w) for w in words) and not any(_has(src_lower, w) for w in words):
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


def _terms_for(problems: list[str]) -> list[str]:
    out = []
    for p in problems:
        if p.startswith("new claim: "):
            out += CLAIM_TERMS.get(p[len("new claim: "):], ())
        elif p.startswith("new number: "):
            out.append(p[len("new number: "):])
    return out


def strip_claims(facts: dict, title: str, description: str, problems: list[str]) -> tuple[str, str]:
    """Drop only the description lines/sentences that carry a rejected claim or number (P0 #2)."""
    terms = [t.lower() for t in _terms_for(problems)]
    if not terms:
        return title, description

    def bad(chunk: str) -> bool:
        low = chunk.lower()
        return any((t.isdigit() and t in _numbers(chunk)) or (not t.isdigit() and _has(low, t)) for t in terms)
    lines = []
    for line in description.splitlines():
        parts = re.split(r"(?<=[.!?])\s+", line)
        kept = [x for x in parts if not bad(x)]
        if kept or not line.strip():
            lines.append(" ".join(kept))
    desc = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return title, desc


def _feedback(problems: list[str], avoid: list[dict] | None) -> str:
    bits = []
    if problems:
        bits.append("Your previous draft was rejected for: " + "; ".join(problems)
                    + ". Remove those words and anything not in SELLER_INPUT.")
    if avoid:
        bits.append("Write it differently from these earlier drafts: "
                    + json.dumps([a.get("title", "") for a in avoid if a], ensure_ascii=False))
    return " ".join(bits)


def _takes_feedback(writer) -> bool:
    import inspect
    try:
        params = inspect.signature(writer).parameters
    except (TypeError, ValueError):
        return False
    return "feedback" in params or any(p.kind is p.VAR_KEYWORD for p in params.values())


def _call(writer, facts, feedback):
    return writer(facts, feedback=feedback) if feedback and _takes_feedback(writer) else writer(facts)


def write_ad(fields: dict, photos: int, writer, notes: list[str] | None = None,
             avoid: list[dict] | None = None) -> dict:
    """Return {"ai": {title, description} | None, "status": ok|ok:repaired|ok:stripped|fallback:<reason>|none, ...}.

    One retry with the problems as feedback; if the retry still breaks a rule, only the offending sentences are
    dropped. ``avoid``: earlier drafts (Rewrite must not show the same text again, P0 #3)."""
    facts = ad_facts(fields, photos, notes)
    key = facts_key(facts)
    if writer is None:
        return {"ai": None, "status": "none", "usage": {}, "facts_key": key}
    avoid = [a for a in (avoid or []) if a]
    seen = {(a.get("title", ""), a.get("description", "")) for a in avoid}
    problems, usage, all_problems, last = [], {}, [], None
    for attempt in range(2):
        try:
            title, description, usage = _call(writer, facts, _feedback(problems, avoid))
        except Exception as exc:  # timeout, API error, bad JSON
            if last is None:
                return {"ai": None, "status": f"fallback:{type(exc).__name__}", "usage": {}, "facts_key": key,
                        "problems": all_problems}
            break
        title, description = (title or "").strip(), (description or "").strip()
        problems = check_facts(facts, title, description)
        if (title, description) in seen:
            problems = problems + ["repeated draft"]
        all_problems += problems
        last = (title, description, problems)
        if not problems:
            return {"ai": {"title": title, "description": description}, "status": "ok" if attempt == 0 else "ok:repaired",
                    "usage": usage or {}, "facts_key": key, "problems": all_problems}
    title, description, problems = last
    real = [p for p in problems if p != "repeated draft"]
    if not real:   # a clean draft the model insists on: show it rather than the original text
        return {"ai": {"title": title, "description": description}, "status": "ok:repeat", "usage": usage or {},
                "facts_key": key, "problems": all_problems}
    t2, d2 = strip_claims(facts, title, description, real)
    if not check_facts(facts, t2, d2) and (t2, d2) not in seen:
        return {"ai": {"title": t2, "description": d2}, "status": "ok:stripped", "usage": usage or {},
                "facts_key": key, "problems": all_problems}
    return {"ai": None, "status": "fallback:facts", "problems": all_problems, "usage": usage or {}, "facts_key": key}


# --------------------------------------------------------------------------- Groq writer
def groq_writer(facts: dict, feedback: str = ""):
    from .llm import _get_client

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    kwargs = {"reasoning_effort": os.getenv("GROQ_REASONING_EFFORT", "low")} if "gpt-oss" in model else {}
    start = time.monotonic()
    resp = _get_client().chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": WRITE_PROMPT.format(facts=json.dumps(facts, ensure_ascii=False))
                   + (f"\n\nFEEDBACK: {feedback}" if feedback else "")}],
        temperature=TEMPERATURE, max_completion_tokens=600, timeout=TIMEOUT,
        response_format={"type": "json_object"}, **kwargs)
    data = json.loads(resp.choices[0].message.content or "{}")
    u = getattr(resp, "usage", None)
    usage = {"model": model, "llm_latency_ms": int((time.monotonic() - start) * 1000),
             "prompt_tokens": getattr(u, "prompt_tokens", None), "completion_tokens": getattr(u, "completion_tokens", None)}
    return data.get("title", ""), data.get("description", ""), usage
