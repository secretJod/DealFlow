"""ADR 0005 §3–§4: kb_lookup routing, research_path, sources, write-back, /internal/market/ingest."""
import datetime

from langgraph.checkpoint.memory import InMemorySaver

from seller import market as MK
from seller import web
from seller import workflow as W
from tests.test_agent import FakeFetch, step

TODAY = datetime.date.today().isoformat()


def kb_row(i, city="Mumbai", source="olx.in", year=2024, price=60000, **kw):
    return {"url": f"https://{source}/item/{i}", "title": f"Honda Shine {year}", "price": price + i * 500,
            "price_type": "used_asking", "source_name": source, "observed_at": TODAY, "city": city,
            "year": year, "km": 15000, "condition": "good", "age_known": True, **kw}


GOOD_KB = [kb_row(0), kb_row(1), kb_row(2, source="bikedekho.com"), kb_row(3, city="Pune"),
           kb_row(4, source="bikewale.com", city="Delhi")]


class KB:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def __call__(self, u):
        self.calls.append(dict(u))
        return [dict(r) for r in self.rows]


class Store:
    def __init__(self):
        self.batches = []

    def __call__(self, rows):
        self.batches.append(rows)


def graph(kb, fetch=None, store=None):
    agent = W.Agent(llm_json=None, fetch=fetch or FakeFetch(), comparables=lambda q: [], kb=kb, store=store)
    return W.build_graph(InMemorySaver(), agent=agent)


def proposal(g, d):
    step(g, d, {"type": "hello"})
    step(g, d, {"type": "choose", "path": "help"})
    r = step(g, d, {"type": "answer", "text": "Honda Shine 2024, 15000 km, good condition, Mumbai"})
    assert r["state"]["node"] == "confirm_details", r["ui"]
    r = step(g, d, {"type": "confirm_details"})
    assert r["state"]["node"] == "research"
    return step(g, d, {"type": "research"})


def test_enough_rule():
    used, _ = MK.to_points(GOOD_KB)
    u = {"city": "Mumbai"}
    assert MK.enough(used, u)
    assert not MK.enough(used[:4], u)                                   # < 5 rows
    assert not MK.enough([{**p, "source_name": "olx.in"} for p in used], u)   # one source
    assert not MK.enough(used, {"city": "Chennai"})                     # < 2 local
    assert not MK.enough([{**p, "age_known": False} for p in used], u)  # age unknown doesn't count
    assert MK.enough(used, {})                                          # city unknown: no locality rule


def test_kb_hit_skips_web_and_reports_kb_path():
    kb, fetch, store = KB(GOOD_KB), FakeFetch(), Store()
    r = proposal(graph(kb, fetch, store), 1)
    p = r["proposal"]
    assert p["research_path"] == "kb" and p["suggested"] and not fetch.calls and not store.batches
    assert kb.calls[0]["brand"] == "Honda" and kb.calls[0]["model"] == "Shine"
    s = p["sources"][0]
    assert s["kind"] == "market_used" and s["observed_at"] == TODAY and s["source_name"] in ("olx.in", "bikedekho.com", "bikewale.com")
    assert any("our market data" in x for x in p["reasons"])
    usage = r["usage"]["research"]
    assert "kb_lookup" in usage["timings_ms"] and usage["tavily_credits"] == 0 and usage["research_path"] == "kb"


def test_thin_kb_goes_to_web_mixed_and_writes_back():
    kb, fetch, store = KB(GOOD_KB[:2]), FakeFetch(), Store()
    r = proposal(graph(kb, fetch, store), 2)
    p = r["proposal"]
    assert fetch.calls and p["research_path"] == "mixed"
    kinds = {s["kind"] for s in p["sources"]}
    assert kinds & {"web_used", "web_new"}
    assert all({"url", "title", "price", "kind", "source_name", "observed_at"} <= set(s) for s in p["sources"])
    rows = store.batches[0]
    assert rows and all(r["source_url"].startswith("http") and r["brand"] == "Honda" for r in rows)
    assert not any(k in rows[0] for k in ("seller", "phone", "email", "name"))


def test_empty_kb_is_web_path():
    r = proposal(graph(KB([]), FakeFetch(), Store()), 3)
    assert r["proposal"]["research_path"] == "web"


def test_retry_always_goes_to_web():
    kb, fetch = KB(GOOD_KB), FakeFetch()
    g = graph(kb, fetch)
    proposal(g, 4)
    assert not fetch.calls
    step(g, 4, {"type": "retry"})
    r = step(g, 4, {"type": "research"})
    assert fetch.calls and len(kb.calls) == 1 and r["proposal"]["research_path"] in ("web", "mixed")


def test_web_failure_falls_back_to_kb_with_low_confidence():
    kb = KB(GOOD_KB[:3])
    fetch = FakeFetch(pages=[], missing=[web.BUDGET_EXHAUSTED])
    r = proposal(graph(kb, fetch), 5)
    p = r["proposal"]
    assert p["research_path"] == "kb" and p["suggested"] and p["confidence"] == "low"


def test_kb_disabled_or_failing_never_crashes():
    def boom(u):
        raise RuntimeError("db down")
    r = proposal(graph(boom), 6)
    assert r["proposal"]["research_path"] == "web"


def test_lookup_client_handles_errors():
    class Resp:
        def raise_for_status(self):
            raise RuntimeError("500")
    assert MK.lookup({"brand": "Honda", "model": "Shine"}, http=lambda *a, **k: Resp()) == []
    assert MK.lookup({"brand": "Honda"}) == []


# ----------------------------------------------------------------------------- ingest endpoint
def test_ingest_endpoint(monkeypatch):
    from seller import market_ingest as MI
    from tests.test_agent import PAGES
    monkeypatch.setenv("INTERNAL_API_TOKEN", "tok")
    fetch = FakeFetch()
    monkeypatch.setattr(MI.web, "fetch_pages", fetch)
    from flask import Flask
    app = Flask(__name__)
    app.register_blueprint(MI.bp)
    c = app.test_client()
    assert c.post("/internal/market/ingest", json={}).status_code == 401
    h = {"Authorization": "Bearer tok"}
    assert c.post("/internal/market/ingest", json={"category": "Vehicles"}, headers=h).status_code == 400
    r = c.post("/internal/market/ingest", headers=h, json={"category": "Vehicles", "max_credits": 6,
                                                         "models": [{"brand": "Honda", "model": "Shine"}]}).get_json()
    assert r["rows"] and r["usage"]["tavily_credits"] == 4 and len(fetch.calls[0][0]) == 2   # 6 credits -> 2 queries
    assert all(x["source_url"].startswith("http") for x in r["rows"])
    assert PAGES  # fixture pages produced the rows
