# AI Seller Assistant (Phase 2A)

> Status: **Draft**, 2026-12-23. Issue #114. Source of truth for the product rules: `MASTER_PROMPT.md` → "Change: AI Seller Assistant".
> The **API contract in §5 is proposed by Docs-Perf** so that Backend, Frontend and QA have something concrete to work from. Where it differs, **ADR 0003 (Architect) wins**, and this doc gets updated to match.
> Screenshots get added once the seller UI ships (redesign #98/#100/#102 plus the Phase 2A frontend issue).

## 1. What it is

When a user arrives as a **seller**, DealFlow offers two paths:

| Path | Button | What happens |
|---|---|---|
| **A** | "List it myself" | The **AI Ad Builder** asks for each detail one at a time, validates it, shows a preview card, and publishes **only when the seller clicks Publish**. |
| **B** | "Help me sell" | The **Research node** estimates a price from real data, and the AI presents a proposal with a price, a range, the reasons and the sources. The seller approves (→ Ad Builder with the price filled in) or rejects (→ self-pricing, or retry). **Up to 3 research tries per listing.** |

Non-negotiables:
1. **The AI never publishes.** Publishing always takes an explicit seller click (`confirm: true` from an authenticated seller request). The AI service has no credential that can publish.
2. **The LLM never invents the price.** The number comes from comparables, web prices and (later) the price model. The LLM only summarises and explains the figures it was given.
3. **Contact numbers are private by default** (§4).

## 2. Path A: AI Ad Builder

The AI asks one question at a time, in this order. It skips anything already filled (for example a price that came from path B).

| # | Field | Required | Validation (server-side; the AI only re-asks) |
|---|---|---|---|
| 1 | `title` | yes | 5–200 chars |
| 2 | `category` | yes | one of the marketplace categories (the same list search filters use) |
| 3 | `condition` | yes | `new` · `like_new` · `good` · `fair` · `for_parts` |
| 4 | `description` / important details | yes | 20–5000 chars. The AI prompts for specifics by category (km driven, battery health, RAM/SSD, age, bill/warranty) |
| 5 | `price` | yes | INR, > 0, ≤ 99,999,999.99 |
| 6 | `photos` | yes, 1–8 | jpeg/png/webp, size limit as in #80 |
| 7 | `location` | yes | city (free text, normalised) |
| 8 | `phone` | optional | Indian mobile, stored as E.164 `+91XXXXXXXXXX` |
| 9 | `whatsapp` | optional | same format; "same as phone" shortcut |
| 10 | `contact_consent` | required if 8 or 9 is set | checkbox: "Show my number to logged-in buyers" |

If an answer is invalid, the AI gets the server's validation message and asks again in plain language. It never "fixes" a value silently (for example, it won't round a price).
Once all required fields are valid → **Preview** (the card exactly as buyers will see it, with the number masked) → the seller clicks **Publish** → the listing goes live and is embedded for search (#17).

## 3. Path B: Research → proposal loop

```mermaid
stateDiagram-v2
    [*] --> Describe: "Help me sell"
    Describe --> Researching: seller describes product
    Researching --> Proposal: research node returns price + range + sources
    Researching --> ResearchFailed: no usable data / timeout
    ResearchFailed --> Describe: retry (counts as a try)
    ResearchFailed --> AdBuilder: set my own price
    Proposal --> AdBuilder: Approve (price pre-filled)
    Proposal --> Describe: Reject → Retry (tries left > 0)
    Proposal --> AdBuilder: Reject → Set my own details
    Describe --> AdBuilder: 3 tries used → only self-pricing offered
    AdBuilder --> Preview
    Preview --> AdBuilder: edit
    Preview --> Published: seller clicks Publish
    Published --> [*]
```

**Research node inputs → output**

| Source | What | Notes |
|---|---|---|
| (a) DealFlow comparables | pgvector + full-text hybrid search over live listings (same retriever as #18), filtered by category | Gives listing IDs, which are shown as sources |
| (b) Live web prices | **Brave Search API** (Google as the alternative), for new and used market prices | **Only the product description is sent**, never PII (§4.3) |
| (c) Price model | the #24/#25 model once it exists | Optional until it ships |

**Proposal shown to the seller:** suggested price, a low–high range, 2–4 reasons ("3 similar iPhone 13s in Pune listed at ₹38k–₹44k", "new price ₹59,900 on retailer X"), and **clickable sources** (DealFlow listing cards and web URLs). It also shows the tries left, e.g. "Try 2 of 3".

**Retry rules:** the 3 tries are **per draft listing** (orchestrator decision), and a failed research call counts as a try. A retry sends the seller's extra details along with the earlier description. After 3 tries the UI shows only "Set my own price". The server enforces this (409); the UI isn't trusted to.

## 4. Contact privacy rules

Orchestrator default (the client can override it). Each rule is written so QA can test it.

### 4.1 Who sees a number
| Viewer | Sees |
|---|---|
| Anonymous visitor | No number and no "Show number" button. Instead: "Log in to contact the seller" |
| Logged-in buyer | A "Show number" button → reveals phone / WhatsApp, plus a "Chat on WhatsApp" button (`https://wa.me/91XXXXXXXXXX`) |
| The seller | Always sees their own number, and can toggle "Hide my number" at any time |
| Seller with no consent, or number hidden | Nobody sees the number. The button doesn't appear |

### 4.2 How it's served
- Numbers are **never** included in `GET /api/listings/`, `/api/listings/{id}/`, `/api/search` or chat listing cards. They come **only** from the reveal endpoint (§5.4).
- The reveal endpoint is **rate-limited per buyer** (proposed default `CONTACT_REVEAL_RATE=10/hour`) to stop scraping. Each reveal is logged with listing id, buyer id and timestamp, but **not the number**.
- Hiding the number, or withdrawing consent, takes effect immediately on the next reveal call.

### 4.3 Where numbers must never go
- Never into **LLM prompts** (Groq), **web search queries** (Brave/Google), **embeddings** (pgvector) or AI chat replies.
- Never into **logs**: request-body logging must redact `phone` and `whatsapp` (relevant to the #79 JSON logs).
- The Ad Builder collects the number through a **form field, not free chat text**, so it never enters the conversation history. If a seller types a number into chat anyway, the backend strips it before the message is stored or sent to the LLM.

## 5. API contract (proposed: reconcile with ADR 0003)

All endpoints are on Django, need JWT, and are owner-only unless noted. Errors use the ADR 0002 shape `{"error": {"code", "message", "request_id"}}`.

### 5.1 Drafts (both paths)
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/seller/drafts/` | Start a draft `{ "mode": "self" \| "assisted" }` → `201 Draft` |
| GET | `/api/seller/drafts/{id}/` | Current state |
| PATCH | `/api/seller/drafts/{id}/` | Set one or more fields → `200 Draft` or `400` with per-field errors |
| POST | `/api/seller/drafts/{id}/photos/` | multipart `image` (1–8 total) |
| GET | `/api/seller/drafts/{id}/preview/` | The card as buyers will see it (number masked) |
| POST | `/api/seller/drafts/{id}/publish/` | `{ "confirm": true }` → `201 Listing`. `400` if fields are missing; `400` without `confirm` |

`Draft`:
```json
{
  "id": "uuid", "mode": "assisted", "status": "collecting | proposal | ready | published",
  "fields": { "title": "iPhone 13 128GB", "category": "Electronics", "condition": "good",
              "description": "…", "price": null, "location": "Pune",
              "phone_set": true, "whatsapp_set": false, "contact_consent": true, "photos": 2 },
  "missing_fields": ["price"],
  "next_question": "price",
  "research": { "attempts_used": 1, "attempts_left": 2, "last_proposal_id": "uuid" }
}
```
The draft never echoes the number back: it reports `phone_set` / `whatsapp_set` only.

### 5.2 Research and proposals (path B)
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/seller/drafts/{id}/research/` | `{ "details": "extra info for this try" }` → `200 Proposal`. `409 research_limit_reached` after 3 tries. `502/504` on research failure (still counts as a try) |
| POST | `/api/seller/proposals/{pid}/approve/` | Sets `draft.price = suggested_price` → `200 Draft` |
| POST | `/api/seller/proposals/{pid}/reject/` | `{ "next": "retry" \| "self" }` → `200 Draft` |

`Proposal`:
```json
{
  "id": "uuid", "attempt": 1, "attempts_left": 2,
  "suggested_price": 41000, "range": { "low": 37000, "high": 45000 }, "currency": "INR",
  "reasons": ["3 similar listings in Pune at ₹38k–₹44k", "Used market price ~₹40k (2 sources)"],
  "sources": [
    { "type": "dealflow", "listing_id": 123, "title": "Apple iPhone 13 128GB", "price": 40000 },
    { "type": "web", "title": "…", "url": "https://…", "price": 42000 },
    { "type": "model", "name": "price-xgb", "version": "…", "price": 40500 }
  ],
  "usage": { "latency_ms": { "comparables": 0, "web": 0, "model": 0, "llm": 0, "total": 0 },
             "web_queries": 2, "prompt_tokens": 0, "completion_tokens": 0 }
}
```
`usage` is required. It's what the measurement plan reads ([`Docs/metrics/seller-assistant-plan.md`](../metrics/seller-assistant-plan.md)).

### 5.3 Contact settings (seller)
| Method | Path | Purpose |
|---|---|---|
| PATCH | `/api/listings/{id}/contact/` | Owner: `{ "phone"?, "whatsapp"?, "contact_consent"?, "hide_number"? }` → `200` |

### 5.4 Contact reveal (buyer)
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/listings/{id}/contact/reveal/` | Logged-in → `200 { "phone": "+91…", "whatsapp": "+91…", "whatsapp_url": "https://wa.me/91…" }`. `401` anonymous · `404` no consent or hidden · `429` over the rate limit |

POST rather than GET, so browsers, caches and crawlers never fetch numbers by accident.

## 6. Acceptance checklist (for QA)
- [ ] Path A asks one field at a time and re-asks when the server rejects a value.
- [ ] Publish without `confirm: true` → 400. The AI service has no route to publish.
- [ ] Path B proposal shows price, range, reasons and ≥1 source. Every DealFlow source id exists.
- [ ] 4th research call on the same draft → 409. A failed research call uses up a try.
- [ ] Approve → price is pre-filled → preview → publish.
- [ ] Anonymous user gets 401 from reveal. Number hidden or no consent → 404. 11th reveal in an hour → 429.
- [ ] No phone number appears in listing, search or chat payloads, LLM prompts, Brave queries or logs (grep test on captured traffic).

## 7. Screenshots
_To be added when the UI lands: seller entry choice, Ad Builder question, proposal card, "Try 3 of 3", preview, published card with "Show number"._
