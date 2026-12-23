"""RAG retrieval for product search (issue #20, ADR 0002).

Pipeline: hybrid search via Django GET /api/search (top-30)
          → cross-encoder re-rank (ms-marco-MiniLM-L-6-v2) → top-5 into the prompt.
The answer cites listings as [listing:ID]; citations are validated against
the retrieved set so the model cannot cite a listing it was not shown.
"""
import logging
import os
import re
import threading
import time

import requests

log = logging.getLogger(__name__)

DJANGO_URL = os.getenv("DJANGO_URL", "http://127.0.0.1:8000").rstrip("/")
RETRIEVE_K = int(os.getenv("RAG_RETRIEVE_K", "30"))
TOP_N = int(os.getenv("RAG_TOP_N", "5"))
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
# fastembed serves the same cross-encoder as an ONNX export under another repo id.
FASTEMBED_RERANK_ALIASES = {
    "cross-encoder/ms-marco-MiniLM-L-6-v2": "Xenova/ms-marco-MiniLM-L-6-v2",
    "cross-encoder/ms-marco-MiniLM-L-12-v2": "Xenova/ms-marco-MiniLM-L-12-v2",
}
SEARCH_TIMEOUT = float(os.getenv("RAG_SEARCH_TIMEOUT", "3"))
DESC_CHARS = 400  # per-listing description budget in the prompt

CITATION_RE = re.compile(r"\[listing:(\d+)\]")


class RetrievalError(RuntimeError):
    """Django search was unreachable or returned an error."""


def search_listings(query, k=RETRIEVE_K, filters=None, request_id=None, session=requests):
    """Call Django GET /api/search and return a list of listing dicts, best first.

    Accepts either a bare JSON list or a paginated {"results": [...]} body (#18).
    """
    params = {"q": query, "limit": k}
    params.update({key: v for key, v in (filters or {}).items() if v not in (None, "")})
    headers = {}
    if request_id:
        headers["X-Request-ID"] = request_id
    token = os.getenv("INTERNAL_API_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"{DJANGO_URL}/api/search"
    last_exc = None
    for attempt in range(2):  # one retry, on connection errors only (ADR 0002)
        try:
            resp = session.get(url, params=params, headers=headers, timeout=SEARCH_TIMEOUT)
            resp.raise_for_status()
            body = resp.json()
            results = body.get("results", []) if isinstance(body, dict) else body
            return [r for r in results if isinstance(r, dict) and "id" in r][:k]
        except requests.ConnectionError as exc:
            last_exc = exc
            continue
        except (requests.RequestException, ValueError) as exc:
            raise RetrievalError(f"search failed: {exc}") from exc
    raise RetrievalError(f"search unreachable: {last_exc}") from last_exc


def _doc_text(item):
    return " ".join(
        str(item.get(f) or "") for f in ("title", "category", "location", "description")
    ).strip()


class FastEmbedCrossEncoder:
    """ms-marco cross-encoder via fastembed (ONNX Runtime, no torch).

    Same ``predict(pairs) -> scores`` as sentence-transformers' CrossEncoder, so the
    Reranker and its tests are unchanged. Parity with the torch model on 72 pairs:
    max score difference 1.2e-5, identical top-5 order (see Docs)."""

    def __init__(self, model_name):
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        name = FASTEMBED_RERANK_ALIASES.get(model_name, model_name)
        self._model = TextCrossEncoder(model_name=name, cache_dir=os.getenv("FASTEMBED_CACHE_DIR") or os.getenv("FASTEMBED_CACHE_PATH") or None)

    def predict(self, pairs):
        scores = [0.0] * len(pairs)
        by_query = {}
        for i, (query, doc) in enumerate(pairs):
            by_query.setdefault(query, []).append(i)
        for query, idx in by_query.items():
            for i, score in zip(idx, self._model.rerank(query, [pairs[i][1] for i in idx])):
                scores[i] = float(score)
        return scores


class Reranker:
    """Lazy cross-encoder. Falls back to the search order if the model can't load."""

    def __init__(self, model_name=RERANK_MODEL):
        self.model_name = model_name
        self._model = None
        self._failed = False
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:  # boot warm-up thread and first request may race
            return self._load_locked()

    def _load_locked(self):
        if self._model is None and not self._failed:
            try:
                self._model = FastEmbedCrossEncoder(self.model_name)
            except Exception as exc:  # model download / import failure
                log.warning("re-ranker unavailable, using search order: %s", exc)
                self._failed = True
        return self._model

    def _model_if_ready(self):
        """Never block a request on a model load (boot warm-up can take ~90 s cold)."""
        if self._model is not None or self._failed:
            return self._model
        if not self._lock.acquire(blocking=False):
            return None  # warm-up in progress → use search order for now
        try:
            return self._load_locked()
        finally:
            self._lock.release()

    def rerank(self, query, items, top_n=TOP_N):
        if not items:
            return []
        model = self._model_if_ready()
        if model is None:
            return items[:top_n]
        scores = model.predict([(query, _doc_text(it)) for it in items])
        ranked = sorted(zip(items, scores), key=lambda p: float(p[1]), reverse=True)
        out = []
        for item, score in ranked[:top_n]:
            out.append({**item, "rerank_score": float(score)})
        return out


reranker = Reranker()


def format_context(listings):
    """Compact, ID-tagged context block for the prompt."""
    if not listings:
        return "(no matching listings found)"
    lines = []
    for it in listings:
        desc = str(it.get("description") or "").replace("\n", " ")
        if len(desc) > DESC_CHARS:
            desc = desc[:DESC_CHARS].rstrip() + "…"
        lines.append(
            f"[listing:{it['id']}] {it.get('title', '')} | ₹{it.get('price', '?')} | "
            f"{it.get('category', '')} | {it.get('location', '')} | {desc}"
        )
    return "\n".join(lines)


def extract_citations(reply, allowed_ids):
    """Cited listing IDs in order of first appearance, restricted to allowed_ids."""
    allowed = {int(i) for i in allowed_ids}
    seen, out = set(), []
    for m in CITATION_RE.finditer(reply or ""):
        lid = int(m.group(1))
        if lid in allowed and lid not in seen:
            seen.add(lid)
            out.append(lid)
    return out


def strip_invalid_citations(reply, allowed_ids):
    """Remove [listing:ID] markers for listings the model was not shown."""
    allowed = {int(i) for i in allowed_ids}
    return CITATION_RE.sub(lambda m: m.group(0) if int(m.group(1)) in allowed else "", reply or "")


def retrieve(query, filters=None, request_id=None, search=search_listings, ranker=None):
    """Full retrieval step. Returns (top_listings, timings_ms)."""
    ranker = ranker or reranker
    t0 = time.perf_counter()
    candidates = search(query, k=RETRIEVE_K, filters=filters, request_id=request_id)
    t1 = time.perf_counter()
    top = ranker.rerank(query, candidates, top_n=TOP_N)
    t2 = time.perf_counter()
    return top, {
        "candidates": len(candidates),
        "retrieve": round((t1 - t0) * 1000),
        "rerank": round((t2 - t1) * 1000),
    }


# --- Price filters from the query ("under 50000", "below 15k", "1.5 lakh") ------
_AMOUNT = r"(?:₹|rs\.?|inr)?\s*(\d+(?:[.,]\d+)*)\s*(k|thousand|lakh|lac|l)?\b"
_MAX_RE = re.compile(r"\b(?:under|below|less than|upto|up to|within|budget(?: of| is)?|<)\s*" + _AMOUNT, re.I)
_MIN_RE = re.compile(r"\b(?:above|over|more than|at least|>)\s*" + _AMOUNT, re.I)


def _to_rupees(num, unit):
    value = float(num.replace(",", ""))
    unit = (unit or "").lower()
    if unit in ("k", "thousand"):
        value *= 1_000
    elif unit in ("lakh", "lac", "l"):
        value *= 100_000
    return int(value)


def extract_price_filters(query):
    """{'max_price': N, 'min_price': M} parsed from natural language; {} if none."""
    out = {}
    m = _MAX_RE.search(query or "")
    if m:
        out["max_price"] = _to_rupees(m.group(1), m.group(2))
    m = _MIN_RE.search(query or "")
    if m:
        out["min_price"] = _to_rupees(m.group(1), m.group(2))
    if "max_price" in out and "min_price" in out and out["min_price"] > out["max_price"]:
        out.pop("min_price")
    return {k: v for k, v in out.items() if v > 0}


# --- Comparable-listing price stats for appraisals (#20 bot-test bug 4) -----------
def price_stats(listings):
    """Median and interquartile-ish range over comparable listings' prices."""
    prices, ids = [], []
    for it in listings:
        try:
            prices.append(float(it.get("price")))
        except (TypeError, ValueError):
            continue
        ids.append(it.get("id"))
    if not prices:
        return None
    prices.sort()
    n = len(prices)

    def q(p):  # linear-interpolated quantile
        pos = (n - 1) * p
        lo = int(pos)
        hi = min(lo + 1, n - 1)
        return prices[lo] + (prices[hi] - prices[lo]) * (pos - lo)

    return {
        "low": round(q(0.25)),
        "mid": round(q(0.5)),
        "high": round(q(0.75)),
        "n": n,
        "currency": "INR",
        "comparable_ids": [i for i in ids if i is not None],
        "source": "comparables",
    }
