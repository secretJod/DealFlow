"""Seller Assistant graph tests (#107). Research and LLM are mocked."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seller import graph as G  # noqa: E402

EST = {"suggested": 38000, "low": 35000, "high": 41000, "n": 4, "confidence": "medium",
       "sources": [{"title": "Used iPhone 13", "source": "listing:50", "price": 38000, "kind": "listing"}],
       "missing": ["accessories"], "usage": {"web_queries": 0}}
NO_DATA = {"suggested": None, "low": None, "high": None, "n": 0, "confidence": "none", "sources": [],
           "missing": ["brand", "variant"], "usage": {}}


class Researcher:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def __call__(self, details):
        self.calls.append(details)
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


def run(events, research=None, llm=None, state=None):
    research = research or Researcher(EST)
    res = None
    for ev in events:
        res = G.step(state, ev, research_fn=research, llm=llm)
        state = res.state
    return res


def answer(text):
    return {"type": "answer", "text": text}


SELF_FLOW = [{"type": "choose", "path": "self"}, answer("iPhone 13 128GB"), answer("mobiles"), answer("like new"),
             answer("₹40k"), answer("Jaipur"), answer("skip"), {"type": "photos_saved", "count": 2},
             {"type": "contact_saved", "phone": True, "whatsapp": False}]

HELP_START = [{"type": "choose", "path": "help"}, answer("iPhone 13 128GB"), answer("Mobiles"), answer("good")]


def test_start_offers_two_paths():
    res = G.step(None, {"type": "hello"})
    assert res.state["node"] == "choose_path" and res.ui["options"] == ["self", "help"]


def test_self_path_asks_one_field_at_a_time_then_previews():
    seen = []
    state = None
    for ev in SELF_FLOW:
        res = G.step(state, ev)
        state = res.state
        seen.append(res.state["pending_field"])
    assert seen[:7] == ["title", "category", "condition", "price", "location", "description", "photos"]
    assert res.state["node"] == "preview" and res.ui["type"] == "preview"
    card = res.ui["card"]
    assert card["price"] == 40000 and card["condition"] == "like_new" and card["price_source"] == "self"
    assert "publish" in res.ui["options"] and res.actions == []  # AI never publishes


def test_invalid_answers_are_reasked_with_reason():
    res = run([{"type": "choose", "path": "self"}, answer("iPhone 13"), answer("Mobiles"), answer("shiny")])
    assert res.state["pending_field"] == "condition" and "new, like new" in res.reply
    res = G.step(res.state, answer("like-new"))
    res = G.step(res.state, answer("free please"))
    assert res.state["pending_field"] == "price" and "number" in res.reply


def test_phone_number_typed_in_chat_is_refused_and_not_stored():
    res = run([{"type": "choose", "path": "self"}, answer("call me 98765 43210")])
    assert res.state["fields"] == {} and "contact form" in res.reply


def test_help_path_reserves_attempt_before_research():
    research = Researcher(EST)
    res = run(HELP_START, research=research)
    assert res.state["node"] == "research" and res.actions == ["reserve_research_attempt"]
    assert research.calls == []  # nothing runs until Django confirms the attempt


def test_approve_prefills_price_and_continues_to_preview():
    res = run(HELP_START + [{"type": "run_research"}])
    assert res.ui["type"] == "proposal" and res.ui["suggested"] == 38000 and res.ui["attempts_left"] == 2
    assert "₹38,000" in res.reply
    res = G.step(res.state, {"type": "approve"})
    assert res.state["fields"]["price"] == 38000 and res.state["fields"]["price_source"] == "ai_suggested"
    for ev in [answer("Jaipur"), answer("skip"), {"type": "photos_saved", "count": 1},
               {"type": "contact_saved", "whatsapp": True}]:
        res = G.step(res.state, ev)
    assert res.state["node"] == "preview" and res.ui["card"]["price"] == 38000


def test_reject_own_switches_to_self_path_and_asks_price():
    res = run(HELP_START + [{"type": "run_research"}, {"type": "reject", "choice": "own"}])
    assert res.state["path"] == "self" and res.state["pending_field"] == "price"


def test_retry_asks_for_missing_details_then_researches_again():
    research = Researcher(EST)
    res = run(HELP_START + [{"type": "run_research"}, {"type": "reject", "choice": "retry"}], research=research)
    assert res.state["pending_field"] == "details" and "box/accessories" in res.reply
    res = G.step(res.state, answer("box and bill included"), research_fn=research)
    assert res.actions == ["reserve_research_attempt"]
    res = G.step(res.state, {"type": "run_research"}, research_fn=research)
    assert "box and bill included" in research.calls[-1]["description"]
    assert res.state["research_attempts"] == 2


def test_three_attempts_then_only_own_price():
    research = Researcher(EST)
    events = HELP_START + [{"type": "run_research"}]
    for _ in range(2):
        events += [{"type": "reject", "choice": "retry", "text": "more info"}, {"type": "run_research"}]
    res = run(events, research=research)
    assert res.state["research_attempts"] == 3 and "retry" not in res.ui["options"]
    res = G.step(res.state, {"type": "reject", "choice": "retry", "text": "again"}, research_fn=research)
    assert res.ui["options"] == ["own"] and len(research.calls) == 3
    res = G.step(res.state, {"type": "approve"})  # approving the last estimate is still allowed
    assert res.state["fields"]["price"] == 38000


def test_django_cap_event_forces_exhausted():
    res = run(HELP_START + [{"type": "research_exhausted"}])
    assert res.state["research_attempts"] == 3 and res.ui["options"] == ["own"]


def test_no_data_estimate_never_offers_approve_or_a_number():
    res = run(HELP_START + [{"type": "run_research"}], research=Researcher(NO_DATA))
    assert "approve" not in res.ui["options"] and "₹" not in res.reply
    assert "brand" in res.reply
    res = G.step(res.state, {"type": "approve"})
    assert "price" not in res.state["fields"]


def test_llm_proposal_used_when_grounded():
    def llm(est, item):
        return "**Suggested price: ₹38,000**\nRange ₹35,000 – ₹41,000. Based on DealFlow listings.", {"prompt_tokens": 10}
    res = run(HELP_START + [{"type": "run_research"}], llm=llm)
    assert res.reply.startswith("**Suggested price: ₹38,000**") and res.usage["llm"] == "ok"
    assert res.usage["prompt_tokens"] == 10


def test_llm_inventing_a_price_falls_back_to_template():
    def llm(est, item):
        return "**Suggested price: ₹38,000** but you could get ₹55,000!", {}
    res = run(HELP_START + [{"type": "run_research"}], llm=llm)
    assert "₹55,000" not in res.reply and res.usage["llm"] == "fallback:ungrounded"
    assert "₹38,000" in res.reply and "listing:50" in res.reply


def test_llm_error_falls_back_to_template():
    def llm(est, item):
        raise TimeoutError
    res = run(HELP_START + [{"type": "run_research"}], llm=llm)
    assert res.usage["llm"] == "fallback:TimeoutError" and "₹38,000" in res.reply


def test_research_never_receives_contact_fields():
    research = Researcher(EST)
    state = run(HELP_START, research=research).state
    state["fields"]["phone"] = "+919876543210"  # even if Django mistakenly stored it
    G.step(state, {"type": "run_research"}, research_fn=research)
    assert "phone" not in research.calls[0]


def test_preview_edit_returns_to_field_then_preview():
    res = run(SELF_FLOW)
    res = G.step(res.state, {"type": "edit", "field": "price"})
    assert res.state["pending_field"] == "price"
    res = G.step(res.state, answer("35000"))
    assert res.state["node"] == "preview" and res.ui["card"]["price"] == 35000


def test_step_does_not_mutate_input_state():
    res = run(HELP_START)
    snapshot = repr(res.state)
    G.step(res.state, {"type": "run_research"}, research_fn=Researcher(EST))
    assert repr(res.state) == snapshot


@pytest.mark.parametrize("n,s", [(500, "₹500"), (38000, "₹38,000"), (123456, "₹1,23,456"), (12345678, "₹1,23,45,678")])
def test_format_inr(n, s):
    assert G.format_inr(n) == s


@pytest.mark.parametrize("text,value", [("25000", 25000), ("₹25,000", 25000), ("25k", 25000), ("1.5 lakh", 150000)])
def test_parse_price(text, value):
    assert G.parse_price(text) == (value, None)


# --------------------------------------------------------------------------- HTTP
@pytest.fixture
def client(monkeypatch):
    from flask import Flask
    from seller import api
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("INTERNAL_API_TOKEN", "t")
    app = Flask(__name__)
    app.register_blueprint(api.bp)
    return app.test_client()


def test_http_step_requires_internal_token(client):
    r = client.post("/v2/seller/step", json={"event": {"type": "hello"}})
    assert r.status_code == 401 and r.get_json()["error"]["code"] == "unauthorized"


def test_http_step_roundtrip_and_privacy_guard(client):
    h = {"Authorization": "Bearer t", "X-Request-ID": "rid1"}
    r = client.post("/v2/seller/step", json={"state": None, "event": {"type": "choose", "path": "self"}}, headers=h)
    body = r.get_json()
    assert r.status_code == 200 and body["state"]["pending_field"] == "title" and body["request_id"] == "rid1"
    state = body["state"]
    state["fields"]["phone"] = "+919876543210"
    r = client.post("/v2/seller/step", json={"state": state, "event": answer("iPhone 13")}, headers=h)
    assert "phone" not in r.get_json()["state"]["fields"] and "total_ms" in r.get_json()["usage"]


def test_http_step_validates_input(client):
    h = {"Authorization": "Bearer t"}
    assert client.post("/v2/seller/step", json={}, headers=h).status_code == 400
    assert client.post("/v2/seller/step", json={"state": {"version": 99}, "event": {"type": "x"}},
                       headers=h).status_code == 400


def test_http_accepts_django_proxy_shape(client):
    h = {"Authorization": "Bearer t"}
    body = client.post("/v2/seller/step", json={"state": None, "event": {"type": "choose", "path": "help"}}, headers=h).get_json()
    state = body["state"]
    for text in ("iPhone 13 128GB", "Mobiles", "good"):
        body = client.post("/v2/seller/step", json={"state": body["state"], "event": answer(text)}, headers=h).get_json()
    assert body["event"] == {"type": "research"}
    st = body["state"]
    st["fields"].update(has_phone=True, has_photo=True)
    from seller import graph
    import seller.research as r
    orig = graph.research_mod.research
    graph.research_mod.research = lambda d: EST
    try:
        body = client.post("/v2/seller/step", json={"user_id": 1, "draft_id": 9, "state": st,
                                                    "event": {"type": "research"}}, headers=h).get_json()
    finally:
        graph.research_mod.research = orig
    assert body["proposal"]["suggested"] == 38000
    assert body["state"]["has_phone"] is True and body["state"]["photos"] == 1
    assert "has_phone" not in body["state"]["fields"]
