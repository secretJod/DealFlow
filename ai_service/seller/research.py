"""Research node (ADR 0003 §5, issue #106).

research(details) -> Estimate: combines our own comparable listings (/api/search) with live web
results from a pluggable SearchProvider, parses INR prices, drops outliers and returns a range
plus sources. All numbers come from this module; the LLM only explains them.
"""
from __future__ import annotations

import logging
import os
import re
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, asdict
from typing import Callable, Protocol

import requests

WEB_TIMEOUT = float(os.getenv("SEARCH_TIMEOUT_SECONDS", "4"))
COMPARABLES_TIMEOUT = float(os.getenv("COMPARABLES_TIMEOUT_SECONDS", "3"))
log = logging.getLogger(__name__)
CACHE_TTL = float(os.getenv("SEARCH_CACHE_TTL_HOURS", "24")) * 3600
CACHE_MAX = 512
MIN_PRICE, MAX_PRICE = 100, 100_000_000
MIN_POINTS = 3
# Web search has a monthly quota: only search when our own comparables are thin (ADR 0003 §5).
# Only TRUE matches (same model family/variant) count toward skipping the web (demo bugs #1/#2).
COMPARABLES_ENOUGH = int(os.getenv("COMPARABLES_ENOUGH", "3"))
MAX_CALLS_PER_ATTEMPT = int(os.getenv("SEARCH_MAX_CALLS_PER_ATTEMPT", "3"))

CONDITION_FACTOR = {"new": 1.0, "like_new": 0.9, "good": 0.8, "fair": 0.65, "poor": 0.5}

# Details we ask for on a retry when they are missing (ADR 0003 §5.7).
ASKABLE = {
    "brand": "the brand",
    "variant": "the model/variant (e.g. storage, size)",
    "age_months": "how old it is",
    "condition": "its condition (new, like new, good, fair, poor)",
    "accessories": "whether the box/accessories/bill are included",
}


@dataclass
class WebResult:
    title: str
    url: str
    snippet: str = ""


@dataclass
class PricePoint:
    price: int
    source: str          # url or "listing:ID"
    title: str
    kind: str            # "listing" | "web_used" | "web_new"
    category: str | None = None


@dataclass
class Estimate:
    suggested: int | None
    low: int | None
    high: int | None
    n: int
    confidence: str                       # "high" | "medium" | "low" | "none"
    sources: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    provider: str = "none"
    errors: list[str] = field(default_factory=list)
    usage: dict = field(default_factory=dict)   # latency_ms per stage, web_queries, cache

    def to_dict(self):
        return asdict(self)


# --------------------------------------------------------------------------- providers
class SearchProvider(Protocol):
    name: str

    def search(self, query: str, *, count: int = 10, timeout: float = WEB_TIMEOUT) -> list[WebResult]: ...


class NullSearch:
    name = "none"

    def search(self, query, *, count=10, timeout=WEB_TIMEOUT):
        return []


class TavilySearch:
    """Tavily Search API (client decision 2026-12-23): 1,000 free credits/month, no card,
    returns cleaned page content. `basic` depth = 1 credit; `advanced` (2 credits) only via TAVILY_SEARCH_DEPTH.
    Future providers (Exa, Serper, Brave) only need to implement SearchProvider."""
    name = "tavily"
    URL = "https://api.tavily.com/search"

    def __init__(self, api_key: str, session: requests.Session | None = None, depth: str | None = None):
        self.api_key = api_key
        self.http = session or requests.Session()
        self.depth = depth or os.getenv("TAVILY_SEARCH_DEPTH", "basic")

    def search(self, query, *, count=10, timeout=WEB_TIMEOUT):
        r = self.http.post(
            self.URL,
            json={"query": query, "search_depth": self.depth, "max_results": min(count, 10),
                  "country": "india", "include_answer": False, "include_raw_content": False},
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            timeout=timeout,
        )
        r.raise_for_status()
        return [WebResult(i.get("title", ""), i.get("url", ""), (i.get("content") or "")[:1500])
                for i in r.json().get("results") or []]


def provider_from_env(env=os.environ) -> SearchProvider:
    choice = (env.get("SEARCH_PROVIDER") or "").strip().lower()
    if not choice:
        choice = "tavily" if env.get("TAVILY_API_KEY") else "none"
    if choice == "tavily" and env.get("TAVILY_API_KEY"):
        return TavilySearch(env["TAVILY_API_KEY"])
    return NullSearch()


class CachedProvider:
    """TTL + size bounded cache around a provider, keyed on provider + normalised query."""

    def __init__(self, inner: SearchProvider, ttl=CACHE_TTL, max_entries=CACHE_MAX, clock=time.monotonic):
        self.inner, self.ttl, self.max, self.clock = inner, ttl, max_entries, clock
        self.name = inner.name
        self._data: dict[str, tuple[float, list[WebResult]]] = {}
        self._lock = threading.Lock()

    def _key(self, query, count):
        return f"{self.name}:{count}:{' '.join(query.lower().split())}"

    def is_cached(self, query, count=10):
        with self._lock:
            hit = self._data.get(self._key(query, count))
        return bool(hit) and self.clock() - hit[0] < self.ttl

    def search(self, query, *, count=10, timeout=WEB_TIMEOUT):
        key = self._key(query, count)
        now = self.clock()
        with self._lock:
            hit = self._data.get(key)
            if hit and now - hit[0] < self.ttl:
                return hit[1]
        results = self.inner.search(query, count=count, timeout=timeout)
        with self._lock:
            if len(self._data) >= self.max:
                self._data.pop(min(self._data, key=lambda k: self._data[k][0]))
            self._data[key] = (now, results)
        return results


# --------------------------------------------------------------------------- price parsing
_NUM = r"(\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d+)?)"
_UNIT = r"\s*(k|thousand|lakhs?|lacs?|l\b|cr|crores?)?"
PRICE_RE = re.compile(r"(?:₹|\brs\.?|\binr)\s*" + _NUM + _UNIT, re.I)
# Prices that are not the item price.
NOISE_AFTER = re.compile(r"^\s*(?:/|per\s+)?\s*(?:-?\s*)?(?:month|mo\b|emi|off\b|cashback|discount|instant)", re.I)
NOISE_BEFORE = re.compile(r"(?:emi|save|off|cashback|discount|exchange|upto|up to|bonus)[^₹]{0,12}$", re.I)
_MULT = {"k": 1e3, "thousand": 1e3, "l": 1e5, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
         "cr": 1e7, "crore": 1e7, "crores": 1e7}


def parse_inr(text: str) -> list[int]:
    """Extract INR amounts that have an explicit currency marker; skip EMI/discount amounts."""
    out = []
    for m in PRICE_RE.finditer(text or ""):
        if NOISE_AFTER.match(text[m.end():]) or NOISE_BEFORE.search(text[:m.start()]):
            continue
        value = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "").lower()
        value *= _MULT.get(unit, 1)
        if MIN_PRICE <= value <= MAX_PRICE:
            out.append(int(round(value)))
    return out


def remove_outliers(values: list[int]) -> list[int]:
    if len(values) < 4:
        return sorted(values)
    q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
    iqr = q3 - q1
    kept = [v for v in values if q1 - 1.5 * iqr <= v <= q3 + 1.5 * iqr]
    med = statistics.median(kept)
    return sorted(v for v in kept if med / 3 <= v <= med * 3)


def _round100(x: float) -> int:
    return int(round(x / 100.0) * 100)


# --------------------------------------------------------------------------- queries
# Each research attempt phrases the web search differently, so a retry can find new prices (demo bug #3).
QUERY_VARIANTS = [
    ("{b} used price India", "{b} price India"),
    ("second hand {b} price OLX Cashify", "{b} resale value India"),
    ("{b} refurbished price India", "{b} launch price India"),
]


def build_queries(details: dict, attempt: int = 1) -> tuple[str, str]:
    """(used-price query, new-price query) for this attempt. Contact fields are never included."""
    parts = [details.get(k) for k in ("brand", "title", "variant")]
    words = []
    for p in parts:
        for w in str(p or "").split():
            if w.lower() not in {x.lower() for x in words}:
                words.append(w)
    base = " ".join(words)
    used, new = QUERY_VARIANTS[(max(attempt, 1) - 1) % len(QUERY_VARIANTS)]
    return used.format(b=base), new.format(b=base)


# --------------------------------------------------------------------------- matching
MODIFIERS = {"pro", "max", "plus", "mini", "ultra", "lite", "fe", "air", "prime", "neo", "se", "note", "fold", "flip"}
STOP = {"used", "new", "second", "hand", "sale", "for", "with", "and", "the", "a", "in", "of", "price", "india",
        "black", "white", "blue", "red", "green", "gold", "silver", "grey", "gray", "pink", "purple", "midnight",
        "starlight", "graphite", "colour", "color", "condition", "good", "excellent", "mint", "like", "box", "bill"}
_STORAGE = re.compile(r"^\d+(gb|tb)$")


def _tokens(text: str) -> list[str]:
    t = re.sub(r"(\d+)\s*(gb|tb)\b", r"\1\2", str(text or "").lower())
    return re.findall(r"[a-z0-9]+", t)


def match_spec(details: dict) -> dict:
    """What a comparable must share with the item: model numbers, name words, modifiers, storage."""
    title_toks = _tokens(details.get("title"))
    brand = set(_tokens(details.get("brand")))
    all_toks = title_toks + _tokens(details.get("variant"))
    storage = {t for t in all_toks if _STORAGE.match(t)}
    numbers = {t for t in title_toks if re.search(r"\d", t) and not _STORAGE.match(t)}
    words = [t for t in title_toks if t.isalpha() and t not in STOP and t not in MODIFIERS and t not in brand]
    names = set(words[:1] + words[-1:]) if words else set()
    return {"numbers": numbers, "names": names, "modifiers": set(all_toks) & MODIFIERS, "storage": storage,
            "category": (details.get("category") or "").strip().lower()}


def is_match(text: str, spec: dict, category: str | None = None) -> bool:
    """True only for the same model family (and storage, when both sides state one)."""
    if category and spec["category"] and category.strip().lower() != spec["category"]:
        return False
    toks = set(_tokens(text))
    if not spec["numbers"] <= toks or not spec["names"] <= toks:
        return False
    if (toks & MODIFIERS) != spec["modifiers"]:   # iPhone 13 must not match iPhone 13 Pro / iPad Pro
        return False
    other_storage = {t for t in toks if _STORAGE.match(t)}
    if spec["storage"] and other_storage and not (spec["storage"] & other_storage):
        return False
    return True


def is_exact(text: str, spec: dict, category: str | None = None) -> bool:
    """Counts toward 'enough comparables': same model AND the same storage stated (when the item has one)."""
    if not is_match(text, spec, category):
        return False
    toks = set(_tokens(text))
    return not spec["storage"] or bool(spec["storage"] & {t for t in toks if _STORAGE.match(t)})


def missing_details(details: dict) -> list[str]:
    return [k for k in ASKABLE if not details.get(k)]


def search_comparables(query: str, django_url: str | None = None, timeout=COMPARABLES_TIMEOUT,
                       http: Callable = requests.get) -> list[PricePoint]:
    base = (django_url or os.getenv("DJANGO_URL", "http://127.0.0.1:8000")).rstrip("/")
    headers = {}
    if os.getenv("INTERNAL_API_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['INTERNAL_API_TOKEN']}"
    r = http(f"{base}/api/search", params={"q": query, "limit": 20}, headers=headers, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    rows = data if isinstance(data, list) else data.get("results", [])
    points = []
    for row in rows:
        # Privacy (bug A): only published listings are market prices; drafts must never be comparables.
        if row.get("status") not in (None, "published"):
            continue
        try:
            price = int(float(row.get("price")))
        except (TypeError, ValueError):
            continue
        if MIN_PRICE <= price <= MAX_PRICE:
            cat = row.get("category") if isinstance(row.get("category"), str) else None
            points.append(PricePoint(price, f"listing:{row.get('id')}", row.get("title", ""), "listing", cat))
    return points


def _web_points(results: list[WebResult], kind: str, spec: dict | None = None) -> list[PricePoint]:
    points = []
    for r in results:
        if spec is not None and not is_match(r.title, spec):
            continue
        prices = parse_inr(f"{r.title} {r.snippet}")
        if prices:  # one point per page: its median price, so one noisy page can't dominate
            points.append(PricePoint(int(statistics.median(prices)), r.url, r.title, kind))
    return points


# --------------------------------------------------------------------------- research()
def research(details: dict, *, provider: SearchProvider | None = None,
             comparables: Callable[[str], list[PricePoint]] | None = None,
             budget: SearchBudget | None = None, attempt: int = 1) -> Estimate:
    """Comparables first; web search when fewer than COMPARABLES_ENOUGH true matches (or on a retry),
    within the monthly budget (<= 2 calls). Only same-model items are used as prices."""
    provider = provider or default_provider()
    comparables = comparables or search_comparables
    budget = budget or DjangoBudget()
    title = (details.get("title") or "").strip()
    if not title:
        return Estimate(None, None, None, 0, "none", missing=["title"], provider=provider.name)
    used_q, new_q = build_queries(details, attempt)
    spec = match_spec(details)
    errors: list[str] = []
    latency: dict[str, int] = {}
    t0 = time.monotonic()

    def safe(stage, fn, *a, **kw):
        start = time.monotonic()
        try:
            return fn(*a, **kw)
        except Exception as exc:  # a failed source degrades the estimate, never the request
            errors.append(f"{stage}: {type(exc).__name__}")
            return []
        finally:
            latency[stage] = int((time.monotonic() - start) * 1000)

    raw_cmp = safe("comparables", comparables, " ".join(filter(None, [details.get("brand"), title])))
    cmp_points = [p for p in raw_cmp if is_match(p.title, spec, p.category)]
    dropped = len(raw_cmp) - len(cmp_points)
    exact = sum(1 for p in cmp_points if is_exact(p.title, spec, p.category))
    used, new, web_calls, web_skipped = [], [], 0, None
    if provider.name == "none":
        web_skipped = "no_provider"
    elif exact >= COMPARABLES_ENOUGH and attempt <= 1:   # a retry always broadens to the web
        web_skipped = "enough_comparables"
    else:
        queries = [used_q, new_q][:max(0, MAX_CALLS_PER_ATTEMPT)]
        is_cached = getattr(provider, "is_cached", lambda q: False)
        paid = [q for q in queries if not is_cached(q)]
        if paid and not budget.reserve(len(paid)):
            web_skipped = "monthly_limit"
        else:
            web_calls = len(paid)
            with ThreadPoolExecutor(max_workers=2) as pool:
                f_used = pool.submit(safe, "web_used", provider.search, used_q) if used_q in queries else None
                f_new = pool.submit(safe, "web_new", provider.search, new_q) if new_q in queries else None
                used = f_used.result() if f_used else []
                new = f_new.result() if f_new else []

    factor = CONDITION_FACTOR.get(details.get("condition") or "good", 0.8)
    points = list(cmp_points) + _web_points(used, "web_used", spec)
    used_urls = {r.url for r in used}
    for p in _web_points([r for r in new if r.url not in used_urls], "web_new", spec):  # a page counts once
        points.append(PricePoint(int(p.price * factor), p.source, p.title, "web_new"))

    # Our own listings are the market we sell into: weight them x2.
    weighted = [p.price for p in points for _ in range(2 if p.kind == "listing" else 1)]
    kept = remove_outliers(weighted)
    missing = missing_details(details)
    latency["total"] = int((time.monotonic() - t0) * 1000)
    usage = {"latency_ms": latency, "web_queries": web_calls, "web_skipped": web_skipped,
             "comparables_matched": len(cmp_points), "comparables_exact": exact, "comparables_dropped": dropped, "attempt": attempt}
    if len(set(kept)) == 0 or len(kept) < MIN_POINTS:
        return Estimate(None, None, None, len(points), "none" if not kept else "low",
                        sources=_sources(points, kept), missing=missing,
                        provider=provider.name, errors=errors, usage=usage)
    q1, med, q3 = statistics.quantiles(kept, n=4, method="inclusive")
    distinct_sources = len({p.source for p in points if p.price in kept})
    confidence = "high" if distinct_sources >= 6 else "medium" if distinct_sources >= 3 else "low"
    return Estimate(_round100(med), _round100(q1), _round100(q3), distinct_sources, confidence,
                    sources=_sources(points, kept), missing=missing, provider=provider.name, errors=errors, usage=usage)


def _sources(points: list[PricePoint], kept: list[int], limit=5) -> list[dict]:
    if not kept:
        return []
    lo, hi = min(kept), max(kept)
    med = statistics.median(kept)
    # Show web sources too (orchestrator: the proposal must cite web prices when Tavily ran):
    # alternate listing / web picks, each ordered by closeness to the median.
    seen, groups = set(), {"listing": [], "web": []}
    for p in sorted((p for p in points if lo <= p.price <= hi), key=lambda p: abs(p.price - med)):
        if p.source not in seen:
            seen.add(p.source)
            groups["listing" if p.kind == "listing" else "web"].append(p)
    out = []
    while len(out) < limit and (groups["listing"] or groups["web"]):
        for kind in ("listing", "web"):
            if groups[kind] and len(out) < limit:
                p = groups[kind].pop(0)
                out.append({"title": p.title[:120], "source": p.source, "price": p.price, "kind": p.kind})
    return out


class SearchBudget(Protocol):
    def reserve(self, calls: int) -> bool: ...


class DjangoBudget:
    """Monthly web-search cap (SEARCH_MONTHLY_LIMIT, default 900) kept in a Django DB counter.

    POST {DJANGO_URL}/api/internal/search-usage/ {"calls": n} -> 200 {"allowed": bool, "used": int, "limit": int}.
    Any failure means "not allowed": we fall back to comparables only, so we can never overspend.
    """

    def __init__(self, django_url=None, http: Callable = requests.post, timeout=2.0):
        self.url = (django_url or os.getenv("DJANGO_URL", "http://127.0.0.1:8000")).rstrip("/") + "/api/internal/search-usage/"
        self.http, self.timeout = http, timeout

    def reserve(self, calls):
        """True = allowed. False with last_error=None = a real refusal (limit reached); False with
        last_error set = the counter couldn't be reached (fail closed, but say "temporarily unavailable")."""
        self.last_error = None
        headers = {}
        if os.getenv("INTERNAL_API_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['INTERNAL_API_TOKEN']}"
        try:
            r = self.http(self.url, json={"calls": calls}, headers=headers, timeout=self.timeout)
            if r.status_code != 200:
                self.last_error = f"http_{r.status_code}"
                log.warning("search budget: counter returned HTTP %s", r.status_code)
                return False
            return bool(r.json().get("allowed"))
        except Exception as exc:
            self.last_error = type(exc).__name__
            log.warning("search budget: counter unreachable (%s)", self.last_error)
            return False


class UnlimitedBudget:
    def reserve(self, calls):
        return True


_default: SearchProvider | None = None


def default_provider() -> SearchProvider:
    global _default
    if _default is None:
        _default = CachedProvider(provider_from_env())
    return _default
