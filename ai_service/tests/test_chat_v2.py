"""/v2/chat regression tests for the orchestrator's bot-test bugs on #20 (PR #62).

Router, search and Groq are faked: no network, no model download.
"""
import os
import sys
import threading
import types

import httpx
import pytest
from groq import APITimeoutError

os.environ["RAG_WARMUP"] = "false"
os.environ["GROQ_API_KEY"] = "test-key"
os.environ["GROQ_MODEL"] = "openai/gpt-oss-120b"
os.environ.pop("INTERNAL_API_TOKEN", None)

# Stub the semantic router before app imports it (the real one loads a HF model).
_router = types.ModuleType("router")
_router.INTENT = None
_router.get_intent = lambda q: _router.INTENT
sys.modules["router"] = _router

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import agents  # noqa: E402
import app as app_module  # noqa: E402
import rag  # noqa: E402

INVENTORY = [
    {"id": 50, "title": "iPhone 13 128GB", "price": "42000.00", "category": "Phones", "location": "Jaipur", "description": "Blue, 88% battery"},
    {"id": 21, "title": "iPhone 12 64GB", "price": "30000.00", "category": "Phones", "location": "Jaipur", "description": "Black, boxed"},
    {"id": 99, "title": "iPhone 14 128GB", "price": "48000.00", "category": "Phones", "location": "Delhi", "description": "Like new"},
    {"id": 7, "title": "iPhone 15 Pro", "price": "95000.00", "category": "Phones", "location": "Mumbai", "description": "256GB"},
    {"id": 107, "title": "Hero road bike", "price": "9000.00", "category": "Bikes", "location": "Jaipur", "description": "21 gears"},
    {"id": 86, "title": "Wooden study table", "price": "3500.00", "category": "Furniture", "location": "Jaipur", "description": "Teak"},
]


class Search:
    """Keyword search over INVENTORY honouring price filters; records calls."""

    def __init__(self):
        self.calls = []

    def __call__(self, query, k=30, filters=None, request_id=None):
        self.calls.append({"query": query, "filters": dict(filters or {})})
        words = {w.strip("?,.!").lower().rstrip("s") for w in query.split() if len(w) > 2}
        f = filters or {}
        out = []
        for it in INVENTORY:
            hay = f"{it['title']} {it['location']} {it['category']}".lower()
            score = sum(1 for w in words if w in hay)
            price = float(it["price"])
            if f.get("max_price") and price > f["max_price"]:
                continue
            if f.get("min_price") and price < f["min_price"]:
                continue
            if score:
                out.append((score, it))
        return [it for _, it in sorted(out, key=lambda p: -p[0])][:k]


class FakeGroq:
    """Scripted chat.completions.create. `script(kwargs, kind)` returns text or raises."""

    def __init__(self, script):
        self.script, self.calls = script, []
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self.create))

    def create(self, **kw):
        kind = "rewrite" if kw["messages"][0]["content"] == agents.REWRITE_PROMPT else "answer"
        self.calls.append({"kind": kind, **kw})
        text = self.script(kw, kind)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=text))],
            usage=types.SimpleNamespace(prompt_tokens=100, completion_tokens=20),
        )

    def answers(self):
        return [c for c in self.calls if c["kind"] == "answer"]

    def rewrites(self):
        return [c for c in self.calls if c["kind"] == "rewrite"]


def timeout_error():
    return APITimeoutError(request=httpx.Request("POST", "https://api.groq.test"))


@pytest.fixture
def env(monkeypatch):
    search = Search()
    no_model = rag.Reranker("none")
    no_model._failed = True  # keep search order
    real_retrieve = rag.retrieve
    monkeypatch.setattr(rag, "retrieve", lambda q, filters=None, request_id=None:
                        real_retrieve(q, filters=filters, request_id=request_id, search=search, ranker=no_model))
    app_module.chat_memory.clear()

    def run(message, intent=None, script=None, history=None):
        _router.INTENT = intent
        fake = FakeGroq(script or (lambda kw, kind: "ok"))
        monkeypatch.setattr(agents, "_client", fake)
        body = {"user_id": 1, "conversation_id": "c1", "message": message}
        if history is not None:
            body["history"] = history
        res = app_module.app.test_client().post("/v2/chat", json=body)
        return res, fake

    run.search = search
    return run


IPHONE_HISTORY = [
    {"role": "user", "content": "Show me iPhones under 50000"},
    {"role": "assistant", "content": "Here are some: [listing:50], [listing:99], [listing:21]."},
]


# --- Bug 1: router returns None → still retrieve and ground ----------------------
def test_unknown_intent_retrieves_and_answer_is_grounded(env):
    res, fake = env("Show me iPhones under 50000", intent=None,
                    script=lambda kw, kind: "Try [listing:50] or the Apple Store on MG Road [listing:999].")
    assert res.status_code == 200
    body = res.get_json()
    assert body["intent"] == "product_search" and body["router_intent"] is None
    call = env.search.calls[0]
    assert "iPhones" in call["query"] and call["filters"] == {"max_price": 50000}
    assert set(body["retrieved_listing_ids"]) == {50, 21, 99}  # 95k iPhone filtered out
    assert body["cited_listing_ids"] == [50]          # hallucinated 999 stripped
    assert "[listing:999]" not in body["reply"]


# --- Bug 2: system prompt keeps the RAG context when intent is None ----------------
def test_system_prompt_for_unknown_intent_contains_context():
    prompt = agents.system_prompt(None, "[listing:50] iPhone 13 | ₹42000")
    assert "[listing:50] iPhone 13" in prompt
    assert "Never invent" in prompt


def test_unknown_intent_prompt_sent_to_llm_contains_retrieved_listings(env):
    res, fake = env("Show me iPhones under 50000", intent=None)
    system = fake.answers()[0]["messages"][0]["content"]
    assert "[listing:50] iPhone 13 128GB" in system and "RETRIEVED LISTINGS" in system


# --- Bug 3: follow-ups are rewritten with history before retrieval ----------------
def test_follow_up_is_rewritten_before_retrieval(env):
    script = lambda kw, kind: "iPhone under 50000 in Jaipur" if kind == "rewrite" else "Yes: [listing:50] and [listing:21]."
    res, fake = env("Any of those in Jaipur?", intent=None, script=script, history=IPHONE_HISTORY)
    body = res.get_json()
    assert len(fake.rewrites()) == 1
    assert "Show me iPhones under 50000" in fake.rewrites()[0]["messages"][1]["content"]
    assert env.search.calls[0]["query"] == "iPhone under 50000 in Jaipur"
    assert env.search.calls[0]["filters"] == {"max_price": 50000}
    assert body["retrieved_listing_ids"][:2] == [50, 21]  # the Jaipur iPhones
    assert body["cited_listing_ids"] == [50, 21]
    assert body["rewritten_query"] == "iPhone under 50000 in Jaipur"


def test_follow_up_falls_back_to_heuristic_when_rewrite_fails(env):
    def script(kw, kind):
        if kind == "rewrite":
            raise RuntimeError("rewrite model unavailable")
        return "[listing:50]"
    res, _ = env("Any of those in Jaipur?", intent=None, script=script, history=IPHONE_HISTORY)
    assert res.status_code == 200
    q = env.search.calls[0]["query"]
    assert "iPhones" in q and "Jaipur" in q
    assert set(res.get_json()["retrieved_listing_ids"][:2]) == {50, 21}


def test_first_message_is_not_rewritten(env):
    res, fake = env("Show me iPhones under 50000", intent="product_search")
    assert fake.rewrites() == []
    assert res.get_json()["rewritten_query"] is None


def test_heuristic_keeps_standalone_questions():
    assert agents.heuristic_rewrite("Do you have a wooden study table for kids under 5000", IPHONE_HISTORY) \
        == "Do you have a wooden study table for kids under 5000"


# --- Bug 4: appraisal grounded in comparables, bounded and fast -------------------
def test_selling_help_uses_comparable_listings(env):
    res, fake = env("How much can I sell my iPhone 13 for?", intent="selling_help",
                    script=lambda kw, kind: "Comparable [listing:50] sells for ₹42,000; ask ₹40,000.")
    assert res.status_code == 200
    body = res.get_json()
    assert env.search.calls, "appraisal must retrieve comparables"
    est = body["price_estimate"]
    assert est["source"] == "comparables" and est["currency"] == "INR" and est["n"] >= 3
    assert est["low"] <= est["mid"] <= est["high"]
    system = fake.answers()[0]["messages"][0]["content"]
    assert "COMPARABLE LISTINGS" in system and "PRICE STATS" in system and "[listing:50]" in system
    assert body["cited_listing_ids"] == [50]
    answer = fake.answers()[0]
    assert answer["reasoning_effort"] == "low"           # the 15-27 s came from long reasoning
    assert answer["max_completion_tokens"] <= 700
    assert answer["timeout"] <= agents.LLM_ATTEMPT_TIMEOUT


def test_selling_help_without_comparables_still_answers(env):
    res, fake = env("What's a fair price for my vintage typewriter?", intent="selling_help")
    assert res.status_code == 200
    assert res.get_json()["price_estimate"] is None
    assert "no comparable listings" in fake.answers()[0]["messages"][0]["content"]


# --- Bug 5: never outlive Django's timeout ----------------------------------------
def test_policy_question_does_not_retrieve(env):
    res, fake = env("What is your return policy?", intent="policy_search",
                    script=lambda kw, kind: "Returns within 30 days.")
    assert res.status_code == 200 and env.search.calls == []
    assert "30 days" in fake.answers()[0]["messages"][0]["content"]


def test_slow_llm_attempt_is_retried_once(env):
    state = {"n": 0}

    def script(kw, kind):
        state["n"] += 1
        if state["n"] == 1:
            raise timeout_error()
        return "Returns within 30 days."
    res, fake = env("What is your return policy?", intent="policy_search", script=script)
    assert res.status_code == 200
    assert res.get_json()["usage"]["llm_attempts"] == 2


def test_llm_timeouts_return_504_inside_the_deadline(env):
    def script(kw, kind):
        raise timeout_error()
    res, fake = env("What is your return policy?", intent="policy_search", script=script)
    assert res.status_code == 504
    assert res.get_json()["error"]["code"] == "ai_timeout"
    timeouts = [c["timeout"] for c in fake.answers()]
    assert len(timeouts) == 2                                   # one retry, no hidden SDK retries
    assert sum(timeouts) <= app_module.AI_DEADLINE_SECONDS < 25  # answers before Django gives up


def test_groq_client_has_no_hidden_retries(monkeypatch):
    monkeypatch.setattr(agents, "_client", None)
    client = agents.get_client()
    assert client.max_retries == 0


def test_reranker_never_blocks_while_model_is_loading():
    r = rag.Reranker("slow")
    r._lock.acquire()  # simulate the boot warm-up holding the load lock
    try:
        out = []
        t = threading.Thread(target=lambda: out.append(r.rerank("q", [{"id": i} for i in range(9)], top_n=5)))
        t.start()
        t.join(timeout=2)
        assert not t.is_alive(), "rerank blocked on the model load"
        assert [x["id"] for x in out[0]] == [0, 1, 2, 3, 4]
    finally:
        r._lock.release()


def test_health_reports_reranker_state(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    client = app_module.app.test_client()
    monkeypatch.setattr(rag.reranker, "_model", None)
    monkeypatch.setattr(rag.reranker, "_failed", False)
    body = client.get("/health").get_json()
    assert (body["status"], body["reranker"]) == ("ok", "loading")
    monkeypatch.setattr(rag.reranker, "_model", object())
    r = client.get("/health")
    assert r.status_code == 200 and r.get_json()["reranker"] == "ready"
    monkeypatch.setattr(rag.reranker, "_model", None)
    monkeypatch.setattr(rag.reranker, "_failed", True)
    assert client.get("/health").get_json()["reranker"] == "failed"
