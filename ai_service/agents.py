import os
from groq import Groq

_client = None


class AINotConfigured(RuntimeError):
    """Raised when GROQ_API_KEY is missing, so the service can still start (#41)."""


def is_configured():
    return bool(os.getenv("GROQ_API_KEY"))


def get_client():
    """Create the Groq client on first use instead of at import time."""
    global _client
    if _client is None:
        if not is_configured():
            raise AINotConfigured("GROQ_API_KEY is not set")
        _client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    return _client

PRODUCT_PROMPT = (
    "You are the DealFlow Sales Assistant. You may ONLY recommend listings from the "
    "RETRIEVED LISTINGS below; they are the best matches for the user's request.\n"
    "--- RETRIEVED LISTINGS ---\n{context}\n--- END ---\n"
    "RULES:\n"
    "1. Every time you mention a listing, cite it exactly as [listing:ID] (no spaces), e.g. "
    "'This Trek road bike [listing:41] is ₹12,500.'\n"
    "2. Never invent listings, prices or details that are not above.\n"
    "3. If nothing above fits, say so honestly and suggest refining the search.\n"
    "4. Do not paste image URLs; the app shows listing cards for your citations.\n"
    "5. Prices are in INR (₹). Be concise."
)


def system_prompt(intent, context=""):
    if intent == "product_search":
        return PRODUCT_PROMPT.format(context=context)
    if intent == "selling_help":
        return (
            "You are a Marketplace Appraiser. Suggest a fair market price in INR (₹) "
            "based on common trends. Ask about the item's condition to be more accurate."
        )
    if intent == "policy_search":
        return (
            "You are a Support Agent for DealFlow. Shipping takes 3-5 days. "
            "Returns are allowed within 30 days."
        )
    return "You are a helpful assistant for DealFlow, a community marketplace."


def get_ai_response(user_msg, intent, context, history):
    """Returns (reply, usage). `context` is the formatted top-N listings (RAG)."""
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    messages = [{"role": "system", "content": system_prompt(intent, context)}]
    messages += [m for m in history if m.get("role") in ("user", "assistant")]
    messages.append({"role": "user", "content": user_msg})
    completion = get_client().chat.completions.create(
        model=model, messages=messages, temperature=0.2,
    )
    u = getattr(completion, "usage", None)
    usage = {
        "model": model,
        "prompt_tokens": getattr(u, "prompt_tokens", None),
        "completion_tokens": getattr(u, "completion_tokens", None),
    }
    return completion.choices[0].message.content, usage
