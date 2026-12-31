# AI Seller Assistant: drafts, publish, step proxy (#108, ADR 0003)

All endpoints need JWT. Another user's draft is a **404**.

| Method | Path | What it does |
|---|---|---|
| GET / POST | `/api/listings/drafts/` | List my drafts / create one (every field optional) |
| GET / PATCH / DELETE | `/api/listings/drafts/<id>/` | Field-by-field edit (JSON or multipart). Same validation as listings: price > 0, Indian mobile → E.164, choices, and images through the upload validator (#80). The owner can read back their own `phone` and `whatsapp`. `missing_for_publish` lists what's still needed. |
| POST | `/api/listings/drafts/<id>/publish/` | **Explicit** publish (the Publish button only). 400 `{error:{code:"incomplete", missing:[...]}}` until title, category, condition, price, location, image and phone are set. For an **AI-assisted draft** (it has `agent_state`), Django first resumes the LangGraph thread with `{type:"publish"}` and publishes only if the response's `actions` include `publish_draft`. Otherwise 409 `not_ready` with the assistant's `reply`; if the AI is unreachable, 503 `ai_unavailable` (retryable). Drafts filled in by hand publish directly. Returns the public listing (no numbers). |
| POST | `/api/listings/drafts/<id>/research-attempts/` | Takes one price-research attempt, atomically. `{research_attempts, remaining, max:3}`; 429 `research_exhausted` after 3. |
| POST | `/api/seller/step` | `{draft_id?, event}` → AI `/v2/seller/step`. Creates the draft on the first call. Response: `{draft_id, node, reply, card, proposal, actions, draft}`. Throttled at `SELLER_STEP_RATE` (30/min). |
| POST | `/api/internal/search-usage/` | AI only (`Authorization: Bearer $INTERNAL_API_TOKEN`). `{calls:1..3}` → `{allowed, used, limit}`. An atomic per-month counter, `SEARCH_MONTHLY_LIMIT` (default 900). Denies when used + calls > limit; fails closed when no token is set. |

## Step proxy rules
- **LangGraph (client decision):** the AI keeps graph state in a Postgres checkpointer (schema `langgraph`) on thread `seller:<draft_id>`. Django sends `thread_id` with every call. `agent_state` is only a cache/snapshot used to copy fields onto Listing columns.
- The AI receives `{user_id, draft_id, state, event}`. `state` is the saved `agent_state` plus DB facts (`research_attempts`, `fields.has_phone`, `has_whatsapp`, `has_photo`).
- **Phone and WhatsApp numbers never reach the AI** and are stripped from `agent_state` even if the AI echoes them. The frontend PATCHes them straight to the draft.
- Fields the AI returns in `state.fields` are applied only for title, description, category, location, condition, brand, age_months, price and price_source, and only if they validate. The AI can never set status, consent or numbers, and can never publish.
- Research attempts (agreed with the Architect, PR #133):
  - Only an incoming `{type:"research"}` takes an attempt. A reject/retry never does by itself, because the graph may first ask for missing details.
  - If the AI's response carries `event:{type:"research"}`, or the action `reserve_research_attempt`, Django takes an attempt and calls the AI once more with `research` (or `run_research` for the action).
  - When none are left, the AI gets `{type:"research_exhausted"}`.
  - An attempt is refunded if the AI call fails.
- The response also passes through `ui`, `usage` and `request_id`. UI events such as `contact_saved{phone:bool, whatsapp:bool}` pass through unchanged (booleans only, never numbers).
- Errors: 504 `ai_timeout` and 503 `ai_unavailable`, each with a friendly `reply`. The timeout comes from `AI_CHAT_TIMEOUT_SECONDS` (25).

## AI-written ad (#145, client requirement 2026-12-24)
The LangGraph `write_ad` node (AI service) writes a polished title (≤ 70 chars) and description in both seller paths. Django stores:

| Field | Who writes it | Notes |
|---|---|---|
| `title`, `description` | seller (form PATCH, the collect step, or the preview `edit{field,text}` event) | The seller's own text until publish. An `edit` event via `/api/seller/step` is stored here with phone numbers hidden (`[number hidden]`) and sets `text_source=edited`. |
| `ai_title` (≤ 70), `ai_description` | **AI only**, via `state.fields` on `/api/seller/step` | Read-only for clients. |
| `text_source` | **AI / step proxy only** | `original` \| `ai` \| `edited`. The preview buttons are graph events (use_ai_text, keep_original, edit, rewrite): **one write path**, no direct PATCH. `ai` is refused if there's no AI text. |
| `original_title`, `original_description` | Django at publish | The seller's wording, kept when the AI text is applied. |

**Publish:** AI-assisted drafts use the graph's `ad_text.publish_title` / `publish_description` from the publish response; manual drafts use `text_source`. With AI text, the AI text becomes the public title/description and the seller's text moves to `original_*`. **No-new-facts guard:** every number in the AI text must appear in the seller's input (text, price, age, brand, location, category; `38,000` = `38000`). If not, Django logs it, publishes the seller's original text and sets `text_source=original`. This backs up the same check in `write_ad`.

**Phone scrub:** every text value in a step event (answers, edits) has Indian mobile numbers replaced with `[number hidden]` before it reaches the AI or is stored.

## Contact step contract (S1e)

1. The UI saves numbers on the draft: `PATCH /api/listings/drafts/<id>/ {phone, whatsapp, contact_consent: true}`.
2. Then it sends the step event `{"type": "contact_saved", "phone": true, "whatsapp": false}`. Values are **booleans**; a non-boolean value (e.g. a string number) is dropped by the privacy guard and never reaches the graph. A missing key keeps what Django mirrored (step 3).
3. Django also mirrors `state.fields.has_phone` / `has_whatsapp` (true only when `contact_consent` is set and a number exists) on every step.
4. The graph's contact field is satisfied when `has_phone or has_whatsapp`. A `contact_saved` without keys keeps the mirrored values and never resets them to false.
