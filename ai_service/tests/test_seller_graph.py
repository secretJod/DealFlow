"""Seller Assistant LangGraph tests (#107). Research (Tavily + comparables) and the LLM are mocked.

Set SELLER_TEST_PG_URL=postgresql://... to also run the Postgres-checkpointer restart test.
"""
import itertools
import os
import sys

import pytest
from langgraph.checkpoint.memory import InMemorySaver

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seller import tools as T  # noqa: E402
from seller import workflow as W  # noqa: E402

EST = {"suggested": 38000, "low": 35000, "high": 41000, "n": 4, "confidence": "medium",
       "sources": [{"title": "Used iPhone 13", "source": "listing:50", "price": 38000, "kind": "listing"}],
       "missing": ["accessories"], "usage": {"web_queries": 0}}
NO_DATA = {"suggested": None, "low": None, "high": None, "n": 0, "confidence": "none", "sources": [],
           "missing": ["brand", "variant"], "usage": {}}
_ids = itertools.count(1)


class Researcher:
    """Each attempt finds one extra source (like a re-phrased web query) unless vary=False."""

    def __init__(self, result=EST, vary=True):
        self.result, self.calls, self.attempts, self.vary = result, [], [], vary

    def __call__(self, details, attempt=1):
        self.calls.append(details)
        self.attempts.append(attempt)
        if not self.vary or not isinstance(self.result, dict):
            return self.result
        return {**self.result, "sources": list(self.result.get("sources", [])) +
                [{"title": f"page {attempt}", "source": f"https://r{attempt}.example", "price": 1, "kind": "web_used"}]}


class Seller:
    """Drives one draft thread the way Django does."""

    def __init__(self, research=None, llm=None, saver=None, draft_id=None):
        self.research = research or Researcher()
        self.saver = saver or InMemorySaver()
        self.graph = W.build_graph(self.saver, research_fn=self.research, llm=llm)
        self.draft_id = draft_id or next(_ids)

    def send(self, event, flags=None):
        self.last = W.run_step(self.graph, self.draft_id, event, flags)
        return self.last

    def run(self, *events):
        for ev in events:
            self.send(ev)
        return self.last

    @property
    def state(self):
        return self.graph.get_state(W.thread_config(self.draft_id)).values


def answer(text):
    return {"type": "answer", "text": text}


SELF_FLOW = [{"type": "choose", "path": "self"}, answer("iPhone 13 128GB"), answer("mobiles"), answer("like new"),
             answer("₹40k"), answer("Jaipur"), answer("skip"), {"type": "photos_saved", "count": 2},
             {"type": "contact_saved", "phone": True, "whatsapp": False}]
HELP_START = [{"type": "choose", "path": "help"}, answer("iPhone 13 128GB"), answer("Mobiles"), answer("good"),
              answer("128GB"), answer("8 months")]
FINISH = [answer("Jaipur"), answer("skip"), {"type": "photos_saved", "count": 1}, {"type": "contact_saved", "whatsapp": True}]


# --------------------------------------------------------------------------- structure
def test_graph_has_the_client_specified_nodes():
    nodes = set(W.build_graph(InMemorySaver(), research_fn=Researcher()).get_graph().nodes)
    assert {"choose_path", "collect_details", "research", "propose", "decide", "ad_builder", "preview",
            "publish"} <= nodes


def test_mermaid_diagram_renders():
    m = W.build_graph(InMemorySaver(), research_fn=Researcher()).get_graph().draw_mermaid()
    assert "choose_path" in m and "publish" in m


# --------------------------------------------------------------------------- interrupts / self path
def test_new_thread_interrupts_at_choose_path():
    s = Seller()
    res = s.send({"type": "hello"})
    assert res["state"]["node"] == "choose_path" and res["ui"]["options"] == ["self", "help"]


def test_self_path_one_question_per_interrupt_then_preview():
    s = Seller()
    asked = [s.send(ev)["state"].get("pending_field") for ev in SELF_FLOW]
    assert asked[:7] == ["title", "category", "condition", "price", "location", "description", "photos"]
    res = s.last
    assert res["state"]["node"] == "preview" and res["card"]["price"] == 40000
    assert res["card"]["condition"] == "like_new" and res["card"]["price_source"] == "self"
    assert "publish_draft" not in res["actions"]


def test_invalid_answer_is_reasked_with_reason():
    s = Seller()
    res = s.run({"type": "choose", "path": "self"}, answer("iPhone 13"), answer("Mobiles"), answer("shiny"))
    assert res["state"]["pending_field"] == "condition" and "new, like new" in res["reply"]


def test_phone_number_typed_in_chat_is_refused():
    s = Seller()
    res = s.run({"type": "choose", "path": "self"}, answer("call me 98765 43210"))
    assert s.state["fields"] == {} and "contact form" in res["reply"]


# --------------------------------------------------------------------------- publish gate
def test_publish_only_on_explicit_resume():
    s = Seller()
    s.run(*SELF_FLOW)
    for ev in ({"type": "approve"}, {"type": "answer", "text": "publish"}, {"type": "hello"}):
        res = s.send(ev)
        assert res["state"]["node"] == "preview" and "publish_draft" not in res["actions"]
        assert not s.state.get("published")
    res = s.send({"type": "publish"})
    assert res["actions"] == ["publish_draft"] and s.state["published"] is True
    # Thread is finished: further events don't republish or crash.
    again = s.send({"type": "publish"})
    assert again["actions"] == ["publish_draft"] and again["state"]["node"] == "published"


def test_preview_edit_loops_back_through_collect_and_ad_builder():
    s = Seller()
    s.run(*SELF_FLOW)
    res = s.send({"type": "edit", "field": "price"})
    assert res["state"]["pending_field"] == "price"
    res = s.send(answer("35000"))
    assert res["state"]["node"] == "preview" and res["card"]["price"] == 35000


# --------------------------------------------------------------------------- help path edges
def test_research_waits_for_django_reservation():
    s = Seller()
    res = s.run(*HELP_START)
    assert res["state"]["node"] == "research" and res["actions"] == ["reserve_research_attempt"]
    assert res["event"] == {"type": "research"} and s.research.calls == []


def test_edge_approve_prefills_price_then_preview_then_publish():
    s = Seller()
    res = s.run(*HELP_START, {"type": "research"})
    assert res["state"]["node"] == "decide" and res["proposal"]["suggested"] == 38000
    assert res["proposal"]["attempts_left"] == 2 and "₹38,000" in res["reply"]
    res = s.send({"type": "approve"})
    assert s.state["fields"]["price"] == 38000 and s.state["fields"]["price_source"] == "ai_suggested"
    res = s.run(*FINISH)
    assert res["state"]["node"] == "preview" and res["card"]["price"] == 38000
    assert s.send({"type": "publish"})["actions"] == ["publish_draft"]


def test_edge_reject_goes_to_self_price():
    s = Seller()
    res = s.run(*HELP_START, {"type": "research"}, {"type": "reject", "choice": "own"})
    assert s.state["path"] == "self" and res["state"]["pending_field"] == "price"


def test_edge_retry_asks_missing_details_then_researches_again():
    s = Seller(research=Researcher(result={**EST, "missing": ["brand", "accessories"]}))
    res = s.run(*HELP_START, {"type": "research"}, {"type": "reject", "choice": "retry"})
    assert res["state"]["node"] == "collect_details" and "box/accessories" in res["reply"]
    res = s.send(answer("box and bill included"))
    assert res["actions"] == ["reserve_research_attempt"]
    s.send({"type": "research"})
    assert "box and bill included" in s.research.calls[-1]["description"]
    assert s.state["research_attempts"] == 2


def test_edge_retry_three_times_then_blocked_and_self_price():
    s = Seller()
    s.run(*HELP_START, {"type": "research"})
    for _ in range(2):
        s.run({"type": "reject", "choice": "retry", "text": "more info"}, {"type": "research"})
    res = s.last
    assert s.state["research_attempts"] == 3 and "retry" not in res["proposal"]["options"]
    res = s.send({"type": "reject", "choice": "retry", "text": "again"})  # give_up edge
    assert len(s.research.calls) == 3
    assert s.state["path"] == "self" and res["state"]["pending_field"] == "price"
    assert "all 3 research tries" in res["reply"]


def test_edge_django_cap_research_exhausted():
    s = Seller()
    res = s.run(*HELP_START, {"type": "research_exhausted"})
    assert s.state["research_attempts"] == 3 and s.state["path"] == "self"
    assert res["state"]["pending_field"] == "price" and s.research.calls == []


def test_no_data_estimate_never_offers_approve_or_a_number():
    s = Seller(research=Researcher(NO_DATA))
    res = s.run(*HELP_START, {"type": "research"})
    assert "approve" not in res["ui"]["options"] and "₹" not in res["reply"] and "brand" in res["reply"]
    s.send({"type": "approve"})
    assert "price" not in s.state["fields"]


def test_unexpected_events_keep_waiting_at_the_same_interrupt():
    s = Seller()
    s.run(*HELP_START, {"type": "research"})
    res = s.send({"type": "publish"})
    assert res["state"]["node"] == "decide" and not s.state.get("published")


def test_flags_from_django_are_applied_with_the_resume():
    s = Seller()
    s.run({"type": "choose", "path": "self"}, answer("iPhone 13"), answer("Mobiles"), answer("good"),
          answer("30000"), answer("Pune"), answer("skip"))
    res = s.send({"type": "noop"}, flags={"photos": 1, "has_phone": True})
    assert res["state"]["node"] == "preview"


# --------------------------------------------------------------------------- LLM + privacy
def test_llm_proposal_used_when_grounded_with_token_usage():
    def llm(est, item):
        return "**Suggested price: ₹38,000**\nRange ₹35,000 – ₹41,000.", {"prompt_tokens": 10, "completion_tokens": 5}
    res = Seller(llm=llm).run(*HELP_START, {"type": "research"})
    assert res["reply"].startswith("**Suggested price: ₹38,000**")
    assert res["usage"]["llm"] == "ok" and res["usage"]["prompt_tokens"] == 10


def test_llm_inventing_a_price_falls_back_to_template():
    res = Seller(llm=lambda e, i: ("**Suggested price: ₹38,000** or even ₹55,000!", {})).run(
        *HELP_START, {"type": "research"})
    assert "₹55,000" not in res["reply"] and res["usage"]["llm"] == "fallback:ungrounded"


def test_llm_error_falls_back_to_template():
    def llm(e, i):
        raise TimeoutError
    res = Seller(llm=llm).run(*HELP_START, {"type": "research"})
    assert res["usage"]["llm"] == "fallback:TimeoutError" and "₹38,000" in res["reply"]


def test_research_never_receives_contact_fields():
    s = Seller()
    s.run(*HELP_START)
    s.graph.update_state(W.thread_config(s.draft_id), {"fields": {**s.state["fields"], "phone": "+919876543210"}})
    s.send({"type": "research"})
    assert "phone" not in s.research.calls[0]


# --------------------------------------------------------------------------- persistence
def test_resume_after_restart_in_memory_checkpointer():
    saver = InMemorySaver()
    a = Seller(saver=saver)
    a.run(*HELP_START)
    b = Seller(saver=saver, draft_id=a.draft_id, research=Researcher())  # "new process", same checkpoints
    res = b.send({"type": "research"})
    assert res["state"]["node"] == "decide" and b.state["fields"]["title"] == "iPhone 13 128GB"


PG_URL = os.getenv("SELLER_TEST_PG_URL")


@pytest.mark.skipif(not PG_URL, reason="set SELLER_TEST_PG_URL to run against Postgres")
def test_resume_after_restart_with_postgres_checkpointer():
    draft = f"pg-{os.getpid()}-{next(_ids)}"
    saver1, pool1 = W.make_checkpointer(PG_URL)
    a = Seller(saver=saver1, draft_id=draft)
    a.run(*HELP_START, {"type": "research"})
    assert a.last["state"]["node"] == "decide"
    pool1.close()  # simulate the AI service restarting: all in-process state is gone

    saver2, pool2 = W.make_checkpointer(PG_URL)
    try:
        b = Seller(saver=saver2, draft_id=draft)
        res = b.send({"type": "approve"})
        assert b.state["fields"]["price"] == 38000 and res["state"]["pending_field"] == "location"
        res = b.run(*FINISH, {"type": "publish"})
        assert res["actions"] == ["publish_draft"]
    finally:
        pool2.close()


# --------------------------------------------------------------------------- tools
@pytest.mark.parametrize("n,s", [(500, "₹500"), (38000, "₹38,000"), (123456, "₹1,23,456"), (12345678, "₹1,23,45,678")])
def test_format_inr(n, s):
    assert T.format_inr(n) == s


@pytest.mark.parametrize("text,value", [("25000", 25000), ("₹25,000", 25000), ("25k", 25000), ("1.5 lakh", 150000)])
def test_parse_price(text, value):
    assert T.parse_price(text) == (value, None)


# --------------------------------------------------------------------------- HTTP contract
@pytest.fixture
def client(monkeypatch):
    from flask import Flask
    from seller import api
    monkeypatch.setenv("INTERNAL_API_TOKEN", "t")
    api.set_graph(W.build_graph(InMemorySaver(), research_fn=Researcher()))
    app = Flask(__name__)
    app.register_blueprint(api.bp)
    yield app.test_client()
    api.set_graph(None)


H = {"Authorization": "Bearer t", "X-Request-ID": "rid1"}


def post(client, draft_id, event, state=None):
    return client.post("/v2/seller/step", json={"user_id": 1, "draft_id": draft_id, "thread_id": f"seller:{draft_id}",
                                                "state": state, "event": event}, headers=H)


def test_http_requires_internal_token(client):
    r = client.post("/v2/seller/step", json={"draft_id": 1, "event": {"type": "hello"}})
    assert r.status_code == 401


def test_http_validates_input(client):
    assert client.post("/v2/seller/step", json={"draft_id": 1}, headers=H).status_code == 400
    assert client.post("/v2/seller/step", json={"event": {"type": "hello"}}, headers=H).status_code == 400


def test_http_contract_full_help_flow(client):
    d = 9001
    body = post(client, d, {"type": "choose", "path": "help"}).get_json()
    assert body["state"]["pending_field"] == "title" and body["request_id"] == "rid1"
    for text in ("iPhone 13 128GB", "Mobiles", "good", "128GB", "8 months"):
        body = post(client, d, answer(text)).get_json()
    assert body["event"] == {"type": "research"} and "reserve_research_attempt" in body["actions"]
    body = post(client, d, {"type": "research"},
                state={"fields": {"has_phone": True, "has_photo": True}}).get_json()
    assert body["proposal"]["suggested"] == 38000 and "total_ms" in body["usage"]
    body = post(client, d, {"type": "approve"}).get_json()
    for text in ("Jaipur", "skip"):
        body = post(client, d, answer(text)).get_json()
    assert body["card"]["price"] == 38000 and body["state"]["node"] == "preview"
    body = post(client, d, {"type": "publish"}).get_json()
    assert body["actions"] == ["publish_draft"]


def test_http_strips_contact_numbers_from_events(client):
    post(client, 9002, {"type": "choose", "path": "self"})
    body = post(client, 9002, {"type": "answer", "text": "iPhone", "phone": "+919876543210"}).get_json()
    assert "+919876543210" not in str(body)


# ---- demo bugs (draft 203): retry must vary or not spend; help asks variant + age first ----
def test_help_path_asks_variant_and_age_before_research():
    s = Seller()
    res = s.run({"type": "choose", "path": "help"}, answer("iPhone 13"), answer("Mobiles"), answer("good"))
    assert res["state"]["pending_field"] == "variant" and not s.research.calls
    res = s.send(answer("128GB"))
    assert res["state"]["pending_field"] == "age_months"
    res = s.send(answer("1.5 years"))
    assert res["actions"] == ["reserve_research_attempt"]
    s.send({"type": "research"})
    assert s.research.calls[-1]["variant"] == "128GB" and s.research.calls[-1]["age_months"] == 18


def test_variant_none_is_skipped_and_bad_age_reasks():
    s = Seller()
    s.run({"type": "choose", "path": "help"}, answer("Wooden study table"), answer("Furniture"), answer("good"))
    res = s.send(answer("none"))
    assert res["state"]["pending_field"] == "age_months" and "variant" in s.state["skipped"]
    res = s.send(answer("dunno"))
    assert res["state"]["pending_field"] == "age_months" and "age" in res["reply"].lower()


def test_retry_passes_a_new_attempt_number_so_the_query_changes():
    s = Seller()
    s.run(*HELP_START, {"type": "research"}, {"type": "reject", "choice": "retry", "text": "box"}, {"type": "research"})
    assert s.research.attempts == [1, 2] and s.state["research_attempts"] == 2


def test_retry_with_nothing_new_does_not_spend_an_attempt():
    s = Seller(research=Researcher(vary=False))
    s.run(*HELP_START, {"type": "research"})
    res = s.run({"type": "reject", "choice": "retry", "text": "box"}, {"type": "research"})
    assert s.state["research_attempts"] == 1 and s.state["research_runs"] == 2
    assert "found nothing new" in res["reply"] and "sync_research_attempts" in res["actions"]
    assert "retry" in res["proposal"]["options"]


def test_endless_nothing_new_retries_are_capped_by_runs():
    s = Seller(research=Researcher(vary=False))
    s.run(*HELP_START, {"type": "research"})
    for _ in range(4):
        res = s.run({"type": "reject", "choice": "retry", "text": "x"}, {"type": "research"})
    assert s.state["research_runs"] == 5 and s.state["research_attempts"] == 1
    assert "retry" not in res["proposal"]["options"]


def test_condition_chip_labels_map_to_backend_choices():
    # UI chips send labels; the graph must store Django's choice values (client bug, preview).
    for label, value in [("New", "new"), ("Like new", "like_new"), ("Good", "good"), ("Fair", "fair"),
                         ("For parts", "poor"), ("like_new", "like_new"), ("POOR", "poor")]:
        assert T.validate("condition", label) == (value, None)


# ---- API scenario bugs (2026-12-25): contact loop, bare reject, bare retry ----
def test_contact_saved_bool_survives_privacy_guard_and_reaches_preview():
    from seller import api
    g = W.build_graph(InMemorySaver(), research_fn=Researcher(), llm=None, writer=lambda f, p: None)
    api.set_graph(g)
    from app import app
    c = app.test_client()
    def step(ev, fields=None):
        return c.post("/v2/seller/step", json={"draft_id": 9001, "event": ev,
                                               "state": {"fields": fields or {}}}).get_json()
    for ev in [{"type": "start"}, {"type": "choose", "path": "self"}, answer("iPhone 13"), answer("Mobiles"),
               answer("Like new"), answer("30000"), answer("Pune"), answer("skip")]:
        res = step(ev)
    res = step({"type": "photos_saved", "count": 1}, {"has_photo": True})
    assert res["state"]["pending_field"] == "contact"
    res = step({"type": "contact_saved", "phone": True, "whatsapp": "9876543210"}, {"has_photo": True})
    assert res["state"]["node"] == "preview", res["reply"]
    assert "9876543210" not in str(res)


def test_contact_saved_without_bools_keeps_django_flags():
    s = Seller()
    s.run({"type": "choose", "path": "self"}, answer("iPhone 13"), answer("Mobiles"), answer("good"),
          answer("30000"), answer("Pune"), answer("skip"), {"type": "photos_saved", "count": 1})
    res = s.send({"type": "contact_saved"}, flags={"has_phone": True})
    assert res["state"]["node"] == "preview"


def test_bare_reject_means_own_price():
    s = Seller()
    res = s.run(*HELP_START, {"type": "research"}, {"type": "reject"})
    assert s.state["path"] == "self" and res["state"]["pending_field"] == "price"


def test_bare_retry_reresearches_without_details_question_when_nothing_key_missing():
    est = {**EST, "missing": ["accessories"]}
    s = Seller(research=Researcher(result=est))
    res = s.run(*HELP_START, {"type": "research"}, {"type": "reject", "choice": "retry"})
    assert res["actions"] == ["reserve_research_attempt"] and "Tell me more" not in res["reply"]
