"""Help-path web-research agent (ADR 0003 §8.6). No network: Groq and Tavily are mocked."""
import os
import sys

import pytest
from langgraph.checkpoint.memory import InMemorySaver

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seller import research as R  # noqa: E402
from seller import web  # noqa: E402
from seller import workflow as W  # noqa: E402
from seller.agent import clarify as AC  # noqa: E402
from seller.agent import combine as AX  # noqa: E402
from seller.agent import extract as AE  # noqa: E402
from seller.agent import plan as AP  # noqa: E402
from seller.agent import understand as AU  # noqa: E402

# ----------------------------------------------------------------------------- understand: 10 free-text cases
CASES = [
    ("my bike honda 2 years old some scratch mumbai",
     {"category": "Vehicles", "brand": "Honda", "age_months": 24, "condition": "good",
      "defects": ["cosmetic scratches"], "city": "Mumbai"}),
    ("iphone 13 128gb 1 saal purana achha condition pune",
     {"category": "Mobiles", "brand": "Apple", "model": "iPhone 13", "storage": "128GB", "age_months": 12,
      "condition": "good", "city": "Pune"}),
    ("hnda activa 2021 model 15000 km chali hai delhi",
     {"category": "Vehicles", "brand": "Honda", "model": "Activa", "year": 2021, "km": 15000, "city": "Delhi"}),
    ("samsng galaxy s23 256 gb box bill ke saath like new bangalore",
     {"brand": "Samsung", "model": "Galaxy S23", "storage": "256GB", "condition": "like_new", "city": "Bangalore"}),
    ("dell inspiron 15 laptop 3 yrs old battery weak hyderabad",
     {"category": "Electronics", "brand": "Dell", "model": "Inspiron 15", "age_months": 36,
      "defects": ["battery wear"], "city": "Hyderabad"}),
    ("sofa 3 seater 2 saal purana ikea some scratches gurgaon",
     {"category": "Furniture", "brand": "Ikea", "variant": "3 seater", "age_months": 24, "condition": "good",
      "city": "Gurgaon"}),
    ("lenevo thinkpad e14 laptp 16gb ram 512gb ssd 18 months chennai",
     {"category": "Electronics", "brand": "Lenovo", "model": "ThinkPad E14", "storage": "512GB", "age_months": 18}),
    ("royal enfield classic 350 2019 25k km dents jaipur",
     {"category": "Vehicles", "brand": "Royal Enfield", "model": "Classic 350", "year": 2019, "km": 25000,
      "condition": "fair", "defects": ["dents"]}),
    ("redmi note 12 phone screen crack 8 mahine kolkata",
     {"category": "Mobiles", "model": "Redmi Note 12", "age_months": 8, "defects": ["cracked screen"], "city": "Kolkata"}),
    ("bilkul naya sealed oneplus 11 noida",
     {"category": "Mobiles", "brand": "OnePlus", "model": "OnePlus 11", "condition": "new", "city": "Noida"}),
]


@pytest.mark.parametrize("text,expected", CASES, ids=[c[0][:25] for c in CASES])
def test_understand_free_text_rules(text, expected):
    u, usage = AU.understand(text)
    for k, v in expected.items():
        assert u.get(k) == v, (k, u)
    assert usage["llm"] == "none"


def test_understand_never_guesses_missing_fields():
    u, _ = AU.understand("my bike honda 2 years old some scratch mumbai")
    assert "model" not in u and "km" not in u and "year" not in u


# Recorded Groq JSON-mode reply for the bike example (fixture; shape as returned by groq_json).
GROQ_BIKE = {"category": "Vehicles", "brand": "Honda", "model": None, "age_months": 24, "km": None,
             "condition": "good", "defects": ["minor scratches"], "city": "Mumbai", "confidence": {"brand": 0.95},
             "year": "two", "price": 50000}


def test_llm_output_is_cleaned_and_merged_with_rules():
    llm = lambda task, payload: (GROQ_BIKE, {"ms": 5})
    u, usage = AU.understand("my bike honda 2 years old some scratch mumbai", None, llm)
    assert usage["llm"] == "ok" and u["brand"] == "Honda" and u["age_months"] == 24
    assert "year" not in u and "price" not in u and "model" not in u     # junk/unknown keys dropped
    assert set(u["defects"]) >= {"minor scratches"}


def test_llm_failure_falls_back_to_rules():
    def boom(task, payload):
        raise TimeoutError
    u, usage = AU.understand("iphone 13 128gb pune", None, boom)
    assert u["model"] == "iPhone 13" and usage["llm"] == "fallback:TimeoutError"


def test_llm_cannot_override_literal_numbers():
    llm = lambda t, p: ({"brand": "Honda", "model": "Shine", "km": 5000, "age_months": 6}, {})
    u, _ = AU.understand("honda shine 18000 km 2 years old", None, llm)
    assert u["km"] == 18000 and u["age_months"] == 24 and u["model"] == "Shine"


# ----------------------------------------------------------------------------- clarify
def test_clarify_asks_only_missing_critical_max_two_and_never_repeats():
    u, _ = AU.understand("my bike honda 2 years old some scratch mumbai")
    assert AC.missing_critical(u) == ["model", "km"]
    q, choices = AC.question(["model", "km"], u)
    assert "Shine" in q and "km" in q and "Shine" in choices["model"]
    assert AC.missing_critical(u, ["model", "km"]) == []
    phone, _ = AU.understand("iphone 13 128gb pune")
    assert AC.missing_critical(phone) == []                     # model + storage already said


# ----------------------------------------------------------------------------- plan
SHINE = {"category": "Vehicles", "brand": "Honda", "model": "Shine", "age_months": 24, "km": 18000,
         "condition": "good", "defects": ["cosmetic scratches"], "city": "Mumbai"}


def test_plan_queries_specific_with_domains_then_broader_on_retry():
    q1, d1, _ = AP.plan(SHINE, 1)
    assert 2 <= len(q1) <= 4 and any("Mumbai" in q for q in q1) and any("new price" in q for q in q1)
    assert "bikedekho.com" in d1
    q2, d2, _ = AP.plan(SHINE, 2, [q1])
    assert d2 is None and not set(map(str.lower, q2)) & set(map(str.lower, q1))
    q3, _, _ = AP.plan(SHINE, 3, [q1, q2])
    assert not set(q3) & (set(q1) | set(q2))


def test_plan_llm_repeat_is_rejected():
    llm = lambda t, p: ({"queries": ["honda shine used price mumbai"], "new_price_query": "honda shine new price"}, {})
    q1, _, _ = AP.plan(SHINE, 1, None, llm)
    q2, _, _ = AP.plan(SHINE, 2, [q1], llm)
    assert q2 and not {q.lower() for q in q2} & {q.lower() for q in q1}


# ----------------------------------------------------------------------------- extract_prices
PAGES = [
    {"url": "https://www.olx.in/a", "title": "Honda Shine 2023 for sale",
     "content": "Used Honda Shine 2023, 15,000 km, single owner. Price ₹62,000. EMI ₹2,100/month."},
    {"url": "https://www.bikedekho.com/b", "title": "Honda Shine price",
     "content": "Honda Shine ex-showroom price ₹79,800. Used Honda Shine bikes from ₹55,000 to ₹65,000."},
    {"url": "https://www.droom.in/c", "title": "Honda Shine used",
     "content": "Second hand Honda Shine 2022 at ₹58,500 in Mumbai. Honda Shine 2021 at Rs 52,000."},
    {"url": "https://spam.example/d", "title": "Honda Shine deal", "content": "Honda Shine for ₹4,999 only!!!"},
]


def test_regex_extraction_new_price_excluded_and_outliers_removed():
    used, new, usage = AE.extract_prices(PAGES, SHINE)
    prices = sorted(p["price"] for p in used)
    assert 79800 in [p["price"] for p in new] and 79800 not in prices
    assert 2100 not in prices and 4999 not in prices          # EMI and spam outlier gone
    assert {62000, 58500}.issubset(prices) and usage["fallback_pages"] == 4


def test_llm_prices_must_appear_in_the_page_text():
    def llm(task, payload):
        return {"prices": [{"price": 62000, "kind": "used"}, {"price": 70000, "kind": "used"},
                           {"price": 79800, "kind": "new"}]}, {}
    used, new, _ = AE.extract_prices(PAGES[:2], SHINE, llm)
    assert 70000 not in [p["price"] for p in used]            # hallucinated: not on the page
    assert [p["price"] for p in used] == [62000] and new[0]["price"] == 79800


# ----------------------------------------------------------------------------- combine
def test_combine_range_reasons_and_sources():
    used, new, _ = AE.extract_prices(PAGES, SHINE)
    listings = AX.listing_points([R.PricePoint(60000, "listing:7", "Honda Shine 125", "listing", "Vehicles"),
                                  R.PricePoint(30000, "listing:8", "Honda Activa", "listing", "Vehicles")], SHINE)
    est = AX.combine(used, new, listings, SHINE)
    assert est["low"] <= est["suggested"] <= est["high"] and 40000 < est["suggested"] < 75000
    assert 3 <= len(est["reasons"]) <= 5
    assert any("scratches" in r for r in est["reasons"]) and any("18,000 km" in r for r in est["reasons"])
    assert any(s["url"].startswith("https://") for s in est["sources"])
    assert "listing:8" not in [s["url"] for s in est["sources"]]   # Activa is not an exact match


def test_combine_thin_data_says_exactly_what_is_missing():
    est = AX.combine([], [], [], {**SHINE, "year": 2023})
    assert est["suggested"] is None and "Honda Shine (2023)" in est["missing"][0]
    est = AX.combine([], [{"price": 79800, "kind": "new", "url": "https://x", "title": "new"}], [], SHINE)
    # P0 2026-12-29: a new-price reference alone is not enough to suggest a price
    assert est["suggested"] is None and est["confidence"] == "low" and any("exact model" in m for m in est["missing"])


# ----------------------------------------------------------------------------- graph end to end
class FakeFetch:
    def __init__(self, pages=PAGES, missing=None):
        self.calls, self.pages, self.missing = [], pages, missing or []

    def __call__(self, queries, domains=None):
        self.calls.append((list(queries), domains))
        return web.WebPages([dict(p) for p in self.pages], list(self.missing),
                            {"tavily_credits": 2 * len(queries), "timings_ms": {"web_research": 1}})


def graph(fetch=None):
    agent = W.Agent(llm_json=None, fetch=fetch or FakeFetch(), comparables=lambda q: [])
    return W.build_graph(InMemorySaver(), agent=agent)


def step(g, d, ev):
    return W.run_step(g, d, ev)


def to_proposal(g, d, fetch):
    step(g, d, {"type": "hello"})
    r = step(g, d, {"type": "choose", "path": "help"})
    assert r["state"]["node"] == "understand" and r["ui"]["type"] == "free_text"
    r = step(g, d, {"type": "answer", "text": "my bike honda 2 years old some scratch mumbai"})
    assert r["state"]["node"] == "clarify" and r["ui"] == {"type": "clarify", "fields": ["model", "km"],
                                                           "choices": r["ui"]["choices"], "ack": r["ui"]["ack"]}
    assert r["ui"]["ack"].startswith("Got it: ") and "Mumbai" in r["ui"]["ack"]
    assert r["understood"]["city"] == "Mumbai" and "free_text" not in r["state"]
    r = step(g, d, {"type": "answer", "text": "Shine, around 18000 km"})
    assert r["understood"]["model"] == "Shine" and r["understood"]["km"] == 18000
    assert r["state"]["node"] == "confirm_details" and r["ui"]["type"] == "details_summary"   # §10.5
    r = step(g, d, {"type": "confirm_details"})
    assert r["state"]["node"] == "research" and "reserve_research_attempt" in r["actions"]
    return step(g, d, {"type": "research"})


def test_bike_example_end_to_end_with_web_sources_and_timings():
    fetch = FakeFetch()
    g = graph(fetch)
    r = to_proposal(g, 1, fetch)
    assert r["state"]["node"] == "decide" and r["ui"]["type"] == "price_proposal"
    p = r["proposal"]
    assert p["suggested"] and p["reasons"] and any(s["url"].startswith("https://") for s in p["sources"])
    usage = r["usage"]["research"]
    assert {"understand", "plan_queries", "web_research", "extract_prices", "combine", "total"} <= set(usage["timings_ms"])
    assert usage["tavily_credits"] > 0 and "pages" not in r["state"]
    assert r["state"]["fields"]["title"] == "Honda Shine" and r["state"]["fields"]["location"] == "Mumbai"
    assert fetch.calls[0][1] and "bikedekho.com" in fetch.calls[0][1]


def test_clarify_not_asked_when_everything_critical_was_said():
    g = graph()
    step(g, 2, {"type": "hello"})
    step(g, 2, {"type": "choose", "path": "help"})
    r = step(g, 2, {"type": "answer", "text": "honda shine 2023 18000 km good condition pune"})
    assert r["state"]["node"] == "confirm_details"                   # summary card before research (§10.5)


def test_retry_researches_with_new_queries():
    fetch = FakeFetch()
    g = graph(fetch)
    to_proposal(g, 3, fetch)
    r = step(g, 3, {"type": "retry"})
    assert r["state"]["node"] == "research"
    step(g, 3, {"type": "research"})
    first, second = fetch.calls[0][0], fetch.calls[1][0]
    assert not {q.lower() for q in first} & {q.lower() for q in second} and fetch.calls[1][1] is None


def test_budget_exhausted_explains_instead_of_crashing():
    fetch = FakeFetch(pages=[], missing=[web.BUDGET_EXHAUSTED])
    g = graph(fetch)
    r = to_proposal(g, 4, fetch)
    assert r["proposal"]["suggested"] is None and web.BUDGET_EXHAUSTED in r["proposal"]["missing"]
    assert "approve" not in r["proposal"]["options"] and "retry" in r["proposal"]["options"]


def test_edit_understood_at_decide_reresearches_only_for_critical_change():
    fetch = FakeFetch()
    g = graph(fetch)
    to_proposal(g, 5, fetch)
    r = step(g, 5, {"type": "edit_understood", "fields": {"accessories": ["helmet"]}})
    assert r["state"]["node"] == "decide" and r["understood"]["accessories"] == ["helmet"]
    r = step(g, 5, {"type": "edit_understood", "fields": {"model": "Unicorn"}})
    assert r["state"]["node"] == "research" and r["understood"]["model"] == "Unicorn"


def test_edit_understood_at_clarify():
    g = graph()
    step(g, 6, {"type": "hello"})
    step(g, 6, {"type": "choose", "path": "help"})
    step(g, 6, {"type": "answer", "text": "my bike honda 2 years old mumbai"})
    r = step(g, 6, {"type": "edit_understood", "fields": {"model": "SP 125", "km": 9000}})
    assert r["understood"]["model"] == "SP 125" and r["state"]["node"] == "clarify"
    assert r["ui"]["fields"] == ["condition"]


def test_unreadable_text_twice_falls_back_to_questions():
    g = graph()
    step(g, 7, {"type": "hello"})
    step(g, 7, {"type": "choose", "path": "help"})
    r = step(g, 7, {"type": "answer", "text": "hello there"})
    assert r["state"]["node"] == "understand"
    r = step(g, 7, {"type": "answer", "text": "asdf"})
    assert r["state"]["node"] == "collect_details"


def test_approve_carries_understood_into_ad_facts():
    fetch = FakeFetch()
    g = graph(fetch)
    to_proposal(g, 8, fetch)
    r = step(g, 8, {"type": "approve"})
    f = r["state"]["fields"]
    assert f["price_source"] == "ai_suggested" and f["km"] == 18000 and f["defects"] == ["cosmetic scratches"]
    from seller import ad_writer
    facts = ad_writer.ad_facts(f)
    assert facts["km"] == 18000 and facts["model"] == "Shine"


def test_llm_empty_result_falls_back_to_regex():
    used, _, usage = AE.extract_prices(PAGES[:1], SHINE, lambda t, p: ({"prices": []}, {}))
    assert [p["price"] for p in used] == [62000] and usage == {**usage, "llm_pages": 0, "fallback_pages": 1}


def test_usage_dropped_when_it_is_just_the_item_type():
    llm = lambda t, p: ({"brand": "Honda", "usage": "bike"}, {})
    assert "usage" not in AU.understand("honda bike", None, llm)[0]
    llm = lambda t, p: ({"brand": "Honda", "usage": "daily office commute"}, {})
    assert AU.understand("honda bike daily office", None, llm)[0]["usage"] == "daily office commute"



# ------------------------------------------------------------------ P0 2026-12-29: car priced with no model
CODESPACES_PAGES = [
    {"url": "https://www.olx.in/cars_c84", "title": "289155 Used Cars in India - OLX", "content": "Rs 4,62,500 ..."},
    {"url": "https://www.cardekho.com/used-cars+in+india", "title": "Used Cars With Search Options | CarDekho",
     "content": "₹1.36 Lakh ₹7.12 Lakh"},
    {"url": "https://www.carwale.com/", "title": "CarWale - New Cars, Used Cars", "content": "₹5 Lakh"},
    {"url": "https://www.cardekho.com/used-maruti-swift-2018-cars-delhi", "title": "Used Maruti Swift 2018 Delhi",
     "content": "Maruti Swift VXI 2018, 45,000 km, ₹4.6 Lakh"},
]


def test_index_and_home_pages_are_dropped():
    u = {"category": "Vehicles", "brand": "Maruti", "model": "Swift"}
    kept = AE.comparable_pages(CODESPACES_PAGES, u)
    assert [p["url"] for p in kept] == ["https://www.cardekho.com/used-maruti-swift-2018-cars-delhi"]


def test_no_model_keeps_no_page():
    assert AE.comparable_pages(CODESPACES_PAGES, {"category": "Vehicles"}) == []


def test_fewer_than_three_comparables_gives_no_suggested_price():
    u = {"category": "Vehicles", "brand": "Maruti", "model": "Swift", "year": 2018}
    used = [{"price": 460000, "kind": "used", "url": "https://a.in/1", "title": "Maruti Swift 2018"},
            {"price": 480000, "kind": "used", "url": "https://b.in/2", "title": "Maruti Swift 2018"}]
    est = AX.combine(used, [], [], u)
    assert est["suggested"] is None and any("exact model" in m for m in est["missing"])


def test_low_confidence_wide_range_gives_no_suggested_price():
    u = {"category": "Vehicles", "brand": "Maruti", "model": "Swift", "year": 2018}
    used = [{"price": p, "kind": "used", "url": f"https://s{i}.in/x", "title": "Maruti Swift"}
            for i, p in enumerate([136000, 250000, 462500, 600000, 712000])]
    est = AX.combine(used, [], [], u)
    assert est["confidence"] == "low" and est["suggested"] is None and any("vary too much" in m for m in est["missing"])
