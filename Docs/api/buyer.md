# Buyer deal agent: Django endpoints (ADR 0006 §3, #200)

## POST /api/buyer/step (login required, `BUYER_STEP_RATE` 30/min)
Request: `{session_id?, event}`. Event types: `start`, `answer{text}`, `skip{field?}`, `refine{text}`, `save{listing_id}`, `unsave{listing_id}`, `contact{listing_id}`.

- Without `session_id`, Django creates a `BuyerSession` and returns its id at the top level. The LangGraph thread is `buyer:<session_id>`.
- Phone numbers are scrubbed from the event text before it reaches the AI.
- `save` and `unsave`:
  - Django writes `SavedListing`. The listing must be published and not the buyer's own: a draft or unknown listing → 404, your own listing → 400.
  - The response has the same `ui` from the AI, plus `notice` and `state.buyer.saved_ids` (the DB is authoritative).
- `contact` returns only a `notice`. The number is revealed only by `GET /api/listings/<id>/contact/` (consent and rate limit). The response never carries a number.
- Any deal whose `listing_id` is not a published listing is dropped from `ui.deals` (never invent listings).

Response: `{session_id, state, reply, ui, notice, usage, request_id}`. Errors: 400, 401, 404, 503 `ai_unavailable`, 504 `ai_timeout` (error responses also carry `session_id`).

Django → AI service: `POST {FLASK_AI_URL}/v2/buyer/step` with `{user_id, session_id, thread_id, state:{...,saved_ids}, event}` and the internal bearer token.

## GET /api/internal/buyer/search (internal token only; the gateway returns 404 for it)
Query: `q, category, budget_min, budget_max, condition_min (poor|fair|good|like_new|new), city, exclude_owner, limit (≤30)`.

- Published listings only, ranked by hybrid search (pgvector + full text, RRF). With no `q`, the newest come first.
- Price ≤ `budget_max × 1.1`. Condition ≥ `condition_min`. City is a substring match.
- Rows: `listing_id, title, price, category, brand, condition, age_months, city, image, created_at, score, same_city, distance_km (null: no coordinates yet)`. Rows never include contact fields.

## GET /api/buyer/saved/ · DELETE /api/buyer/saved/<listing_id>/
List or remove the logged-in user's saved published listings.
