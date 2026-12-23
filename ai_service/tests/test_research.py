"""Research node tests (#106). All search is mocked: no network."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seller import research as R  # noqa: E402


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
        web("New", "₹50,000", f"https://n{i}.example") for i in range(3)]}), comparables=comparables_stub([]))
    assert est.suggested == 32500  # 50000 x 0.65


def test_too_little_data_returns_no_number_and_asks_for_details():
    est = R.research({"title": "Mystery gadget"}, provider=FakeProvider(), comparables=comparables_stub([]))
    assert est.suggested is None and est.confidence == "none"
    assert {"brand", "variant", "condition"} <= set(est.missing)


def test_failing_provider_degrades_to_comparables_only():
    pts = LISTINGS + [R.PricePoint(38000, "listing:7", "iPhone 13", "listing")]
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
    ({"BRAVE_API_KEY": "k"}, "brave"),
    ({"SEARCH_PROVIDER": "google", "GOOGLE_API_KEY": "k", "GOOGLE_CSE_ID": "c"}, "google"),
    ({"SEARCH_PROVIDER": "google"}, "none"),
    ({"SEARCH_PROVIDER": "none", "BRAVE_API_KEY": "k"}, "none"),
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


def test_brave_request_and_parsing():
    class Session:
        def get(self, url, params, headers, timeout):
            self.args = (url, params, headers, timeout)
            return FakeResp({"web": {"results": [{"title": "T", "url": "u", "description": "₹1,000",
                                                  "extra_snippets": ["more"]}]}})
    s = Session()
    out = R.BraveSearch("secret", session=s).search("iphone", timeout=2)
    assert out[0].url == "u" and "more" in out[0].snippet
    assert s.args[2]["X-Subscription-Token"] == "secret" and s.args[1]["country"] == "IN" and s.args[3] == 2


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
