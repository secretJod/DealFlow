"""seller/web.py: Tavily advanced search + crawl, cache, budget (ADR 0003 §8.3.4). No network."""
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seller import web as W  # noqa: E402


class Budget:
    def __init__(self, allow=True):
        self.allow, self.asked = allow, []

    def reserve(self, n):
        self.asked.append(n)
        return self.allow


class FakeClient:
    def __init__(self, by_query=None, extract=None, fail=()):
        self.by_query, self.extract_map, self.fail = by_query or {}, extract or {}, set(fail)
        self.searches, self.extracts = [], []
        self.lock = threading.Lock()

    def search(self, q, *, include_domains=None, depth="advanced", timeout=8):
        with self.lock:
            self.searches.append((q, tuple(include_domains or ()), depth))
        if q in self.fail:
            raise TimeoutError
        return [dict(r) for r in self.by_query.get(q, [])]

    def extract(self, urls, *, timeout=8):
        self.extracts.append(list(urls))
        return {u: self.extract_map.get(u, "") for u in urls}


def page(url, content="", snippet="snip"):
    return {"url": url, "title": url, "content": content, "snippet": snippet}


def test_parallel_advanced_search_with_domains_and_credits():
    c = FakeClient({"q1": [page("a", "Shine 2023 ₹62,000")], "q2": [page("b", "₹58,000"), page("a", "dup")]})
    b = Budget()
    out = W.fetch_pages(["q1", "q2", "q1"], ["olx.in"], client=c, budget=b, cache=W.TTLCache())
    assert sorted(s[0] for s in c.searches) == ["q1", "q2"]
    assert all(s[1] == ("olx.in",) and s[2] == "advanced" for s in c.searches)
    assert [p["url"] for p in out.pages] == ["a", "b"] and "snippet" not in out.pages[0]
    assert b.asked == [4] and out.usage["tavily_credits"] == 4 and out.missing == []
    assert "web_research" in out.usage["timings_ms"]


def test_extract_crawls_top3_pages_without_raw_content():
    c = FakeClient({"q": [page(u) for u in "abcd"]}, extract={"a": "₹50,000", "b": "₹51,000", "c": ""})
    out = W.fetch_pages(["q"], client=c, budget=Budget(), cache=W.TTLCache())
    assert c.extracts == [["a", "b", "c"]]
    by = {p["url"]: p["content"] for p in out.pages}
    assert by["a"] == "₹50,000" and by["c"] == "snip" and by["d"] == "snip"   # snippet fallback
    assert out.usage["extracted"] == 2 and out.usage["tavily_credits"] == 3


def test_cache_24h_on_query_domains_depth():
    now = [0.0]
    cache = W.TTLCache(clock=lambda: now[0])
    c = FakeClient({"q": [page("a", "₹1,000")]})
    b = Budget()
    W.fetch_pages(["q"], ["olx.in"], client=c, budget=b, cache=cache)
    out = W.fetch_pages(["Q  "], ["OLX.in"], client=c, budget=b, cache=cache)
    assert len(c.searches) == 1 and out.usage["cached_queries"] == 1 and b.asked == [2]
    W.fetch_pages(["q"], None, client=c, budget=b, cache=cache)             # other domains: new key
    assert len(c.searches) == 2
    now[0] = 24 * 3600 + 1
    W.fetch_pages(["q"], ["olx.in"], client=c, budget=b, cache=cache)
    assert len(c.searches) == 3
    assert W.cache_key("q", ["a"], "advanced") != W.cache_key("q", ["a"], "basic")


def test_budget_exhausted_returns_no_pages_and_says_so():
    c = FakeClient({"q": [page("a", "₹1")]})
    out = W.fetch_pages(["q"], client=c, budget=Budget(False), cache=W.TTLCache())
    assert out.pages == [] and out.missing == [W.BUDGET_EXHAUSTED] and c.searches == []


def test_failed_query_degrades_not_crashes():
    c = FakeClient({"ok": [page("a", "₹10,000")]}, fail={"bad"})
    out = W.fetch_pages(["ok", "bad"], client=c, budget=Budget(), cache=W.TTLCache())
    assert [p["url"] for p in out.pages] == ["a"] and out.usage["errors"] == ["search: TimeoutError"]


def test_no_client_or_no_results_explain_missing():
    W._client_singleton = None
    out = W.fetch_pages(["q"], client=None, budget=Budget(), cache=W.TTLCache())
    if W.client_from_env() is None:
        assert out.pages == [] and out.missing == [W.NO_PROVIDER]
    assert W.client_from_env({}) is None
    W._client_singleton = None
    out = W.fetch_pages(["q"], client=FakeClient(), budget=Budget(), cache=W.TTLCache())
    assert out.pages == [] and out.missing


def test_tavily_client_request_shape():
    sent = {}

    class Resp:
        def __init__(self, data): self.data = data
        def raise_for_status(self): pass
        def json(self): return self.data

    class Session:
        def post(self, url, json, headers, timeout):
            sent[url] = (json, headers, timeout)
            if url == W.SEARCH_URL:
                return Resp({"results": [{"url": "u", "title": "t", "content": "s", "raw_content": "x" * 9000}]})
            return Resp({"results": [{"url": "u", "raw_content": "page"}]})

    cl = W.TavilyClient("k", Session())
    res = cl.search("q", include_domains=["olx.in"])
    body, headers, timeout = sent[W.SEARCH_URL]
    assert body["search_depth"] == "advanced" and body["include_raw_content"] is True
    assert body["max_results"] == 5 and body["include_domains"] == ["olx.in"] and timeout == W.TIMEOUT
    assert headers["Authorization"] == "Bearer k" and len(res[0]["content"]) == W.PAGE_MAX
    assert cl.extract(["u"]) == {"u": "page"}


def test_unreachable_budget_counter_is_not_reported_as_exhausted():
    from seller.research import DjangoBudget

    def down(*a, **k):
        raise ConnectionError
    b = DjangoBudget("http://x", http=down)
    out = W.fetch_pages(["q"], client=FakeClient({"q": [page("a", "₹1")]}), budget=b, cache=W.TTLCache())
    assert out.missing == [W.BUDGET_UNAVAILABLE] and out.usage["errors"] == ["budget: ConnectionError"]

    class Refused:
        status_code = 200
        def json(self): return {"allowed": False}
    b = DjangoBudget("http://x", http=lambda *a, **k: Refused())
    out = W.fetch_pages(["q"], client=FakeClient(), budget=b, cache=W.TTLCache())
    assert out.missing == [W.BUDGET_EXHAUSTED]
