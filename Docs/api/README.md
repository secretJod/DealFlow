# DealFlow API: baseline (v1)

> This documents the API **exactly as it behaves on `main` @ `94da315`**, before the DealFlow 2.0 rebuild (Phase 0, issue #11).
> Every status code and response body below was observed against a local run on 2026-12-06 (see [`Docs/metrics/baseline.md`](../metrics/baseline.md) for the setup).
> Postman collection: [`Docs/postman/DealFlow-baseline.postman_collection.json`](../postman/DealFlow-baseline.postman_collection.json).

## Overview

| Service | Default URL | Who calls it |
|---|---|---|
| Django REST API | `http://127.0.0.1:8000` | Frontend, Postman |
| Flask AI service | `http://127.0.0.1:5001` (`FLASK_AI_URL`) | Django only (internal) |

**Auth.** JWT via SimpleJWT. Send `Authorization: Bearer <access>`. The access token lasts **60 min** and the refresh token **1 day**.
**Format.** JSON, except `POST /api/listings/`, which needs `multipart/form-data` when you upload an image.
**Pagination.** None. `GET /api/listings/` returns every listing.

## Endpoint summary

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/register/` | none | Create a user |
| POST | `/api/token/` | none | Log in and get access and refresh tokens |
| POST | `/api/token/refresh/` | none | Get a new access token |
| GET | `/api/listings/` | none | List all listings |
| POST | `/api/listings/` | JWT | Create a listing (the owner is the caller) |
| GET | `/api/listings/{id}/` | none | Get one listing |
| PUT / PATCH | `/api/listings/{id}/` | JWT ⚠️ | Update a listing (see known issues) |
| DELETE | `/api/listings/{id}/` | JWT ⚠️ | Delete a listing (see known issues) |
| POST | `/api/ai/chat/` | none | Chat with the AI assistant |
| GET | `/admin/` | Django session | Django admin (not part of the public API) |
| POST | `:5001/chat` | none | **Internal** Flask endpoint called by Django |

---

## Auth

### `POST /api/register/`
```json
{ "username": "alice", "password": "s3cret-pass" }
```
| Status | Body |
|---|---|
| 201 | `{"message": "User created successfully"}` |
| 400 | `{"error": "Username and password required"}` (a field is missing) |
| 400 | `{"error": "This username is already taken."}` |

Email is **not** collected, so `seller_email` is `""` for users who registered through the API. There is no password-strength validation.

### `POST /api/token/`
```json
{ "username": "alice", "password": "s3cret-pass" }
```
| Status | Body |
|---|---|
| 200 | `{"refresh": "<jwt>", "access": "<jwt>"}` |
| 401 | `{"detail": "No active account found with the given credentials"}` |

### `POST /api/token/refresh/`
```json
{ "refresh": "<jwt>" }
```
200 → `{"access": "<jwt>"}`. 401 if the refresh token is invalid or expired.

---

## Listings

### Listing object
```json
{
  "id": 1,
  "owner": "alice",               // read-only, owner's username
  "seller_email": "a@x.com",      // read-only, owner's email ("" if none)
  "title": "iphone",              // required, max 200
  "description": "…",             // required
  "image": "https://…/listing_images/phone.jpeg", // optional, null if none
  "price": "40000.00",            // required, decimal string, max 10 digits / 2 dp
  "category": "Electronics",      // required, free text, max 100
  "location": "mumbai",           // required, free text, max 100
  "created_at": "2026-02-11T13:54:37.195000-06:00" // read-only
}
```

### `GET /api/listings/`
Public. Returns a **JSON array of all listings** in id order, with no pagination, filtering or search (the frontend filters on the client side).

### `POST /api/listings/`
JWT required. Send `multipart/form-data` with `title`, `description`, `price`, `category`, `location` and optional `image` (file).
| Status | Body |
|---|---|
| 201 | Listing object |
| 400 | Field errors, e.g. `{"price": ["This field is required."], …}` |
| 401 | `{"detail": "Authentication credentials were not provided."}` |

### `GET /api/listings/{id}/`
Public. 200 → Listing object. 404 → `{"detail": "No Listing matches the given query."}`

### `PUT | PATCH /api/listings/{id}/` and `DELETE /api/listings/{id}/`
JWT required. PATCH takes any subset of the writable fields. 200 (PUT/PATCH), 204 (DELETE), 401 without a token, 404 for an unknown id.

---

## AI chat

### `POST /api/ai/chat/` (contract v2, #20 / ADR 0002)
**JWT required** (`Authorization: Bearer <access>`), per ADR 0002 §1. Rate limit: 20 requests/min per user (`AI_CHAT_RATE`).
```json
{ "message": "road bike under 15k in Pune", "conversation_id": "optional, opaque string" }
```
| Status | Body |
|---|---|
| 200 | `{"conversation_id": "user:17", "intent": "product_search", "reply": "This Trek [listing:41] is ₹12,500 …", "cited_listing_ids": [41], "listings": [{"id": 41, "title": "…", "price": "12500.00", "image_url": "…", "location": "Pune", "category": "Bikes"}], "price_estimate": null}`. `price_estimate` is `{low, mid, high, currency, n, comparable_ids, source}` for `selling_help`, otherwise `null`. `cited_listing_ids` are the valid, existing ids the reply cites, in citation order (#73). |
| 400 | `{"error": {"code": "bad_request", …}}`: empty message |
| 401 | not logged in (standard DRF `{"detail": …}`) |
| 429 | rate limit exceeded (DRF `{"detail": …}`, `Retry-After` header) |
| 502 / 503 / 504 | `{"reply": "Sorry, I'm taking longer than usual…", "error": {"code": "retrieval_failed" \| "ai_unavailable" \| "ai_timeout", "message": "…", "request_id": "…", "retryable": true}}`. Show `reply` in the chat bubble (#74). The timeout is `AI_CHAT_TIMEOUT_SECONDS` (default 25). |

`reply` cites listings as `[listing:ID]`. `listings` holds the cited listings in citation order, loaded from the DB (IDs that don't exist are dropped). The UI renders cards from `listings`. There is no more `PRODUCT_ID:` tag.

How it works: Django → Flask `POST /v2/chat {user_id, conversation_id, message}` → intent (Semantic Router). For `product_search`, Flask calls Django `GET /api/search?q=…&limit=30` (hybrid, #18), re-ranks the 30 candidates with the cross-encoder `cross-encoder/ms-marco-MiniLM-L-6-v2`, and puts only the **top 5** into the Groq prompt. Citations to listings outside that top 5 are stripped before the reply is returned.

### Internal: Flask `POST :5001/v2/chat`
Headers: `X-Request-ID` (optional), `Authorization: Bearer $INTERNAL_API_TOKEN` (required only when the env var is set).
```json
{ "user_id": 17, "conversation_id": "user:17", "message": "…", "history": [{"role": "user", "content": "…"}] }
```
`history` is optional: until #22 lands, Flask keeps the last 10 messages per `conversation_id` in memory.
→ `{"request_id", "conversation_id", "intent", "reply", "cited_listing_ids": [41], "retrieved_listing_ids": [41, 57, …], "usage": {"model", "prompt_tokens", "completion_tokens", "latency_ms": {"candidates", "retrieve", "rerank", "llm", "total"}}}`.
Errors: `{"error": {"code", "message", "request_id"}}` with 400 / 401 / 502 / 503.

Env (AI service): `DJANGO_URL` (default `http://127.0.0.1:8000`), `RAG_RETRIEVE_K`=30, `RAG_TOP_N`=5, `RERANK_MODEL`, `RAG_SEARCH_TIMEOUT`=3 s, `RAG_WARMUP`=true (load the re-ranker at boot), `INTERNAL_API_TOKEN`.

---

## Known issues found while documenting (baseline)

| # | Issue | Impact |
|---|---|---|
| 1 | **No ownership check** on `PUT/PATCH/DELETE /api/listings/{id}/`. Any logged-in user can edit or delete anyone's listing (verified: user B changed user A's price and got 200). | Security, high |
| 2 | `main` does not boot: `backend/src/listings/views.py` line 2 is a bare `import` (it should be `import os`, a regression from `6233020`), and `settings.py` has no `TEMPLATES` (`admin.E403`). | Every endpoint is down |
| 3 | `UserProfileView` (my listings) exists, but no URL routes to it, so `/api/profile/` returns 404. | Missing feature |
| 4 | `/api/ai/chat/` has no auth and sends the full inventory on every call. Flask chat memory is global and shared by all users. | Privacy, cost, latency (roadmap Phase 0/1) |
| 5 | `GET /api/listings/` is unpaginated. | Payload grows with inventory |
| 6 | `backend/pyproject.toml` is missing dependencies that `requirements.txt` has (e.g. `dj-database-url`), so `uv sync` alone cannot run the app. | Dev setup |
