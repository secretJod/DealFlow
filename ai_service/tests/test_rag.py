"""Unit tests for the RAG retrieval step (#20). No network, no model download."""
import os
import sys

import pytest
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import rag  # noqa: E402


def listing(i, title="item", **kw):
    return {"id": i, "title": f"{title} {i}", "description": kw.pop("description", "desc"),
            "price": kw.pop("price", "100.00"), "category": "Misc", "location": "Pune", **kw}


class FakeResp:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self):
        return self.body


class FakeSession:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class FakeModel:
    """Scores = position of the title's number in a preferred order."""

    def __init__(self, prefer):
        self.prefer = prefer

    def predict(self, pairs):
        return [float(-self.prefer.index(int(doc.split()[1]))) if int(doc.split()[1]) in self.prefer else -99.0
                for _, doc in pairs]


def make_ranker(prefer):
    r = rag.Reranker("fake")
    r._model = FakeModel(prefer)
    return r


# --- search_listings ---------------------------------------------------------
def test_search_accepts_paginated_shape_and_sends_params():
    s = FakeSession(FakeResp({"results": [listing(1), listing(2)], "count": 2}))
    out = rag.search_listings("bike", k=30, filters={"max_price": 1500, "category": None},
                              request_id="req1", session=s)
    assert [x["id"] for x in out] == [1, 2]
    call = s.calls[0]
    assert call["url"].endswith("/api/search")
    assert call["params"] == {"q": "bike", "limit": 30, "max_price": 1500}
    assert call["headers"]["X-Request-ID"] == "req1"


def test_search_accepts_bare_list_and_truncates_to_k():
    s = FakeSession(FakeResp([listing(i) for i in range(40)]))
    assert len(rag.search_listings("x", k=30, session=s)) == 30


def test_search_retries_once_on_connection_error():
    s = FakeSession(requests.ConnectionError("down"), FakeResp([listing(7)]))
    assert [x["id"] for x in rag.search_listings("x", session=s)] == [7]
    assert len(s.calls) == 2


def test_search_raises_retrieval_error_on_http_error():
    with pytest.raises(rag.RetrievalError):
        rag.search_listings("x", session=FakeSession(FakeResp({}, status=500)))


def test_search_sends_internal_token_when_set(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_TOKEN", "s3cret")
    s = FakeSession(FakeResp([]))
    rag.search_listings("x", session=s)
    assert s.calls[0]["headers"]["Authorization"] == "Bearer s3cret"


# --- rerank ------------------------------------------------------------------
def test_rerank_orders_by_cross_encoder_and_keeps_top_n():
    items = [listing(i) for i in range(1, 31)]
    top = make_ranker([12, 3, 27, 8, 1, 2]).rerank("q", items, top_n=5)
    assert [x["id"] for x in top] == [12, 3, 27, 8, 1]
    assert all("rerank_score" in x for x in top)


def test_rerank_falls_back_to_search_order_when_model_unavailable():
    r = rag.Reranker("fake")
    r._failed = True
    assert [x["id"] for x in r.rerank("q", [listing(i) for i in range(10)], top_n=5)] == [0, 1, 2, 3, 4]


def test_rerank_empty():
    assert make_ranker([]).rerank("q", []) == []


# --- retrieve (pipeline) -------------------------------------------------------
def test_retrieve_requests_30_and_returns_top_5():
    seen = {}

    def fake_search(q, k, filters, request_id):
        seen["k"] = k
        return [listing(i) for i in range(1, 31)]

    top, timings = rag.retrieve("bike", search=fake_search, ranker=make_ranker([30, 29, 28, 27, 26, 25]))
    assert seen["k"] == 30
    assert [x["id"] for x in top] == [30, 29, 28, 27, 26]
    assert timings["candidates"] == 30 and {"retrieve", "rerank"} <= set(timings)


# --- context + citations -------------------------------------------------------
def test_format_context_is_id_tagged_and_truncated():
    ctx = rag.format_context([listing(5, description="x" * 2000)])
    assert ctx.startswith("[listing:5] item 5 | ₹100.00")
    assert len(ctx) < 600


def test_format_context_empty():
    assert "no matching" in rag.format_context([])


def test_citations_are_ordered_deduped_and_restricted_to_shown():
    reply = "Try [listing:4] or [listing:9]. Also [listing:4] and [listing:999]."
    assert rag.extract_citations(reply, [4, 9]) == [4, 9]


def test_strip_invalid_citations_removes_hallucinated_ids():
    out = rag.strip_invalid_citations("A [listing:4] B [listing:999]", [4])
    assert "[listing:4]" in out and "999" not in out


# --- price filters + comparable stats (#20 bot-test) ------------------------------
@pytest.mark.parametrize("query,expected", [
    ("Show me iPhones under 50000", {"max_price": 50000}),
    ("bike below 15k in Pune", {"max_price": 15000}),
    ("laptop with a budget of 1.5 lakh", {"max_price": 150000}),
    ("phones over 20000 under 40,000", {"min_price": 20000, "max_price": 40000}),
    ("iPhone 13 Pro Max 256GB", {}),
    ("Any of those in Jaipur?", {}),
])
def test_extract_price_filters(query, expected):
    assert rag.extract_price_filters(query) == expected


def test_price_stats_median_and_quartiles():
    st = rag.price_stats([listing(1, price="100"), listing(2, price="300"), listing(3, price="200"),
                          listing(4, price="n/a")])
    assert (st["low"], st["mid"], st["high"], st["n"]) == (150, 200, 250, 3)
    assert st["comparable_ids"] == [1, 2, 3]


def test_price_stats_empty():
    assert rag.price_stats([]) is None


def test_fastembed_cross_encoder_adapter_keeps_predict_interface():
    enc = rag.FastEmbedCrossEncoder.__new__(rag.FastEmbedCrossEncoder)

    class Model:
        def rerank_pairs(self, pairs):
            self.pairs = pairs
            return iter([1.5, -2.0])

    enc._model = Model()
    assert enc.predict([("q", "a"), ("q", "b")]) == [1.5, -2.0]
    assert enc._model.pairs == [("q", "a"), ("q", "b")]
    assert enc.predict([]) == []


def test_reranker_model_name_maps_to_onnx_export():
    assert rag.FASTEMBED_RERANK_NAMES["cross-encoder/ms-marco-MiniLM-L-6-v2"] == "Xenova/ms-marco-MiniLM-L-6-v2"
