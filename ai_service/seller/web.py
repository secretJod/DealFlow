"""Help-path web research: Tavily advanced search + crawl (ADR 0003 §8.3.4).

    fetch_pages(queries, include_domains) -> WebPages(pages=[{url, title, content}], missing, usage)

* search_depth="advanced", include_raw_content=True, max_results=5; queries run in parallel (8 s each).
* Results without raw content: Tavily /extract on the top 3 URLs (the crawl step).
* Cache: sha256(query + domains + depth), TTL 24 h (SEARCH_CACHE_TTL_HOURS). Cache hits cost nothing.
* Budget: credits are reserved against the Django counter (SEARCH_MONTHLY_LIMIT) before any paid call;
  when exhausted -> pages=[] and missing=["web budget exhausted"]. The help path never skips the web
  for any other reason.
* Privacy: callers pass only query strings built from item details; free text / contact never reach here.
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

import requests

from .research import DjangoBudget, SearchBudget

from tracing import traceable  # noqa: E402  (#234, no-op without a LangSmith key)

SEARCH_URL = "https://api.tavily.com/search"
EXTRACT_URL = "https://api.tavily.com/extract"
DEPTH = "advanced"
MAX_RESULTS = 5
TIMEOUT = float(os.getenv("WEB_RESEARCH_TIMEOUT", "8"))
EXTRACT_TOP = 3
PAGE_MAX = 6000                      # 6 kB of text per page (ADR §8.2)
MAX_QUERIES = 4
CACHE_TTL = float(os.getenv("SEARCH_CACHE_TTL_HOURS", "24")) * 3600
CACHE_MAX = 512
BUDGET_EXHAUSTED = "web budget exhausted"
BUDGET_UNAVAILABLE = "web search temporarily unavailable"
NO_PROVIDER = "web search not configured"


def search_credits(depth: str = DEPTH) -> int:
    """Tavily: basic search = 1 credit, advanced = 2."""
    return 2 if depth == "advanced" else 1


def extract_credits(n_urls: int) -> int:
    """Tavily /extract (basic): 1 credit per 5 successful URLs."""
    return -(-n_urls // 5) if n_urls > 0 else 0


def cache_key(query: str, domains: list[str] | None, depth: str) -> str:
    q = " ".join(query.lower().split())
    d = ",".join(sorted(x.lower() for x in domains or []))
    return hashlib.sha256(f"{q}|{d}|{depth}".encode()).hexdigest()


class TTLCache:
    def __init__(self, ttl=CACHE_TTL, max_entries=CACHE_MAX, clock=time.monotonic):
        self.ttl, self.max, self.clock = ttl, max_entries, clock
        self._data: dict[str, tuple[float, object]] = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            hit = self._data.get(key)
        return hit[1] if hit and self.clock() - hit[0] < self.ttl else None

    def put(self, key, value):
        with self._lock:
            if key not in self._data and len(self._data) >= self.max:
                self._data.pop(min(self._data, key=lambda k: self._data[k][0]))
            self._data[key] = (self.clock(), value)

    def clear(self):
        with self._lock:
            self._data.clear()


class TavilyClient:
    """Thin Tavily HTTP client: search (advanced, raw content) and extract."""
    name = "tavily"

    def __init__(self, api_key: str, session: requests.Session | None = None):
        self.api_key = api_key
        self.http = session or requests.Session()

    def _post(self, url, body, timeout):
        r = self.http.post(url, json=body, timeout=timeout,
                           headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
        r.raise_for_status()
        return r.json()

    def search(self, query, *, include_domains=None, depth=DEPTH, timeout=TIMEOUT):
        body = {"query": query, "search_depth": depth, "max_results": MAX_RESULTS, "country": "india",
                "include_answer": False, "include_raw_content": True}
        if include_domains:
            body["include_domains"] = list(include_domains)
        data = self._post(SEARCH_URL, body, timeout)
        return [{"url": i.get("url", ""), "title": i.get("title", ""),
                 "content": (i.get("raw_content") or "")[:PAGE_MAX], "snippet": (i.get("content") or "")[:1500]}
                for i in data.get("results") or [] if i.get("url")]

    def extract(self, urls, *, timeout=TIMEOUT):
        data = self._post(EXTRACT_URL, {"urls": list(urls), "extract_depth": "basic"}, timeout)
        return {i.get("url", ""): (i.get("raw_content") or "")[:PAGE_MAX] for i in data.get("results") or []}


def client_from_env(env=os.environ):
    choice = (env.get("SEARCH_PROVIDER") or "tavily").strip().lower()
    if choice == "tavily" and env.get("TAVILY_API_KEY"):
        return TavilyClient(env["TAVILY_API_KEY"])
    return None


@dataclass
class WebPages:
    pages: list[dict]                       # [{url, title, content}]
    missing: list[str] = field(default_factory=list)
    usage: dict = field(default_factory=dict)


_cache = TTLCache()
_client_singleton = None


def _default_client():
    global _client_singleton
    if _client_singleton is None:
        _client_singleton = client_from_env()
    return _client_singleton


@traceable("tavily.fetch_pages")
def fetch_pages(queries: list[str], include_domains: list[str] | None = None, *, client=None,
                budget: SearchBudget | None = None, cache: TTLCache | None = None,
                depth: str = DEPTH, timeout: float = TIMEOUT,
                clock: Callable[[], float] = time.monotonic) -> WebPages:
    client = client if client is not None else _default_client()
    budget = budget or DjangoBudget()
    cache = cache if cache is not None else _cache
    t0 = clock()
    queries = list(dict.fromkeys(q.strip() for q in queries if q and q.strip()))[:MAX_QUERIES]
    usage = {"tavily_credits": 0, "web_queries": 0, "cached_queries": 0, "extracted": 0,
             "errors": [], "timings_ms": {}, "queries": queries}
    if client is None:
        return WebPages([], [NO_PROVIDER], usage)
    if not queries:
        return WebPages([], ["no search queries"], usage)

    hits = {q: cache.get(cache_key(q, include_domains, depth)) for q in queries}
    paid = [q for q in queries if hits[q] is None]
    usage["cached_queries"] = len(queries) - len(paid)
    cost = len(paid) * search_credits(depth)
    if cost and not budget.reserve(cost):
        err = getattr(budget, "last_error", None)
        if err:
            usage["errors"].append(f"budget: {err}")
        return WebPages([], [BUDGET_UNAVAILABLE if err else BUDGET_EXHAUSTED], usage)
    usage["tavily_credits"] += cost
    usage["web_queries"] = len(paid)

    def run(q):
        start = clock()
        try:
            res = client.search(q, include_domains=include_domains, depth=depth, timeout=timeout)
            cache.put(cache_key(q, include_domains, depth), res)
            return res
        except Exception as exc:  # one slow/failed query degrades the result, never the request
            usage["errors"].append(f"search: {type(exc).__name__}")
            return []
        finally:
            usage["timings_ms"][f"search_{queries.index(q) + 1}"] = int((clock() - start) * 1000)

    if paid:
        with ThreadPoolExecutor(max_workers=len(paid)) as pool:
            for q, res in zip(paid, pool.map(run, paid)):
                hits[q] = res

    pages, seen = [], set()
    for q in queries:
        for r in hits[q] or []:
            if r["url"] not in seen:
                seen.add(r["url"])
                pages.append(dict(r))

    # Crawl: top results that came back without raw content.
    thin = [p for p in pages if not p.get("content")][:EXTRACT_TOP]
    todo = []
    for p in thin:
        cached = cache.get("extract:" + p["url"])
        if cached is not None:
            p["content"] = cached
        else:
            todo.append(p)
    if todo:
        start = clock()
        ecost = extract_credits(len(todo))
        if budget.reserve(ecost):
            usage["tavily_credits"] += ecost
            try:
                got = client.extract([p["url"] for p in todo], timeout=timeout)
                for p in todo:
                    if got.get(p["url"]):
                        p["content"] = got[p["url"]]
                        cache.put("extract:" + p["url"], p["content"])
                        usage["extracted"] += 1
            except Exception as exc:
                usage["errors"].append(f"extract: {type(exc).__name__}")
        else:
            usage["errors"].append("extract: " + BUDGET_EXHAUSTED)
        usage["timings_ms"]["extract"] = int((clock() - start) * 1000)

    for p in pages:  # snippet is only a fallback when the crawl found nothing
        if not p.get("content"):
            p["content"] = p.get("snippet", "")
        p.pop("snippet", None)
    pages = [p for p in pages if p["content"]]
    usage["timings_ms"]["web_research"] = int((clock() - t0) * 1000)
    missing = [] if pages else ["no web pages found for these searches"]
    return WebPages(pages, missing, usage)
