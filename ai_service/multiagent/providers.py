"""Provider-pluggable LLMs per agent (ADR 0006 §4).

``AGENT_PROVIDER_<NAME>`` (default ``groq``) and ``AGENT_MODEL_<NAME>`` pick the provider/model per agent.
Only Groq is implemented. A new provider (NVIDIA, Gemini, ...) needs an adapter here AND a key from the
client: ask the client first (secret + possible cost).
"""
from __future__ import annotations

import json
import os
import time


class ProviderNotAvailable(RuntimeError):
    pass


class GroqJSON:
    name = "groq"

    def __init__(self, model: str):
        self.model = model

    def json(self, prompt: str, *, timeout: float | None = None, max_tokens: int = 700):
        """Return (dict, usage). Raises on any error: callers fall back to rules."""
        from seller.llm import _get_client

        kwargs = {"reasoning_effort": os.getenv("GROQ_REASONING_EFFORT", "low")} if "gpt-oss" in self.model else {}
        start = time.monotonic()
        resp = _get_client().chat.completions.create(
            model=self.model, messages=[{"role": "user", "content": prompt}], temperature=0,
            max_completion_tokens=max_tokens, timeout=timeout or float(os.getenv("AGENT_LLM_TIMEOUT_SECONDS", "6")),
            response_format={"type": "json_object"}, **kwargs)
        data = json.loads(resp.choices[0].message.content or "{}")
        u = getattr(resp, "usage", None)
        return (data if isinstance(data, dict) else {}), {
            "provider": self.name, "model": self.model, "ms": int((time.monotonic() - start) * 1000),
            "prompt_tokens": getattr(u, "prompt_tokens", None),
            "completion_tokens": getattr(u, "completion_tokens", None)}


ADAPTERS = {"groq": GroqJSON}


def provider_name(agent: str) -> str:
    return (os.getenv(f"AGENT_PROVIDER_{agent.upper()}") or "groq").strip().lower()


def get_llm(agent: str):
    """The LLM adapter for one agent, or None when it is not configured (no key): rules-only fallback."""
    name = provider_name(agent)
    cls = ADAPTERS.get(name)
    if cls is None:
        raise ProviderNotAvailable(f"provider {name!r} for agent {agent!r} is not implemented (ask the client)")
    if name == "groq" and not os.getenv("GROQ_API_KEY"):
        return None
    model = (os.getenv(f"AGENT_MODEL_{agent.upper()}") or os.getenv("GROQ_AGENT_MODEL")
             or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"))
    return cls(model)
