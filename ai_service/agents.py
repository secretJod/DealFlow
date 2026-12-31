import logging
import os
import re
import time

from groq import APIConnectionError, APITimeoutError, Groq

log = logging.getLogger(__name__)

_client = None

# --- Latency budget (#20 bot-test bug 5) ---------------------------------------
# The Groq SDK defaults (60 s timeout, 2 hidden retries) let one slow call run
# past Django's 25 s timeout. We disable SDK retries and give every attempt an
# explicit timeout inside a per-request deadline instead.
LLM_ATTEMPT_TIMEOUT = float(os.getenv("LLM_ATTEMPT_TIMEOUT_SECONDS", "10"))
LLM_MIN_ATTEMPT = 3.0          # don't start an attempt with less time than this
MAX_COMPLETION_TOKENS = int(os.getenv("LLM_MAX_COMPLETION_TOKENS", "700"))
REWRITE_TIMEOUT = float(os.getenv("REWRITE_TIMEOUT_SECONDS", "3"))


class AINotConfigured(RuntimeError):
    """Raised when GROQ_API_KEY is missing, so the service can still start (#41)."""


class LLMTimeout(RuntimeError):
    """No LLM answer inside the request deadline."""


def is_configured():
    return bool(os.getenv("GROQ_API_KEY"))


def get_client():
    """Create the Groq client on first use instead of at import time."""
    global _client
    if _client is None:
        if not is_configured():
            raise AINotConfigured("GROQ_API_KEY is not set")
        _client = Groq(api_key=os.getenv("GROQ_API_KEY"), max_retries=0, timeout=LLM_ATTEMPT_TIMEOUT)
    return _client


def chat_model():
    return os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")


def _model_kwargs(model):
    """gpt-oss models reason before answering; low effort keeps latency ~1-3 s."""
    effort = os.getenv("GROQ_REASONING_EFFORT", "low").strip()
    if effort and "gpt-oss" in model:
        return {"reasoning_effort": effort}
    return {}


def complete(messages, deadline, model=None, max_tokens=MAX_COMPLETION_TOKENS, temperature=0.2,
             attempt_timeout=LLM_ATTEMPT_TIMEOUT):
    """One chat completion that never outlives `deadline` (time.monotonic()).

    Each attempt gets min(attempt_timeout, time left); a timed-out or dropped
    attempt is retried once if at least LLM_MIN_ATTEMPT seconds remain.
    Returns (text, usage). Raises LLMTimeout when the deadline is exhausted.
    """
    model = model or chat_model()
    client = get_client()
    attempts = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining < LLM_MIN_ATTEMPT or attempts >= 2:
            raise LLMTimeout(f"no LLM answer within deadline after {attempts} attempt(s)")
        attempts += 1
        try:
            completion = client.chat.completions.create(
                model=model, messages=messages, temperature=temperature,
                max_completion_tokens=max_tokens, timeout=min(attempt_timeout, remaining),
                **_model_kwargs(model),
            )
        except (APITimeoutError, APIConnectionError) as exc:
            log.warning("LLM attempt %d failed (%s); %.1fs left", attempts, type(exc).__name__,
                        deadline - time.monotonic())
            continue
        u = getattr(completion, "usage", None)
        usage = {
            "model": model,
            "prompt_tokens": getattr(u, "prompt_tokens", None),
            "completion_tokens": getattr(u, "completion_tokens", None),
            "llm_attempts": attempts,
        }
        return (completion.choices[0].message.content or "").strip(), usage


# --- Query rewrite (#20 bot-test bug 3) -----------------------------------------
REWRITE_PROMPT = (
    "You turn the user's LATEST message in a marketplace chat into ONE standalone search query. "
    "Resolve references like 'those', 'it', 'cheaper ones', 'any in Jaipur' using the conversation. "
    "Keep the product, brand/model, location, price limit and condition. "
    "Output ONLY the query text, max 15 words, no quotes, no explanation."
)
FOLLOW_UP_RE = re.compile(
    r"\b(those|these|them|that|this|it|its|ones?|any of|same|similar|cheaper|more|another|other|instead|also)\b",
    re.I,
)


def _last_user_message(history):
    for m in reversed(history or []):
        if m.get("role") == "user" and (m.get("content") or "").strip():
            return m["content"].strip()
    return None


def heuristic_rewrite(user_msg, history):
    """No-LLM fallback: a short or referring follow-up inherits the previous user query."""
    prev = _last_user_message(history)
    if prev and (len(user_msg.split()) <= 6 or FOLLOW_UP_RE.search(user_msg)):
        return f"{prev} {user_msg}"[:300]
    return user_msg


def rewrite_query(user_msg, history, deadline):
    """Standalone search query for retrieval. Returns (query, method)."""
    if not _last_user_message(history):
        return user_msg, "none"
    model = os.getenv("GROQ_REWRITE_MODEL") or chat_model()
    convo = "\n".join(
        f"{m['role']}: {str(m.get('content', ''))[:300]}" for m in history[-6:]
        if m.get("role") in ("user", "assistant")
    )
    messages = [
        {"role": "system", "content": REWRITE_PROMPT},
        {"role": "user", "content": f"Conversation:\n{convo}\n\nLATEST: {user_msg}\n\nStandalone query:"},
    ]
    try:
        # Small budget: the rewrite must never eat the answer's time.
        text, _ = complete(messages, deadline=min(deadline, time.monotonic() + REWRITE_TIMEOUT + LLM_MIN_ATTEMPT),
                           model=model, max_tokens=200, temperature=0.0, attempt_timeout=REWRITE_TIMEOUT)
        query = text.splitlines()[0].strip().strip('"\'') if text else ""
        if 2 <= len(query) <= 300:
            return query, "llm"
    except Exception as exc:  # timeout, API error, bad output → heuristic
        log.warning("query rewrite failed, using heuristic: %s", exc)
    return heuristic_rewrite(user_msg, history), "heuristic"


# --- Prompts -------------------------------------------------------------------
POLICY_FACTS = (
    "DealFlow policies: shipping takes 3-5 days; returns are allowed within 30 days; "
    "contact support through the Help page. "
)

PRODUCT_PROMPT = (
    "You are the DealFlow Sales Assistant for a community marketplace. You may ONLY recommend "
    "listings from the RETRIEVED LISTINGS below; they are the best matches from our live inventory "
    "for the user's request.\n"
    "--- RETRIEVED LISTINGS ---\n{context}\n--- END ---\n"
    "RULES:\n"
    "1. Every time you mention a listing, cite it exactly as [listing:ID] (no spaces), e.g. "
    "'This Trek road bike [listing:41] is ₹12,500.'\n"
    "2. Never invent listings, sellers, shops, retailers, prices, phone numbers or details that are not above. "
    "Do not recommend other websites or stores.\n"
    "3. Only mention listings that actually match what the user asked (e.g. location, price limit). "
    "If none fit, say so honestly and suggest refining the search.\n"
    "4. Do not paste image URLs; the app shows listing cards for your citations.\n"
    "5. If the user is not asking about products, answer briefly and helpfully. " + POLICY_FACTS + "\n"
    "6. Prices are in INR (₹). Be concise."
)

APPRAISAL_PROMPT = (
    "You are the DealFlow Appraiser. Estimate a fair selling price in INR (₹) for the user's item, "
    "based on COMPARABLE LISTINGS currently on DealFlow.\n"
    "--- COMPARABLE LISTINGS ---\n{context}\n--- END ---\n"
    "{stats}\n"
    "RULES:\n"
    "1. Base the price on the comparables and the stats above, adjusted for the condition, age and "
    "specs the user describes. Give a range and a suggested asking price.\n"
    "2. Cite every comparable you rely on as [listing:ID] (no spaces).\n"
    "3. If the comparables are not really the same kind of item, say so and give a cautious estimate.\n"
    "4. Never invent listings or market data. Ask one short question about condition if it is unknown.\n"
    "5. Be concise (under 120 words)."
)

POLICY_PROMPT = (
    "You are a Support Agent for DealFlow, a community marketplace. " + POLICY_FACTS +
    "Answer only from these facts; if you don't know, point the user to support. Be concise."
)


def format_price_stats(stats):
    if not stats:
        return "PRICE STATS: no comparable listings found."
    return (
        f"PRICE STATS over {stats['n']} comparable listing(s): median ₹{stats['mid']:,.0f}, "
        f"typical range ₹{stats['low']:,.0f}–₹{stats['high']:,.0f}."
    )


def system_prompt(intent, context="", stats=None):
    if intent == "selling_help":
        return APPRAISAL_PROMPT.format(context=context, stats=format_price_stats(stats))
    if intent == "policy_search":
        return POLICY_PROMPT
    # product_search AND unknown intent (None): grounded in retrieved listings (bugs 1-2).
    return PRODUCT_PROMPT.format(context=context)


def get_ai_response(user_msg, intent, context, history, deadline, stats=None):
    """Returns (reply, usage). `context` is the formatted top-N listings (RAG)."""
    messages = [{"role": "system", "content": system_prompt(intent, context, stats)}]
    messages += [m for m in history if m.get("role") in ("user", "assistant")]
    messages.append({"role": "user", "content": user_msg})
    return complete(messages, deadline=deadline)
