"""Buy/sell tie-breaker for the semantic router (kept model-free so it is fast to test)."""
import re

# --- Buy/sell tie-breaker -------------------------------------------------
# The small embedding model scores "sell my laptop" and "buy a laptop" as near
# duplicates. These cues only arbitrate between product_search and
# selling_help (and rescue a clear buy request the router left unmatched);
# policy questions and small talk are left to the semantic router.
SELL_CUES = re.compile(
    r"\b(sell(ing)?|list(ing)?|post(ing)?|put|get rid of|getting rid of)\b.*\bmy\b"   # sell my X / list my X
    r"|\bmy\b.*\b(for sale|fetch)\b"                                           # put my X up for sale / my X fetch
    r"|\bmy\b.*\b(worth|resale|value|sell|charge|ask(ing)?)\b"                   # my X ... worth / sell it
    r"|\bmy\b.{0,40}\bprice\b|\bprice\b.{0,20}\bmy\b"                         # price my X / my X price
    r"|\bhow much (can|could|would|should|will) i (get|sell|ask|charge)\b"
    r"|\bwhat (price|should i charge|should i ask)\b.*\b(ask|charge|sell|list)\b",
    re.IGNORECASE,
)
BUY_CUES = re.compile(
    r"\b(buy|buying|purchase|purchasing)\b"                                     # the buy verbs themselves
    r"|\b(do|does) (you|dealflow) (sell|have|stock)\b|(?<!how much )\bcan i (get|find)\b|\bis anyone selling\b"
    r"|\b(show|find|get) me\b|\b(looking|searching|hunting) for\b|\bi (need|want) (a|an|some)\b"
    r"|\b(available|in stock)\b|\bany\b.*\b(under|below|near|in)\b|\bgot any\b",
    re.IGNORECASE,
)


def disambiguate(query, semantic_intent):
    """Resolve buy vs sell using explicit wording; otherwise trust the router."""
    if semantic_intent not in (None, "product_search", "selling_help"):
        return semantic_intent
    sell, buy = bool(SELL_CUES.search(query)), bool(BUY_CUES.search(query))
    if sell and not buy:
        return "selling_help"
    if buy and not sell:
        return "product_search"
    return semantic_intent
