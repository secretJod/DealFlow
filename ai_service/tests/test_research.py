"""Research node tests (#106). All search is mocked: no network."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seller import research as R  # noqa: E402

RealDjangoBudget = R.DjangoBudget


@pytest.fixture(autouse=True)
def _unlimited_budget(monkeypatch):
    monkeypatch.setattr(R, "DjangoBudget", R.UnlimitedBudget)


class FakeProvider:
    name = "fake"

    def __init__(self, by_query=None, fail=False):
        self.by_query = by_query or {}
        self.calls = []
        self.fail = fail

    def search(self, query, *, count=10, timeout=4):
        self.calls.append(query)
        if self.fail:
            raise TimeoutError("slow")
        for key, results in self.by_query.items():
            if key in query:
                return results
        return []


def web(title, snippet, url):
    return R.WebResult(title, url, snippet)


USED = [
    web("Used iPhone 13 128GB", "Selling at ₹38,000 negotiable", "https://a.example/1"),
    web("iPhone 13 second hand", "Price Rs. 36,500 in Jaipur", "https://b.example/2"),
    web("Refurbished iPhone 13", "Now ₹40k only. EMI ₹2,000/month", "https://c.example/3"),
    web("iPhone 13 scam", "Buy for ₹3,999!!!", "https://spam.example/4"),
]
NEW = [web("Apple iPhone 13 128GB", "MRP ₹49,900", "https://shop.example/new")]


def comparables_stub(points):
    def fn(query):
        fn.query = query
        return points
    return fn


LISTINGS = [R.PricePoint(37000, "listing:50", "iPhone 13 128GB", "listing"),
            R.PricePoint(39000, "listing:21", "iPhone 13", "listing")]


@pytest.mark.parametrize("text,expected", [
    ("Price ₹38,000", [38000]),
    ("Rs. 1,23,456 only", [123456]),
    ("INR 45k", [45000]),
    ("₹1.2 lakh", [120000]),
    ("EMI ₹2,000/month", []),
    ("save ₹5,000 today", []),
    ("₹500 off on exchange", []),
    ("38000 without currency", []),
    ("₹50", []),  # below MIN_PRICE
])
def test_parse_inr(text, expected):
    assert R.parse_inr(text) == expected


def test_remove_outliers_drops_extremes():
    assert R.remove_outliers([3999, 36500, 37000, 38000, 39000, 40000, 400000]) == [36500, 37000, 38000, 39000, 40000]


def test_research_combines_comparables_and_web_into_range():
    provider = FakeProvider({"used price": USED, "13 128GB price": NEW})
    est = R.research({"title": "iPhone 13", "brand": "Apple", "variant": "128GB", "condition": "good"},
                     provider=provider, comparables=comparables_stub(LISTINGS))
    assert est.suggested is not None and est.low <= est.suggested <= est.high
    assert 35000 <= est.suggested <= 41000
    srcs = [s["source"] for s in est.sources]
    assert "https://spam.example/4" not in srcs          # outlier dropped
    assert srcs[0].startswith("listing:")                 # our listings cited first
    assert est.suggested % 100 == 0
    assert est.usage["web_queries"] == 2 and "total" in est.usage["latency_ms"]


def test_new_price_is_discounted_by_condition():
    provider = FakeProvider({"price India": [web("New", "₹50,000", "https://n.example")] * 1})
    pts = R._web_points(provider.search("x price India"), "web_new")
    assert pts[0].price == 50000
    est = R.research({"title": "Phone", "condition": "fair"}, provider=FakeProvider({"Phone price": [
        web("Phone new", "₹50,000", f"https://n{i}.example") for i in range(3)]}), comparables=comparables_stub([]))
    assert est.suggested == 32500  # 50000 x 0.65


def test_too_little_data_returns_no_number_and_asks_for_details():
    est = R.research({"title": "Mystery gadget"}, provider=FakeProvider(), comparables=comparables_stub([]))
    assert est.suggested is None and est.confidence == "none"
    assert {"brand", "variant", "condition"} <= set(est.missing)


def test_failing_provider_degrades_to_comparables_only():
    # 2 true matches < COMPARABLES_ENOUGH (3), so the web is tried and fails; the estimate uses listings only.
    pts = LISTINGS
    est = R.research({"title": "iPhone 13"}, provider=FakeProvider(fail=True), comparables=comparables_stub(pts))
    assert est.suggested == 38000
    assert any(e.startswith("web_used") for e in est.errors)


def test_contact_details_never_reach_search():
    provider = FakeProvider()
    cmp = comparables_stub([])
    R.research({"title": "iPhone 13", "phone": "+919876543210", "whatsapp": "+919876543210"},
               provider=provider, comparables=cmp)
    assert all("98765" not in q for q in provider.calls + [cmp.query])


def test_missing_title_short_circuits():
    provider = FakeProvider()
    est = R.research({}, provider=provider, comparables=comparables_stub([]))
    assert est.missing == ["title"] and provider.calls == []


def test_cache_hits_and_expires():
    inner = FakeProvider({"q": USED})
    now = [0.0]
    cached = R.CachedProvider(inner, ttl=10, clock=lambda: now[0])
    cached.search("Q  used"); cached.search("q used")
    assert len(inner.calls) == 1
    now[0] = 11
    cached.search("q used")
    assert len(inner.calls) == 2


def test_cache_is_bounded():
    inner = FakeProvider()
    now = [0.0]
    cached = R.CachedProvider(inner, max_entries=2, clock=lambda: now[0])
    for i in range(3):
        now[0] = i
        cached.search(f"q{i}")
    assert len(cached._data) == 2


@pytest.mark.parametrize("env,name", [
    ({}, "none"),
    ({"TAVILY_API_KEY": "k"}, "tavily"),
    ({"SEARCH_PROVIDER": "brave", "BRAVE_API_KEY": "k"}, "none"),  # future provider, not implemented
    ({"SEARCH_PROVIDER": "google", "GOOGLE_API_KEY": "k"}, "none"),  # Google dropped (API sunset 2027-01-01)
    ({"SEARCH_PROVIDER": "none", "TAVILY_API_KEY": "k"}, "none"),
])
def test_provider_from_env(env, name):
    assert R.provider_from_env(env).name == name


class FakeResp:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def test_tavily_request_and_parsing():
    class Session:
        def post(self, url, json, headers, timeout):
            self.args = (url, json, headers, timeout)
            return FakeResp({"results": [{"title": "T", "url": "u", "content": "Used ₹1,000", "score": 0.9}]})
    s = Session()
    out = R.TavilySearch("tvly-secret", session=s).search("iphone", timeout=2)
    assert out[0].url == "u" and "₹1,000" in out[0].snippet
    url, body, headers, timeout = s.args
    assert url == "https://api.tavily.com/search" and headers["Authorization"] == "Bearer tvly-secret"
    assert body["search_depth"] == "basic" and body["query"] == "iphone" and timeout == 2


def test_comparables_parses_search_api():
    def http(url, params, headers, timeout):
        assert url.endswith("/api/search") and params["limit"] == 20
        return FakeResp({"results": [{"id": 5, "title": "A", "price": "1500.00"}, {"id": 6, "price": None}]})
    pts = R.search_comparables("a", django_url="http://d", http=http)
    assert [(p.price, p.source) for p in pts] == [(1500, "listing:5")]


def test_page_in_both_used_and_new_results_counts_once():
    page = [web("iPhone", "₹50,000", "https://same.example")]
    provider = FakeProvider({"used price": page, "price India": page})
    est = R.research({"title": "iPhone", "condition": "fair"}, provider=provider, comparables=comparables_stub([]))
    assert est.sources == [] or all(s["kind"] == "web_used" for s in est.sources)


class Budget:
    def __init__(self, allow):
        self.allow, self.asked = allow, []

    def reserve(self, calls):
        self.asked.append(calls)
        return self.allow


def many_listings(n):
    return [R.PricePoint(30000 + i * 100, f"listing:{i}", "iPhone", "listing") for i in range(n)]


def test_enough_comparables_skip_web_search():
    provider, budget = FakeProvider({"used": USED}), Budget(True)
    est = R.research({"title": "iPhone"}, provider=provider, comparables=comparables_stub(many_listings(5)), budget=budget)
    assert provider.calls == [] and budget.asked == []
    assert est.usage["web_skipped"] == "enough_comparables"
    assert est.suggested is not None


def test_thin_comparables_call_web_at_most_twice():
    provider, budget = FakeProvider({"used price": USED}), Budget(True)
    est = R.research({"title": "iPhone 13"}, provider=provider, comparables=comparables_stub(LISTINGS), budget=budget)
    assert len(provider.calls) == 2 and budget.asked == [2] and est.usage["web_queries"] == 2


def test_monthly_limit_falls_back_to_comparables_only():
    provider = FakeProvider({"used price": USED})
    est = R.research({"title": "iPhone 13"}, provider=provider,
                     comparables=comparables_stub(LISTINGS + [R.PricePoint(38000, "listing:9", "x", "listing")]),
                     budget=Budget(False))
    assert provider.calls == [] and est.usage["web_skipped"] == "monthly_limit"
    assert est.suggested == 38000 and all(s["kind"] == "listing" for s in est.sources)


def test_cached_queries_do_not_consume_budget():
    inner = FakeProvider({"used price": USED})
    cached = R.CachedProvider(inner)
    budget = Budget(True)
    for _ in range(2):
        R.research({"title": "iPhone 13"}, provider=cached, comparables=comparables_stub([]), budget=budget)
    assert budget.asked == [2] and len(inner.calls) == 2


def test_django_budget_denies_on_error_and_respects_allowed():
    class Resp:
        status_code = 200
        def json(self):
            return {"allowed": True}
    def boom(*a, **k):
        raise ConnectionError
    assert RealDjangoBudget(django_url="http://d", http=boom).reserve(2) is False
    seen = {}
    def ok(url, json, headers, timeout):
        seen.update(url=url, json=json)
        return Resp()
    assert RealDjangoBudget(django_url="http://d", http=ok).reserve(2) is True
    assert seen == {"url": "http://d/api/internal/search-usage/", "json": {"calls": 2}}


def test_max_calls_per_attempt_env_caps_web_calls(monkeypatch):
    monkeypatch.setattr(R, "MAX_CALLS_PER_ATTEMPT", 1)
    provider, budget = FakeProvider({"used price": USED}), Budget(True)
    R.research({"title": "iPhone 13"}, provider=provider, comparables=comparables_stub([]), budget=budget)
    assert len(provider.calls) == 1 and budget.asked == [1]


# ---- demo bugs (draft 203): loose comparables, skipped Tavily, identical retries ----
LOOSE = [R.PricePoint(60000, "listing:1", "iPad Pro 11 128GB", "listing"),
         R.PricePoint(55000, "listing:2", "OnePlus 12 256GB", "listing"),
         R.PricePoint(52000, "listing:3", "iPhone 14 128GB", "listing"),
         R.PricePoint(54000, "listing:4", "Apple iPhone 14 Plus", "listing"),
         R.PricePoint(48000, "listing:5", "iPhone 13 Pro 128GB", "listing"),
         R.PricePoint(41000, "listing:6", "iPhone 13 256GB", "listing"),
         R.PricePoint(38000, "listing:7", "Apple iPhone 13 (128 GB) Blue", "listing"),
         R.PricePoint(36000, "listing:8", "iPhone 13 good condition", "listing", "Mobiles"),
         R.PricePoint(30000, "listing:9", "iPhone 13 case", "listing", "Accessories")]
IP13 = {"title": "iPhone 13 128GB", "brand": "Apple", "category": "Mobiles", "condition": "good"}


def test_only_same_model_family_and_storage_match():
    spec = R.match_spec(IP13)
    kept = [p.source for p in LOOSE if R.is_match(p.title, spec, p.category)]
    assert kept == ["listing:7", "listing:8"]   # no iPad/OnePlus/iPhone 14/13 Pro/256GB/other category


def test_loose_comparables_do_not_skip_tavily():
    provider = FakeProvider({"used price": [web("Apple iPhone 13 128GB used", "₹37,500", f"https://u{i}.example")
                                            for i in range(3)]})
    est = R.research(IP13, provider=provider, comparables=comparables_stub(LOOSE))
    assert est.usage["web_skipped"] is None and est.usage["web_queries"] == 2
    assert est.usage["comparables_matched"] == 2 and est.usage["comparables_dropped"] == 7
    assert all("iPad" not in s["title"] and "14" not in s["title"] for s in est.sources)


def test_enough_true_matches_still_skip_the_web_on_first_try():
    pts = [R.PricePoint(37000 + i * 500, f"listing:{i}", "iPhone 13 128GB", "listing") for i in range(3)]
    provider = FakeProvider()
    est = R.research(IP13, provider=provider, comparables=comparables_stub(pts))
    assert est.usage["web_skipped"] == "enough_comparables" and not provider.calls


def test_retry_rephrases_the_query_and_always_tries_the_web():
    pts = [R.PricePoint(37000 + i * 500, f"listing:{i}", "iPhone 13 128GB", "listing") for i in range(3)]
    provider = FakeProvider()
    R.research(IP13, provider=provider, comparables=comparables_stub(pts), attempt=2)
    assert provider.calls and all(q not in R.build_queries(IP13, 1) for q in provider.calls)
    assert R.build_queries(IP13, 2) != R.build_queries(IP13, 3)


def test_web_pages_for_other_models_are_ignored():
    provider = FakeProvider({"used price": [web("iPhone 14 128GB used", "₹50,000", "https://a.example"),
                                            web("Samsung S23 price", "₹45,000", "https://b.example")]})
    est = R.research(IP13, provider=provider, comparables=comparables_stub([]))
    assert est.suggested is None and est.sources == []


def test_drafts_are_never_comparables():
    class Resp:
        def raise_for_status(self): pass
        def json(self): return [{"id": 1, "title": "iPhone 13", "price": 30000, "status": "draft"},
                                {"id": 2, "title": "iPhone 13", "price": 31000, "status": "published"},
                                {"id": 3, "title": "iPhone 13", "price": 32000}]
    pts = R.search_comparables("iPhone 13", "http://x", http=lambda *a, **k: Resp())
    assert [p.source for p in pts] == ["listing:2", "listing:3"]


def test_matches_without_storage_do_not_count_as_exact():
    """Orchestrator: only brand+model+storage matches decide whether Tavily is skipped."""
    pts = [R.PricePoint(37000 + i * 500, f"listing:{i}", "iPhone 13", "listing") for i in range(6)]
    provider = FakeProvider()
    est = R.research(IP13, provider=provider, comparables=comparables_stub(pts))
    assert est.usage["comparables_matched"] == 6 and est.usage["comparables_exact"] == 0
    assert est.usage["web_skipped"] is None and provider.calls



def test_proposal_cites_web_sources_even_with_many_listings():
    pts = [R.PricePoint(37000 + i * 200, f"listing:{i}", "iPhone 13 128GB", "listing") for i in range(2)]
    provider = FakeProvider({"used price": [web("Apple iPhone 13 128GB used", f"₹{37100 + i * 100}",
                                                f"https://w{i}.example") for i in range(4)]})
    est = R.research(IP13, provider=provider, comparables=comparables_stub(pts))
    kinds = [s["kind"] for s in est.sources]
    assert "web_used" in kinds and "listing" in kinds and len(est.sources) <= 5
    assert est.usage["web_skipped"] is None and est.usage["web_queries"] == 2


def test_web_skipped_reason_is_logged_in_usage():
    est = R.research(IP13, provider=R.NullSearch(), comparables=comparables_stub([]))
    assert est.usage["web_skipped"] == "no_provider"
