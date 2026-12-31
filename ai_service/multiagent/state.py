"""AgentState (ADR 0006 §2) and the usage reducer."""
from __future__ import annotations

from typing import Annotated, Literal, TypedDict


def merge_usage(old: dict | None, new: dict | None) -> dict:
    """Reducer for ``usage``: per-agent dicts merge, tavily_credits adds up."""
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in (old or {}).items()}
    for k, v in (new or {}).items():
        if isinstance(v, dict):
            out[k] = {**(out.get(k) or {}), **v}
        elif k == "tavily_credits":
            out[k] = (out.get(k) or 0) + (v or 0)
        else:
            out[k] = v
    return out


class AgentState(TypedDict, total=False):
    mode: Literal["sell", "buy"]
    next: str
    messages: list[dict]
    slots: dict
    unknown_slots: list[str]
    asked: list[str]
    turns: int
    seller: dict
    buyer: dict
    usage: Annotated[dict, merge_usage]


MAX_MESSAGES = 20


def add_message(state: dict, role: str, text: str) -> list[dict]:
    msgs = list(state.get("messages") or []) + [{"role": role, "text": text}]
    return msgs[-MAX_MESSAGES:]


def agent_usage(agent: str, ms: int, provider: str | None = None, tokens: int | None = None) -> dict:
    u = {"timings_ms": {agent: int(ms)}}
    if provider:
        u["provider"] = {agent: provider}
    if tokens is not None:
        u["tokens"] = {agent: int(tokens)}
    return u
