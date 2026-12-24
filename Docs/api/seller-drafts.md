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
