# ADR 0002 — Django ↔ AI service contract v2

- **Status:** Proposed
- **Date:** 2026-12-06
- **Issue:** #23 · **Roadmap:** Phase 1 ([ROADMAP](../ROADMAP.md)) · **Depends on:** [ADR 0001](0001-vector-db.md)
- **Decider:** Client (on the Architect's recommendation)

## Context
Today (`listings/views.py::AIChatView` → `ai_service/app.py::/chat`):
1. Django serialises **every** listing into a text blob (`inventory`) on every message.
2. The AI service keeps one global `chat_memory` list shared by every user (#6).
3. The reply is free text. The UI finds products by parsing a `PRODUCT_ID: N` tag out of it.
4. There is no service auth (Flask is `CORS(*)` on a public port), no request ID, no versioning, and errors come back as a generic 500.

Phase 1 adds hybrid retrieval (#18), re-ranked RAG with a query-rewrite step (#20) and per-user memory (#22). Retrieval has to run **after** the AI service rewrites the query using the conversation, so Django can't pre-compute it.

## Options
| Option | Summary | Verdict |
|---|---|---|
| A. Django orchestrates everything | Django calls AI `/rewrite`, then retrieves, then calls AI `/answer` | 2 AI round-trips per turn; the RAG logic is split across two services |
| **B. AI service owns the pipeline and calls back to Django for retrieval** | Django sends the message plus history; the AI rewrites, calls Django `/internal/retrieve`, re-ranks, answers | **Chosen.** The RAG logic lives in one place; Django stays the only owner of the DB schema |
| C. AI service reads Postgres directly | Shared DB credentials, raw SQL in the AI service | Two schema owners, duplicated filter logic, migrations can break the AI service silently |

## Decision — Option B

```
Browser ──JWT──► Django  POST /api/ai/chat
                   │ 1. auth user, load/create Conversation, last 10 turns + summary
                   │ 2. POST {AI}/v2/chat ───────────────────────────► AI service
                   │                                                     │ 3. intent + query rewrite
                   │   ◄──── POST /internal/v1/retrieve ─────────────────┤ 4. hybrid top-30 (pgvector + tsvector, RRF, filters)
                   │   ─────► 30 candidates ────────────────────────────►│ 5. cross-encoder re-rank → top-5 → Groq LLM
                   │   ◄──── reply + cited listing ids + usage ──────────┘
                   │ 6. persist user + assistant Message, tokens; hydrate listing cards
Browser ◄──────────┘ 7. {conversation_id, reply, intent, listings[...]}
```

**The AI service is stateless.** It never stores conversations. Django owns users, conversations, messages and listings.

### 1. Public API (browser → Django) `POST /api/ai/chat`
Auth: user JWT (required; anonymous chat is dropped).
```json
// request
{ "message": "road bike under 15k in Pune", "conversation_id": "c_9f2…" }   // conversation_id optional → new conversation
// 200 response
{
  "conversation_id": "c_9f2…",
  "message_id": 812,
  "intent": "product_search",
  "reply": "I found two road bikes in Pune under ₹15,000 … [listing:41] … [listing:57]",
  "listings": [ { "id": 41, "title": "…", "price": "12500.00", "image_url": "…", "location": "Pune" } ],
  "price_estimate": null
}
```
`listings` replaces `PRODUCT_ID:` parsing: the UI renders cards from structured data. Django hydrates the cards from the DB using the cited IDs, so deleted or unknown IDs are dropped. This is our last-line hallucination guard.

### 2. Internal: Django → AI `POST {AI_URL}/v2/chat`
```json
// request
{
  "request_id": "req_01J…",
  "user_id": 17,
  "conversation_id": "c_9f2…",
  "message": "road bike under 15k in Pune",
  "history": [ { "role": "user", "content": "…" }, { "role": "assistant", "content": "…" } ],  // ≤ 10 turns
  "summary": "User is looking for commuter bikes, budget-conscious…",                          // nullable
  "locale": { "currency": "INR" }
}
// 200 response
{
  "request_id": "req_01J…",
  "intent": "product_search",
  "reply": "…[listing:41]…",
  "cited_listing_ids": [41, 57],
  "rewritten_query": "road bike price<=15000 location:Pune",
  "summary": "…updated rolling summary…",          // nullable; Django stores it on the Conversation
  "price_estimate": null,                          // Phase 2: {low, mid, high, currency, model_version}
  "usage": { "prompt_tokens": 812, "completion_tokens": 143, "model": "llama-3.3-70b-versatile",
             "latency_ms": { "retrieve": 38, "rerank": 61, "llm": 690, "total": 812 } }
}
```

### 3. Internal: AI → Django `POST {DJANGO_URL}/internal/v1/retrieve`
```json
// request
{ "request_id": "req_01J…", "query": "road bike", "k": 30,
  "filters": { "category": "Bikes", "max_price": 15000, "min_price": null, "location": "Pune" } }
// 200 response
{ "results": [ { "id": 41, "title": "…", "description": "…", "price": "12500.00",
                 "category": "Bikes", "location": "Pune", "image_url": "…",
                 "score": 0.0312, "vector_rank": 2, "text_rank": 1 } ] }
```
The same retriever backs the public `GET /api/search` (#18). The internal route skips pagination and returns description text for re-ranking.

### 4. Cross-cutting rules
| Concern | Rule |
|---|---|
| **Service auth** | Both internal directions require `Authorization: Bearer <INTERNAL_API_TOKEN>` (shared secret, env var, compared in constant time). `/internal/*` is not exposed through CORS. The AI service drops `CORS(*)` because it is never called from the browser |
| **User identity** | The AI service never sees the user's JWT. `user_id` is informational (logging, personalisation), and Django has already authorised it |
| **Tracing** | `X-Request-ID` is generated by Django, echoed in every hop and every log line (feeds #27) |
| **Versioning** | Path-versioned (`/v2/chat`, `/internal/v1/…`). The old `/chat` stays until the frontend ships v2, then is removed |
| **Timeouts** | Browser→Django 30 s; Django→AI 25 s; AI→retrieve 3 s (one retry on connect error only). LLM call 20 s |
| **Errors** | JSON `{ "error": { "code": "...", "message": "...", "request_id": "..." } }`. Codes: `ai_unavailable` (503), `ai_timeout` (504), `retrieval_failed` (502), `bad_request` (400), `rate_limited` (429). Django never forwards stack traces to the browser |
| **Rate limits** | Django throttles per user (DRF `UserRateThrottle`, e.g. 20 chats/min) |
| **Payload limits** | `message` ≤ 2,000 chars; `history` ≤ 10 turns; retrieve `k` ≤ 50 |
| **Schemas** | Pydantic models in `ai_service/schemas.py` and DRF serializers in Django; a shared JSON-schema fixture in `Docs/contracts/` is checked by contract tests on both sides (QA, #26) |

## Consequences
- ✅ Prompt size is bounded (≤ 5 listings) whatever the inventory size.
- ✅ Memory is private per user and survives restarts (closes the root cause of #6).
- ✅ Structured `listings` remove brittle tag parsing, and Django's ID hydration blocks invented products.
- ✅ Every hop is traceable and measurable for Phase 2 observability.
- ⚠️ One extra network hop per turn (AI → Django retrieve, ~20–50 ms on the same Render region). Acceptable against the LLM's ~700 ms.
- ⚠️ A circular call path means both services need each other's URL and the shared token. Deploy order: Django first (adds `/internal/*`), then the AI service `/v2`, then the frontend.
- ⚠️ If the AI → Django hop shows up in p95, fall back to Option A or co-locate the retriever.

## Rollout
1. #22: Conversation/Message models. #18: retriever and `/internal/v1/retrieve`.
2. #20: AI `/v2/chat` (rewrite → retrieve → re-rank → LLM) behind the contract tests.
3. Django `AIChatView` switches to v2; the frontend renders `listings` cards and a conversation list.
4. Remove `/chat` v1, the global `chat_memory` and the inventory dump.
