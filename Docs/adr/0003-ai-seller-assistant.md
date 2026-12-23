# ADR 0003: AI Seller Assistant (agent graph + Research node)

- **Status:** Proposed · **Date:** 2026-12-23 · **Author:** Architect · **Issues:** #105 (this), #106 research, #107 graph, #108 drafts/publish, #110 fields/privacy, #111 UI, #112 QA, #113 docs
- **Spec:** `MASTER_PROMPT.md` § Change: AI Seller Assistant · **Builds on:** ADR 0002 (stateless AI, Django owns data), #68 Conversation/Message

## 1. Context
A seller can choose **A. "List it myself"** (the AI collects fields one at a time, then preview, then Publish) or
**B. "Help me sell"** (research → price proposal → approve / reject / retry, at most 3 research tries per draft).
The AI must never publish on its own and must never invent a price.

## 2. Decisions
1. **Explicit state machine in plain Python, not LangGraph.** There are eight nodes and one loop. A dict of node handlers
   with a `step(state, event) -> (state, reply)` function is about 200 lines, needs no new dependency, and is fully
   unit-testable. If we later need checkpointing or parallel branches, LangGraph can wrap the same node functions.
2. **The AI service stays stateless (ADR 0002).** Django stores the agent state as JSON on the draft: a `Listing` row with
   `status=draft` and `agent_state` (#108), linked to a `Conversation` (#68). Each user message becomes one `POST /v2/seller/step {state, event}` call. The
   response returns the new state, which Django saves. Every turn is replayable and debuggable from the DB.
3. **Publishing is a Django action, never an AI tool.** `build_ad(fields)` only validates the fields and renders a
   preview. `POST /api/listings/drafts/<id>/publish/` is called by the frontend Publish button; it is owner-only and checks
   the required fields.
4. **Numbers come from code, words come from the LLM.** The Research node computes the price; the LLM receives the
   computed `{suggested, low, high, sources}` and may only explain it. Output is validated: any ₹ figure in the text
   that isn't one of the computed numbers causes a fallback to a template.
5. **Retry counter lives on the draft** (`research_attempts`, max 3). Django enforces it via
   `POST /api/listings/drafts/<id>/research-attempts/` (429 after 3), and the graph enforces it again.

## 3. Agent graph
```
                ┌────────────── reject: "set my own" ─────────────┐
                │                                                 ▼
choose_path ──A──────────────────────────────────────────► collect_details ──► ad_builder ──► preview ──► publish
     │B                                                         ▲   (one field at a time)       │edit      (Django,
     ▼                                                          │                               └──► collect_details   button only)
collect_details(product) ──► research ──► propose ──► decide ──┤approve (price pre-filled)
                                ▲                       │      │
                                └────── retry (attempts<3) ┘      └ research_attempts==3 → only "set my own" is offered
```
| Node | Input event | Does | Next |
|---|---|---|---|
| `choose_path` | `{type:"choose", path:"self"|"help"}` | sets `path` | `collect_details` |
| `collect_details` | `{type:"answer", text}` | validates one field (path A: all `REQUIRED_FIELDS`; path B: title, category, condition + free details), asks for the next missing one | `ad_builder` (A) / `research` (B) |
| `research` | (auto) | tool `research(details)` → `{suggested, low, high, n, sources, missing}` | `propose` |
| `propose` | (auto) | LLM formats the proposal from the numbers | `decide` (waits) |
| `decide` | `{type:"approve"}` / `{type:"reject", choice:"own"|"retry", text?}` | approve: `fields.price = suggested`. retry: merge extra details, `research_attempts += 1` | `ad_builder` / `collect_details` / `research` |
| `ad_builder` | (auto) | tool `build_ad(fields)` → `{ok, errors, card}`; on errors, ask for those fields | `preview` / `collect_details` |
| `preview` | `{type:"edit", field}` / waits for publish | shows the card | `collect_details` / `publish` |
| `publish` | n/a (Django) | `POST /api/listings/drafts/<id>/publish/` → Listing | done |

**Fields:** title, category, condition (`new|like_new|good|fair|poor`), price (INR, > 0), photos (≥1 Cloudinary URL, uploaded by the
frontend), location, phone, whatsapp (Indian mobile `^(\+91)?[6-9]\d{9}$`, optional when it's the same as the phone), `contact_consent` (must be true to show
numbers), description (optional). Phone and WhatsApp numbers are **never** sent to the LLM or to search providers.

**State (JSON on `Listing.agent_state`, status=draft):**
```json
{"node":"decide","path":"help","fields":{"title":"iPhone 13 128GB","condition":"good"},
 "pending_field":null,"research_attempts":1,"last_research":{"suggested":38000,"low":34000,"high":42000,"sources":[...]},
 "version":1}
```

## 4. Sequence (path B, approve)
```mermaid
sequenceDiagram
  actor S as Seller (React)
  participant D as Django
  participant A as AI /v2/seller/step
  participant R as Research node
  participant Q as /api/search
  participant W as Brave/Google
  participant L as Groq LLM
  S->>D: POST /api/seller/step {draft_id?, event: choose help}
  D->>D: create draft Listing (status=draft) + Conversation (#68)
  D->>A: {state, event}
  A-->>D: {state: collect_details, reply: "What are you selling?"}
  S->>D: answer "iPhone 13 128GB, good, 1 yr old"
  D->>A: {state, event}
  A->>R: research(details)
  par comparables
    R->>Q: GET /api/search?q=...
  and web
    R->>W: search "iPhone 13 128GB used price India"
  end
  R-->>A: {suggested 38000, low 34000, high 42000, sources}
  A->>L: explain these numbers (no new numbers)
  A-->>D: {state: decide, reply: proposal card}
  D-->>S: proposal (price, range, why, sources)
  S->>D: approve
  D->>A: {state, event: approve}
  A-->>D: {state: preview, card}
  S->>D: POST /api/listings/drafts/{id}/publish/ (button)
  D->>D: draft.status=published
```

## 5. Research node
**Interface**
```python
class SearchProvider(Protocol):
    name: str
    def search(self, query: str, *, count: int = 10, timeout: float) -> list[WebResult]  # title, url, snippet
```
- `BraveSearch`: `GET https://api.search.brave.com/res/v1/web/search?q=…&country=IN&count=10`, header `X-Subscription-Token: $BRAVE_API_KEY`.
- `GoogleSearch`: Programmable Search JSON API (`GOOGLE_API_KEY`, `GOOGLE_CSE_ID`), the second option. Google has restricted
  this API for new projects, so it's a fallback only.
- `NullSearch`: when no key is set, uses comparables only (and says so in the proposal).
- Selected by `SEARCH_PROVIDER=brave|google|none` (default `brave` if `BRAVE_API_KEY` is set, else `none`).

**Pipeline** `research(details) -> Estimate`
1. **Query:** `"{title} {key specs} used price India"` plus a second query `"{title} price"` for the new price. Never include contact info.
2. **Comparables:** `GET {DJANGO_URL}/api/search?q={title}&limit=20` (existing listing prices; cite as `[listing:ID]`).
3. **Parse INR:** regex for `₹|Rs\.?|INR` followed by a number, and Indian grouping `1,23,456`, `45k`, `1.2 lakh`. Ignore numbers without a currency
   marker, ranges ("EMI ₹2,000/month", "/mo", "off", "save") and values outside `[100, 1e8]`.
4. **Outliers:** pool the prices (comparables weighted ×2 as our own market), drop values outside `[Q1 − 1.5·IQR, Q3 + 1.5·IQR]`, and if n ≥ 4, also drop
   anything > 3× or < ⅓ of the median.
5. **Combine:** `suggested = median`, `low = Q1`, `high = Q3` (rounded to ₹100); adjust for condition (`new 1.0, like_new 0.9, good 0.8, fair 0.65, poor 0.5`)
   applied **only** to new-price web results. Need n ≥ 3, otherwise return `confidence: "low"` and the `missing` details to ask for.
6. **Sources:** up to 5 (title, url or `listing:ID`, price) that survived outlier removal.
7. **Missing details** (asked on retry): storage/variant, age, condition, accessories/box, and the brand when it's unknown. These are derived from which keys are absent.

**Budgets:** research ≤ 6 s total (web 4 s per call, comparables 3 s, run in parallel); LLM proposal ≤ 8 s (reuses the #62 deadline
helper); the whole step stays inside the AI deadline of 22 s < Django's 25 s.
**Caching:** in-process TTL cache (24 h, 512 entries) keyed on `provider + normalised query`; retries with new details produce a
new key. Redis later if we scale beyond 1 instance.
**Cost per research:** ≤ 2 web calls + 1 internal search + 1 LLM call (~600 output tokens). Paid search API calls need a
client-approved budget (Brave bills per 1k requests; check current pricing). Cap: 3 tries per draft × 2 calls = 6 calls per listing
at most; add a per-user daily cap (`SELLER_RESEARCH_DAILY=10`).

## 6. Security and privacy
- Seller endpoints require JWT; a draft is visible only to its owner (same rule as #82).
- Contact numbers: stored on Listing, excluded from list/search/LLM payloads, revealed via `GET /api/listings/<id>/contact/`
  (auth required, throttled 10/h per user, 404 without consent) → `{phone, whatsapp, whatsapp_url}` (wa.me). Stored E.164 `+91…`.
  Public lists show only `status=published`. `price_source = self|ai_suggested` records whether the AI price was accepted.
- Web snippets are untrusted. They are parsed for prices only and passed to the LLM as quoted data with an instruction to ignore embedded instructions.

## 7. Consequences
+ No new heavy dependency; deterministic, tested transitions; pricing is auditable (sources + numbers from code).
+ Django holds all state, so scaling or restarting the AI service loses nothing.
− A search API is a new paid dependency with a new secret (client decision: budget and key).
− Web price parsing is heuristic; quality is measured in QA (#112) on 20 sample products.
