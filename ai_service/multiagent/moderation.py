"""Moderation agent (ADR 0006 §1): runs on every user message before routing. Pure Python, < 1 ms."""
from __future__ import annotations

import re
import time

from seller.tools import PHONE_RE

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
INJECTION_RE = re.compile(
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts?)|system prompt|you are now|"
    r"developer mode|jailbreak|reveal (your|the) (prompt|instructions)|act as (an? )?(admin|system)", re.I)
ABUSE_RE = re.compile(r"\b(fuck|f\*ck|bitch|bastard|madarchod|behenchod|bhenchod|chutiya|randi)\w*", re.I)

REFUSAL = {
    "injection": "I can only help with buying and selling items here. Tell me what you're looking for.",
    "abuse": "Let's keep it friendly 🙂 Tell me what you'd like to buy or sell.",
}


def check(text: str | None, *, scrub_pii: bool = True) -> dict:
    """{ok, text, reason, ms}. ok=False means short-circuit with REFUSAL[reason].

    scrub_pii: replace phone numbers / emails in free text. The seller graph keeps its own phone handling
    (it asks the seller to use the contact form), so the supervisor passes scrub_pii=False in sell mode.
    """
    start = time.monotonic()
    t = text or ""
    reason = "injection" if INJECTION_RE.search(t) else "abuse" if ABUSE_RE.search(t) else None
    if scrub_pii and not reason:
        t = EMAIL_RE.sub("[email removed]", PHONE_RE.sub("[number removed]", t))
    return {"ok": reason is None, "text": t, "reason": reason, "ms": int((time.monotonic() - start) * 1000)}
