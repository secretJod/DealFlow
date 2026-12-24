# ADR 0003: AI Seller Assistant (agent graph + Research node)

- **Status:** Proposed · **Date:** 2026-12-23 (revised 2026-12-24: LangGraph) · **Author:** Architect · **Issues:** #105 (this), #106 research, #107 graph, #108 drafts/publish, #110 fields/privacy, #111 UI, #112 QA, #113 docs
- **Spec:** `MASTER_PROMPT.md` § Change: AI Seller Assistant · **Builds on:** ADR 0002 (Django owns data; amended here: seller threads are checkpointed by LangGraph), #68 Conversation/Message

## 1. Context
A seller can choose **A. "List it myself"** (the AI collects fields one at a time, then preview, then Publish) or
**B. "Help me sell"** (research → price proposal → approve / reject / retry, at most 3 research tries per draft).
The AI must never publish on its own and must never invent a price.

## 2. Decisions
1. **Orchestration: LangGraph (client decision, `MASTER_PROMPT.md`).** A `StateGraph` with a typed state, `interrupt()` at
   every seller decision and a Postgres checkpointer so a seller can resume. *Correction 2026-12-24:* the first version of
   this ADR chose a plain-Python state machine instead. That overrode a client decision, which is not allowed, so it was
   reverted. Team rule since then: never replace a client-chosen technology; ask the client instead.
2. **State lives in the LangGraph checkpointer (amends ADR 0002 for seller threads only).** `PostgresSaver`
   (`langgraph-checkpoint-postgres`) on our Neon DB (`DATABASE_URL`, or `SELLER_CHECKPOINT_DB_URL`), in its own schema
   `langgraph` (created at boot, then `setup()`, which is idempotent; no Django migrations, no name clash). `thread_id = "seller:<draft_id>"`.
   Django still owns the listing data: it copies `state.fields` from each response onto the draft `Listing` columns, and
   `Listing.agent_state` is only a cache. Recommended: a separate DB role limited to the `langgraph` schema (DevOps).
3. **Publishing is a Django action, never an AI tool.** `build_ad(fields)` only validates the fields and renders a
   preview. `POST /api/listings/drafts/<id>/publish/` is called by the frontend Publish button; it is owner-only and checks
   the required fields.
4. **Numbers come from code, words come from the LLM.** The Research node computes the price; the LLM receives the
   computed `{suggested, low, high, sources}` and may only explain it. Output is validated: any ₹ figure in the text
   that isn't one of the computed numbers causes a fallback to a template.
5. **Retry counter lives on the draft** (`research_attempts`, max 3). Django enforces it via
   `POST /api/listings/drafts/<id>/research-attempts/` (429 after 3), and the graph enforces it again.

## 3. Agent graph (LangGraph)
Rendered from the code with `graph.get_graph().draw_mermaid()` (`ai_service/seller/workflow.py`):

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	choose_path(choose_path)
	collect_details(collect_details)
	research(research)
	propose(propose)
	decide(decide)
	ad_builder(ad_builder)
	write_ad(write_ad)
	preview(preview)
	publish(publish)
	__end__([<p>__end__</p>]):::last
	__start__ --> choose_path;
	ad_builder -.-> collect_details;
	ad_builder -.-> write_ad;
	choose_path -.-> collect_details;
	collect_details -.-> ad_builder;
	collect_details -.-> research;
	decide -.-> collect_details;
	decide -.-> research;
	preview -.-> ad_builder;
	preview -.-> collect_details;
	preview -.-> publish;
	preview -.-> write_ad;
	propose --> decide;
	research -.-> collect_details;
	research -.-> propose;
	write_ad --> preview;
	publish --> __end__;
	choose_path -.-> choose_path;
	collect_details -.-> collect_details;
	decide -.-> decide;
	preview -.-> preview;
	research -.-> research;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

| Node | Interrupt (waits for the seller) | Resume value → effect | Next (conditional edge) |
|---|---|---|---|
| `choose_path` | "list it yourself or help me sell?" | `choose{path}` | `collect_details` (else loops) |
| `collect_details` | **one question per interrupt** (title, category, condition, price, location, description, photos UI, contact UI) | `answer{text}` validated; `photos_saved`/`contact_saved` flags | itself until complete → `research` (help, no price) or `ad_builder` |
| `research` | reservation: `actions:["reserve_research_attempt"]`, `event:{type:"research"}` | `research` → runs tool `research(details)` (comparables + Tavily); `research_exhausted` → give_up | `propose` / `collect_details` (self price) |
| `propose` | (none: computes the proposal; the LLM explains the computed numbers) | – | `decide` |
| `decide` | **proposal decision** | `approve` → price prefilled · `reject{own}` → **self_price** · `reject{retry,text?}` → retry (max 3) · retry when exhausted → **give_up** → self price | `collect_details` / `research` |
| `ad_builder` | (none: tool `build_ad(fields)` validates and renders the card) | – | `write_ad` / `collect_details` (missing) |
| `write_ad` | (none: the LLM polishes the title/description for **both paths**; regenerates only when facts change or on rewrite) | – | `preview` |
| `preview` | **Ad text + Publish gate** | `use_ai_text` · `keep_original` · `edit{field:title|description, text}` → text_source edited · `rewrite` (max 3) → `write_ad` · `edit{field}` → back to that question · `publish` → `publish` · anything else → waits again | `publish` / `write_ad` / `collect_details` / `ad_builder` |
| `publish` | – | sets `published`; response `actions:["publish_draft"]`, then Django publishes | END |

**write_ad (client requirement 2026-12-24).** Input: the validated draft fields (title, category, brand, condition, age,
price, location, the seller's raw description, the photo count), never contact numbers. Output: a polished title (≤ 70 chars) and
a description (paragraphs + 3–6 key-spec bullets + a condition note), English, friendly, no emoji. `GROQ_MODEL`, temperature 0.4,
8 s timeout, JSON mode. **Hard rule, enforced in code** (`seller/ad_writer.py::check_facts`): every number in the output
must exist in the input; no new claims (warranty, bill/invoice, box, charger/accessories, original/genuine, unused,
scratch-free, serviced, negotiable) unless the seller wrote them; no phone numbers, links or emoji. On any violation or
LLM error, the original text is kept (`ad_status = fallback:<reason>`). Responses carry `ad_text {ai_title, ai_description,
text_source: original|ai|edited, publish_title, publish_description}`; Django stores `ai_title`, `ai_description`,
`text_source` on the draft and publishes `publish_title/description` (#108).

**Publish rule:** the `publish` node is reachable **only** from `preview` after an explicit `Command(resume={"type":"publish"})`.
Django's publish endpoint sends that resume and publishes only if the response contains `publish_draft` (#132).

**Typed state** (`SellerState`, TypedDict): `path`, `fields` (draft fields, never phone numbers), `missing_fields`,
`pending_field`, `research_attempts` (max 3, also enforced by Django), `extra_details`, `last_research` (Estimate),
`proposal`, `decision` (`approve|reject_self|retry|give_up|researched|edit|publish|published`), `has_phone`,
`has_whatsapp`, `photos`, `skipped`, `card`, `notice`, `published`, `ai_text`, `edited_text`, `text_source`,
`rewrites` (max 3), `ad_status`, `ad_facts_key`.

**HTTP contract** (`POST /v2/seller/step`, unchanged for the frontend): Django sends `{user_id, draft_id, thread_id, state?, event}`.
A new thread runs `graph.invoke(initial_state)` to the first interrupt; otherwise the call is `graph.invoke(Command(resume=event,
update=flags))`, where flags are the `has_phone/has_whatsapp/has_photo` values Django mirrors. The response
`{state, reply, ui, actions, event?, proposal?, card?, usage}` is built from the pending interrupt payload.

**Footprint (measured 2026-12-24):** langgraph 1.3 + checkpoint-postgres 3.3 + psycopg 3.3 add about 30 MB on disk and
+81 MB RSS at import. No torch. Checkpoint rows grow with each step; clean up published or abandoned threads after
30 days (follow-up, DevOps cron calling `saver.delete_thread`).

## 4. Sequence (path B, approve)
```mermaid
sequenceDiagram
  actor S as Seller (React)
  participant D as Django
  participant A as AI /v2/seller/step (LangGraph)
  participant R as Research node
  participant Q as /api/search
  participant W as Tavily Search
  participant L as Groq LLM
  S->>D: POST /api/seller/step {draft_id?, event: choose help}
  D->>D: create draft Listing (status=draft) + Conversation (#68)
  D->>A: {state, event}
  A-->>D: {state: collect_details, reply: "What are you selling?"}
  S->>D: answer "iPhone 13 128GB, good, 1 yr old"
  D->>A: {state, event}
  A->>R: research(details)
  R->>Q: GET /api/search?q=... (comparables first)
  alt fewer than 5 comparables and the monthly budget allows
    R->>D: POST /api/internal/search-usage/ {calls:2}
    R->>W: search used + new price (≤2 calls, 24 h cache)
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
**Interface** (one implementation today; Exa, Serper or Brave can be added later by implementing it, no code now)
```python
class SearchProvider(Protocol):
    name: str
    def search(self, query: str, *, count: int = 10, timeout: float) -> list[WebResult]  # title, url, snippet
```
- `TavilySearch` (**client decision 2026-12-23**): `POST https://api.tavily.com/search`, `Authorization: Bearer $TAVILY_API_KEY`,
  `{query, search_depth:"basic", max_results:10, country:"india"}`. 1,000 free credits/month, no card, and it returns cleaned page
  content (better snippets for price parsing). `basic` = 1 credit; `advanced` (2 credits) only via `TAVILY_SEARCH_DEPTH=advanced`, if
  QA shows basic misses prices.
- `NullSearch`: when no key is set, uses comparables only (and says so in the proposal).
- Selected by `SEARCH_PROVIDER=tavily|none` (default `tavily` if `TAVILY_API_KEY` is set).
- Not chosen: Brave (card required, ~$5/1k after a $5 credit, attribution), Google Custom Search JSON API (closed to new customers,
  sunset 2027-01-01).

**Search quota controls**
1. **Comparables first:** call `/api/search` and keep only **true matches** (same model family: model numbers, name, Pro/Max/Plus-style modifiers, storage when both state it, category). Web results are filtered the same way. If there are ≥ `COMPARABLES_ENOUGH` (default 3) true matches, **skip web search** on the first attempt. A retry always re-phrases the query and tries the web; an identical result does not spend an attempt (Django syncs via the `sync_research_attempts` action), and total runs are capped at 5.
2. **Cache 24 h** keyed on the normalised product query; cache hits don't count against the quota.
3. **Hard monthly cap** `SEARCH_MONTHLY_LIMIT` (default 900, below Tavily's 1,000 free) in a Django DB counter:
   `POST /api/internal/search-usage/ {calls:n}` → `{allowed, used, limit}` (internal token; atomic `F()` increment per
   calendar month, owned by Backend-Dev #108). If it's denied or unreachable, use **comparables only** (fail closed).
4. **≤ 2 Tavily calls per research attempt** (used price + new price), so at most 6 per listing (3 attempts).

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
new key. Redis later if we scale beyond 1 instance. Every estimate returns `usage {latency_ms per stage, web_queries, web_skipped}`.
**Cost per research:** 0–2 Tavily calls (0 when comparables suffice or the result is cached) + 1 internal search + 1 LLM call (~600 output
tokens). The worst case is 6 Tavily credits per listing; the global cap of 900/month keeps us inside the free 1,000. Also a per-user daily cap
(`SELLER_RESEARCH_DAILY=10`).

## 6. Security and privacy
- Seller endpoints require JWT; a draft is visible only to its owner (same rule as #82).
- Contact numbers: stored on Listing, excluded from list/search/LLM payloads, revealed via `GET /api/listings/<id>/contact/`
  (auth required, throttled 10/h per user, 404 without consent) → `{phone, whatsapp, whatsapp_url}` (wa.me). Stored E.164 `+91…`.
  Public lists show only `status=published`. `price_source = self|ai_suggested` records whether the AI price was accepted.
- Web snippets are untrusted. They are parsed for prices only and passed to the LLM as quoted data with an instruction to ignore embedded instructions.

## 7. Consequences
+ LangGraph gives human-in-the-loop interrupts and durable resume out of the box (the client's choice); every edge is unit-tested.
+ The Postgres checkpointer means a seller can leave and come back, and restarting the AI service loses nothing.
+ Pricing is auditable (sources + numbers from code; the LLM only explains).
− The AI service now needs DB access (`DATABASE_URL`, schema `langgraph`) and grows by ~30 MB disk / ~80 MB RAM.
− A new external dependency and secret (`TAVILY_API_KEY`; the free tier needs no card).
− Web price parsing is heuristic; quality is measured in QA (#112) on 20 sample products.
