"""LLM phrasing of buyer intake replies (#211, ADR 0006 §3/§4). Slot extraction stays rules-first.

The LLM only rewrites the acknowledgement + questions in the buyer's style (Hinglish when they used it).
A reply is rejected (template fallback) when it is too short/long, has no question, contains a phone
number, or contains any number that is not in the facts we gave it (no invented prices).
"""
from __future__ import annotations

import json
import re

from multiagent import providers
from seller.tools import PHONE_RE

PROMPT = """You are a friendly second-hand goods broker in India helping a BUYER. Write ONE short reply
(max 2 sentences + the questions) that first acknowledges what you heard, then asks EXACTLY these questions
and nothing else: {questions}. Match the buyer's language style (Hinglish if they used it): {last}.
Do not invent facts, prices or numbers; use only these details: {heard}. Return JSON {{"reply": "..."}}."""

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _nums(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUM.findall(text or "")}


def valid(reply: str, allowed_text: str) -> bool:
    if not isinstance(reply, str) or not (10 <= len(reply) <= 350) or "?" not in reply:
        return False
    if PHONE_RE.search(reply):
        return False
    return _nums(reply) <= _nums(allowed_text)


def make_phraser(agent: str = "intake"):
    """Return phrase(heard, questions, last_text) -> (reply | None, usage), or None when no LLM is configured."""
    llm = providers.get_llm(agent)
    if llm is None:
        return None

    def phrase(heard: str, questions: list[str], last_text: str):
        prompt = PROMPT.format(questions=json.dumps(questions, ensure_ascii=False),
                               heard=json.dumps(heard, ensure_ascii=False),
                               last=json.dumps((last_text or "")[:300], ensure_ascii=False))
        try:
            data, usage = llm.json(prompt, max_tokens=200)
        except Exception as exc:  # noqa: BLE001
            return None, {"provider": llm.name, "error": type(exc).__name__}
        reply = (data or {}).get("reply")
        allowed = " ".join([heard, *questions])
        if not valid(reply, allowed):
            return None, {**usage, "rejected": True}
        return reply.strip(), usage
    return phrase
