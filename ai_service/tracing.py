"""LangSmith tracing (client decision, #234). A no-op when no LangSmith key is set.

* ``run(agent, ...)``: one context per step. It turns tracing on for the LangGraph run and tags it with the
  agent, item type and internal user id. No PII: phone numbers, emails and contact fields are scrubbed
  from every traced input and output (``scrub``).
* ``traceable(name)``: decorator for helpers outside LangChain (Tavily fetch, price extraction, combine).

Env: LANGSMITH_API_KEY (or LANGCHAIN_API_KEY), LANGSMITH_PROJECT (default "dealflow"),
LANGSMITH_TRACING=false turns it off even with a key.
"""
from __future__ import annotations

import contextlib
import os
import re

PROJECT_DEFAULT = "dealflow"
_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DROP_KEYS = {"phone", "whatsapp", "email", "contact", "contact_phone", "authorization", "api_key", "token"}
_client = None


def enabled() -> bool:
    key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
    flag = (os.getenv("LANGSMITH_TRACING") or os.getenv("LANGCHAIN_TRACING_V2") or "true").strip().lower()
    return bool(key) and flag not in ("false", "0", "no", "off")


def scrub(value, depth: int = 0):
    """Remove phone numbers, emails and contact/secret fields before anything leaves the service."""
    if depth > 12:
        return "…"
    if isinstance(value, str):
        return _EMAIL_RE.sub("[email]", _PHONE_RE.sub("[phone]", value))
    if isinstance(value, dict):
        return {k: ("[hidden]" if str(k).lower() in _DROP_KEYS and not isinstance(v, bool) else scrub(v, depth + 1))
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v, depth + 1) for v in value]
    return value


def _get_client():
    global _client
    if _client is None:
        from langsmith import Client
        _client = Client(hide_inputs=scrub, hide_outputs=scrub)
    return _client


def tags_for(agent: str, item_type: str | None = None, user_id=None) -> tuple[list[str], dict]:
    tags = [f"agent:{agent}"] + ([f"item_type:{item_type}"] if item_type else [])
    meta = {"agent": agent}
    if item_type:
        meta["item_type"] = item_type
    if isinstance(user_id, int):              # internal numeric id only, never a name, email or phone
        meta["user_id"] = user_id
    return tags, meta


@contextlib.contextmanager
def run(agent: str, item_type: str | None = None, user_id=None, thread=None):
    if not enabled():
        yield
        return
    try:
        from langsmith.run_helpers import tracing_context
    except Exception:                          # langsmith missing: tracing is optional
        yield
        return
    tags, meta = tags_for(agent, item_type, user_id)
    if thread is not None:
        meta["thread"] = str(thread)
    with tracing_context(enabled=True, client=_get_client(), tags=tags, metadata=meta,
                         project_name=os.getenv("LANGSMITH_PROJECT") or PROJECT_DEFAULT):
        yield


def traceable(name: str, run_type: str = "tool"):
    """langsmith.traceable when available (itself a no-op unless tracing is on), else identity."""
    try:
        from langsmith import traceable as _t
    except Exception:
        return lambda fn: fn
    return _t(name=name, run_type=run_type, process_inputs=scrub, process_outputs=scrub)
