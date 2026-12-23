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
| GET | `/api/search` | none | Hybrid search: semantic + full-text, with filters (#18) |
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

## Search

### `GET /api/search` (#18)
Public (no auth; an invalid token is ignored). Also served at `/api/search/`.

| Param | Required | Notes |
|---|---|---|
| `q` | yes | Free text, ≤300 chars. Supports web-search syntax for the full-text leg (`"exact phrase"`, `-exclude`, `or`) |
| `limit` | no | 1–50, default 20 |
| `category` | no | Exact match, case-insensitive |
| `min_price` / `max_price` | no | Inclusive, ≥0. `min_price` must be ≤ `max_price` |
| `location` | no | Partial match, case-insensitive (`pun` matches `Pune`) |

Header `X-Request-ID` (optional) is logged and echoed back in the response.

**200**, best first:
```json
{"results": [{"id": 7, "title": "Road bike", "description": "full text…", "price": "300.00",
              "category": "Sports", "location": "Pune",
              "image": "https://res.cloudinary.com/…", "image_url": "https://res.cloudinary.com/…",
              "owner": "seller", "created_at": "2026-12-09T10:00:00Z", "score": 0.032787}],
 "count": 1}
```
- `image` and `image_url` are the same absolute URL, or `null`.
- `score` is the Reciprocal Rank Fusion score.

**400**: validation errors (missing `q`, `limit` out of range, negative price, `min_price > max_price`).

**How it ranks:**
- The same filters are applied in SQL to two retrievers, each returning up to 100 candidates:
  1. pgvector cosine distance on the listing embeddings (bge-small query vector, HNSW index; see [embeddings.md](../embeddings.md));
  2. Postgres full-text (`websearch_to_tsquery` on a generated `tsvector` with a GIN index; title > category > description > location).
- The two rankings are merged with RRF: `score = Σ 1/(60 + rank)`. A listing found by both retrievers ranks above one found by only one.
- If the embedding model is unavailable, search falls back to full-text only and still returns 200.

---

## AI chat

### `POST /api/ai/chat/`
Public (no auth).
```json
{ "message": "show me phones" }
```
| Status | Body |
|---|---|
| 200 | `{"reply": "<markdown text>", "intent": "product_search" \| "selling_help" \| "policy_search" \| null}` |
| 500 | `{"reply": "The AI is currently resting. Please ensure the AI service is running on port 5001."}`, returned for **any** failure: Flask down, Groq error, or a timeout over 10 s |

How it works today: Django loads **every** listing, formats it as one text line (id, title, price, description, location, image URL), and POSTs `{message, inventory}` to Flask. Flask classifies the intent with Semantic Router, calls Groq (model from `GROQ_MODEL`, default `openai/gpt-oss-120b`; `llama-3.3-70b-versatile` was retired by Groq, see #45), and returns the reply. For a product the user wants to buy, the reply ends with `PRODUCT_ID: <id>`, which the frontend turns into a Buy button.

### Internal: Flask `POST :5001/chat`
```json
{ "message": "…", "inventory": "ID: 1 | Product: … \n …" }
```
→ `{"reply": "…", "intent": "…"}`. On error → 500 `{"reply": "I'm having a brain freeze!", "error": "…"}`.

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
