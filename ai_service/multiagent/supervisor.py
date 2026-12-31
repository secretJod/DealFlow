"""Deterministic supervisor (ADR 0006 §1): moderation first, then route by ``mode`` to that mode's agent graph.

Each mode's graph is a compiled LangGraph with the Postgres checkpointer; threads are ``<mode>:<id>``
(``seller:<draft_id>`` stays valid). Sell mode mounts today's seller graph unchanged; its nodes belong to
the agents in SELLER_AGENTS, so per-agent latency is reported without changing the seller's behaviour.
"""
from __future__ import annotations

import time
from typing import Callable

import tracing

from . import moderation, providers
from .state import merge_usage

# seller graph node -> agent (ADR 0006 §1 "seller mode = today's graph, re-homed")
SELLER_AGENTS = {
    "intake": ("choose_path", "collect_details", "understand", "clarify", "clarify_understand"),
    "pricing": ("kb_lookup", "combine", "propose", "research"),
    "research": ("agent_research", "plan_queries", "web_research", "extract_prices"),
    "ad_writer": ("ad_builder", "write_ad"),
    "seller_tail": ("decide", "preview", "publish"),
}
NODE_AGENT = {node: agent for agent, nodes in SELLER_AGENTS.items() for node in nodes}
TEXT_KEYS = ("text",)
MODES = ("sell", "buy")


def per_agent(timings: dict | None) -> dict:
    """Seller node timings -> {agent: ms}."""
    out: dict = {}
    for node, ms in (timings or {}).items():
        if isinstance(ms, (int, float)):
            agent = NODE_AGENT.get(node, node)
            out[agent] = out.get(agent, 0) + int(ms)
    return out


AGENT_NAME = {"sell": "seller", "buy": "buyer"}


class Supervisor:
    """``agents`` maps mode -> callable(key, event, flags) returning the step response dict."""

    def __init__(self, agents: dict[str, Callable], current: dict[str, Callable] | None = None):
        """``current`` (optional) maps mode -> callable(key) returning the thread's current response, so a
        moderation refusal keeps the existing state (Django stores ``state`` on every step)."""
        self.current = current or {}
        unknown = set(agents) - set(MODES)
        if unknown:
            raise ValueError(f"unknown modes {unknown}")
        self.agents = agents

    def step(self, mode: str, key, event: dict, flags: dict | None = None, user_id=None) -> dict:
        if mode not in self.agents:
            raise ValueError(f"mode {mode!r} is not enabled")
        if not tracing.enabled():
            return self._step(mode, key, event, flags)
        with tracing.run(AGENT_NAME.get(mode, mode), item_type=self._item_type(mode, key),
                         user_id=user_id if user_id is not None else (flags or {}).get("user_id"), thread=key):
            return self._step(mode, key, event, flags)

    def _item_type(self, mode, key):
        """Tag only (#234): the item type known so far, read from the checkpoint."""
        try:
            snap = self.current[mode](key) if mode in self.current else {}
        except Exception:
            return None
        u = (snap or {}).get("understood") or (snap or {}).get("slots") or {}
        return u.get("item_type") or u.get("category")

    def _step(self, mode: str, key, event: dict, flags: dict | None = None) -> dict:
        event = dict(event)
        mod_ms = 0
        for k in TEXT_KEYS:
            if isinstance(event.get(k), str):
                m = moderation.check(event[k], scrub_pii=(mode != "sell"))
                mod_ms += m["ms"]
                if not m["ok"]:
                    return self._refusal(mode, key, m["reason"], mod_ms)
                event[k] = m["text"]
        start = time.monotonic()
        out = self.agents[mode](key, event, flags)
        usage = dict(out.get("usage") or {})
        timings = per_agent(((out.get("state") or {}).get("timings_ms"))) if mode == "sell" else {}
        usage = merge_usage(usage, {"timings_ms": {**timings, "moderation": mod_ms},
                                    "supervisor": {"mode": mode, "ms": int((time.monotonic() - start) * 1000)}})
        if mode == "sell":
            usage = merge_usage(usage, {"provider": {a: providers.provider_name(a)
                                                     for a in ("intake", "pricing", "research", "ad_writer")}})
        out["usage"] = usage
        return out

    def _refusal(self, mode, key, reason, ms):
        base = {}
        if mode in self.current:
            try:
                base = self.current[mode](key) or {}
            except Exception:
                base = {}
        state = base.get("state") or {"node": "moderation", "mode": mode}
        return {**base, "state": state, "reply": moderation.REFUSAL[reason],
                "ui": {**(base.get("ui") or {}), "moderation": reason}, "actions": [],
                "usage": {"timings_ms": {"moderation": ms}, "supervisor": {"mode": mode, "blocked": reason}}}
