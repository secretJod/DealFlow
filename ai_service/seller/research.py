"""Research node (ADR 0003 §5, issue #106).

research(details) -> Estimate: combines our own comparable listings (/api/search) with live web
results from a pluggable SearchProvider, parses INR prices, drops outliers and returns a range
plus sources. All numbers come from this module; the LLM only explains them.
"""
from __future__ import annotations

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
CACHE_TTL = float(os.getenv("SEARCH_CACHE_TTL_HOURS", "24")) * 3600
CACHE_MAX = 512
MIN_PRICE, MAX_PRICE = 100, 100_000_000
MIN_POINTS = 3
# Web search has a monthly quota: only search when our own comparables are thin (ADR 0003 §5).
COMPARABLES_ENOUGH = int(os.getenv("COMPARABLES_ENOUGH", "5"))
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
def build_queries(details: dict) -> tuple[str, str]:
    """(used-price query, new-price query). Contact fields are never included."""
    parts = [details.get(k) for k in ("brand", "title", "variant")]
    base = " ".join(dict.fromkeys(p.strip() for p in parts if p and str(p).strip()))
    return f"{base} used price India", f"{base} price India"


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
        try:
            price = int(float(row.get("price")))
        except (TypeError, ValueError):
            continue
        if MIN_PRICE <= price <= MAX_PRICE:
            points.append(PricePoint(price, f"listing:{row.get('id')}", row.get("title", ""), "listing"))
    return points


def _web_points(results: list[WebResult], kind: str) -> list[PricePoint]:
    points = []
    for r in results:
        prices = parse_inr(f"{r.title} {r.snippet}")
        if prices:  # one point per page: its median price, so one noisy page can't dominate
            points.append(PricePoint(int(statistics.median(prices)), r.url, r.title, kind))
    return points


# --------------------------------------------------------------------------- research()
def research(details: dict, *, provider: SearchProvider | None = None,
             comparables: Callable[[str], list[PricePoint]] | None = None,
             budget: SearchBudget | None = None) -> Estimate:
    """Comparables first; web search only when they are thin, within the monthly budget (<= 2 calls)."""
    provider = provider or default_provider()
    comparables = comparables or search_comparables
    budget = budget or DjangoBudget()
    title = (details.get("title") or "").strip()
    if not title:
        return Estimate(None, None, None, 0, "none", missing=["title"], provider=provider.name)
    used_q, new_q = build_queries(details)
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

    cmp_points = safe("comparables", comparables, " ".join(filter(None, [details.get("brand"), title])))
    used, new, web_calls, web_skipped = [], [], 0, None
    if provider.name == "none":
        web_skipped = "no_provider"
    elif len(cmp_points) >= COMPARABLES_ENOUGH:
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
    points = list(cmp_points) + _web_points(used, "web_used")
    used_urls = {r.url for r in used}
    for p in _web_points([r for r in new if r.url not in used_urls], "web_new"):  # a page counts once
        points.append(PricePoint(int(p.price * factor), p.source, p.title, "web_new"))

    # Our own listings are the market we sell into: weight them x2.
    weighted = [p.price for p in points for _ in range(2 if p.kind == "listing" else 1)]
    kept = remove_outliers(weighted)
    missing = missing_details(details)
    latency["total"] = int((time.monotonic() - t0) * 1000)
    usage = {"latency_ms": latency, "web_queries": web_calls, "web_skipped": web_skipped}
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
    seen, out = set(), []
    for p in sorted((p for p in points if lo <= p.price <= hi), key=lambda p: (p.kind != "listing", abs(p.price - med))):
        if p.source in seen:
            continue
        seen.add(p.source)
        out.append({"title": p.title[:120], "source": p.source, "price": p.price, "kind": p.kind})
        if len(out) == limit:
            break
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
        headers = {}
        if os.getenv("INTERNAL_API_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['INTERNAL_API_TOKEN']}"
        try:
            r = self.http(self.url, json={"calls": calls}, headers=headers, timeout=self.timeout)
            return r.status_code == 200 and bool(r.json().get("allowed"))
        except Exception:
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
