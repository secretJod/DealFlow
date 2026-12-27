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

## 8. Amendment 2026-12-27: the "Help me sell" path becomes a web-research agent

**Status:** accepted (client requirement 2026-12-27). LangGraph, Tavily and Groq are kept (client choices).
**Scope:** only the `help` path. The `self` path, `decide`, `write_ad`, `preview` and `publish` keep their contracts.

### 8.1 New help-path graph

```
choose_path ──help──▶ understand ──▶ clarify? ──▶ plan_queries ──▶ web_research ──▶ extract_prices ──▶ combine ──▶ propose ──▶ decide
                      (LLM JSON)    (interrupt,   (LLM, 2-4 q)    (Tavily advanced, (LLM per page,    (web + published
                                     ≤2 questions)                 parallel, cached)  outliers out)     exact listings)
decide ──retry──▶ plan_queries (broader, never same queries; attempts ≤ 3 server-side)
decide ──approve──▶ ad_builder ▶ write_ad ▶ preview ▶ publish   (unchanged)
```

`collect_details` stays for the `self` path and as the fallback when the LLM is down (it asks the old field-by-field questions).

### 8.2 State additions (`SellerState`)

| key | type | written by |
|---|---|---|
| `free_text` | str | the first help message, verbatim (stored only in the checkpoint; never sent to Tavily) |
| `understood` | dict (schema below) | `understand`, seller edits via `{type:"edit_understood", fields:{…}}` |
| `clarify_asked` | list[str] | `clarify` (never asks the same field twice) |
| `queries` / `query_history` | list[str] / list[list[str]] | `plan_queries` |
| `pages` | list[{url,title,content}] | `web_research` (content trimmed to 6 kB/page) |
| `web_prices` | list[PricePoint] | `extract_prices` |
| `estimate` | {low,suggested,high,confidence,reasons[],sources[],missing[]} | `combine` |
| `timings_ms` | dict node→ms | every new node; copied into `proposal.usage.timings_ms` |

**`understood` schema** (Groq JSON mode, validated with pydantic; unknown → null, never guessed):
`category, brand, model, variant, year, age_months, km, usage, condition (new|like_new|good|fair|poor), defects[], city, accessories[], confidence{field:0-1}`.
Mapping rule examples: "some scratch" → condition `good`, defects `["cosmetic scratches"]`; "2 years old" → age_months 24; "mumbai" → city "Mumbai".

### 8.3 Node contracts

1. **understand** (LLM, temperature 0, JSON schema). Merges into `state.fields` (title is built as `brand model variant`). Emits `ui:"understood_card"` with `understood` so the UI shows "Here's what I understood" (editable). No interrupt of its own: the card is shown together with the clarify question or the research progress.
2. **clarify** (interrupt). `CRITICAL = {vehicle:[model, km], phone:[model, storage], laptop:[model], default:[model]}`. Asks only fields in CRITICAL that are null *and* not in `clarify_asked`, **max 2 per turn, max 1 turn**. The question offers choices when the LLM can list them (e.g. "Which Honda model: Shine, Unicorn, Activa, SP 125? And roughly how many km?"). The answer is free text and goes back through `understand` (merge-only). Seller may skip.
3. **plan_queries** (LLM, fallback to templates). 2-4 queries: ≥1 used-price query with city, ≥1 resale/age query, 1 new-price query (depreciation reference). `include_domains` per category: vehicles → olx.in, bikedekho.com, bikewale.com, cardekho.com, carwale.com, droom.in; phones/laptops → olx.in, cashify.in, quikr.com, smartprix.com; furniture → olx.in, quikr.com, pepperfry.com. Retry: attempt N must produce a query set not in `query_history` (broaden: drop city, add year range, drop include_domains).
4. **web_research** (Backend's Tavily client): `search_depth="advanced"`, `include_raw_content=True`, `max_results=5`, queries in parallel (thread pool, 8 s timeout each); if raw content is empty, `/extract` on the top 3 URLs. Cache key `sha256(query+domains+depth)`, TTL 24 h. Budget guard stays: one env var, the existing `SEARCH_MONTHLY_LIMIT` (default 900, Django counter in `listings/search_usage.py`); it now counts **credits**, not calls (advanced search = 2, /extract = 1 per 5 URLs). There is no separate `TAVILY_MAX_MONTHLY`; when exhausted the node returns `pages=[]` with `missing=["web budget exhausted"]` (no crash). **The help path never skips web research** (no `enough_comparables` short-cut).
5. **extract_prices** (LLM over each page, ≤6 kB): returns `[{price, url, title, year, km, condition, kind: used|new}]`. Only prices literally present in the text are accepted (the number must appear in the page string — anti-hallucination check). `kind=new` (on-road/ex-showroom/MRP) goes to the depreciation reference only. Outliers: drop outside 1.5×IQR (≥4 points) or outside 0.4×–2.5× median (fewer points).
6. **combine** (deterministic Python, no LLM): used web prices + **published, exact-match** DealFlow listings (existing `is_match`). Adjustments (documented constants): age vs the comparable's year, condition multiplier (new 1.08, like_new 1.0, good 0.92, fair 0.82, poor 0.6), km band for vehicles, city ±0 by default. Output low/suggested/high (P25/median/P75 after adjustment), `confidence` = high (≥5 points, 2+ sources) / medium (3-4) / low (<3). `reasons` 3-5 bullets referencing the seller's details. If thin, `missing` says exactly what (e.g. "no used Shine prices for 2022-2023 found; only the new ex-showroom price ₹79k").
7. **propose** renders estimate → text + `ui:"price_proposal"` with clickable `sources` (url, title, price, kind). Groq only phrases; numbers come from `combine`.

### 8.4 Retry, budget, latency

* retry → `plan_queries` with `attempt+1`; a fingerprint identical to the last estimate does not spend an attempt (existing rule); `research_attempts ≤ 3` (Django enforces too).
* Target **< 15 s** total: understand ≤1.5 s, plan ≤1 s, web_research ≤8 s (parallel), extract ≤3 s (parallel per page), combine <50 ms. `usage.timings_ms` and `usage.tavily_credits` reported per turn.

### 8.5 Ownership

Architect: this design, review of every PR. Backend: `ai_service/seller/web.py` Tavily advanced/extract client + 24 h cache + budget, Django draft JSON field `understood` (mirrored like `fields`). AI nodes (understand/clarify/plan/extract/combine) are implemented in `ai_service/seller/agent/` against this contract — Backend owns them unless the orchestrator reassigns. Frontend: free-text first box, understood card (editable → `edit_understood`), proposal with source links. QA: Playwright bike example with live Tavily, assert ≥1 web source link. Docs-Perf: feature doc + latency/credits table.

### 8.6 Tests (required before merge)

10 free-text extraction cases (bike, phone, laptop, sofa; Hinglish/typos) with a recorded Groq fixture; mocked Tavily → price extraction + outlier removal + new-price exclusion; retry changes queries; budget exhausted path; clarify never re-asks a provided field; timings present in usage.

### 8.7 Step response contract for the new nodes (Frontend ↔ ai ↔ Django)

* `ui` is **always an object** `{type, …}` (never a bare string).
* `understood` is a **top-level** key of every step response once the understand node has run (`snapshot_response` copies `values.understood`); it is also inside `state.understood`. The UI reads the top-level key only.
* `node` values: `understand` (free-text box; event `{type:"answer", text}`), `clarify` (`ui:{type:"clarify", fields:[…], choices:{field:[…]}}`; event `{type:"answer", text}` or `{type:"skip"}`), then `decide`.
* Proposal: `ui:{type:"price_proposal", low, suggested, high, currency:"INR", confidence, reasons[], sources[{url,title,price,kind}], missing[], options[], attempts_left}`. `snapshot_response` mirrors it (minus `type`) to top-level `proposal`, as today for `type:"proposal"`. The UI reads `step.proposal`.
* `edit_understood` is accepted at `clarify` and `decide`; at `decide` it triggers a fresh research run only when a CRITICAL field changes (does not spend an attempt until the new estimate differs).

## 9. Amendment 2026-12-27 (b): broker-style conversation in `understand` + `clarify`

**Status:** accepted (client: "take the details like a broker does, in natural language"). The help path has no fixed question list; `collect_details` remains only as the LLM-down fallback.

* **Slots** (`state.understood`, superset of §8.2): category, brand, model, variant, year/age_months, condition, defects[], km, storage/specs, accessories[], has_bill, warranty_months, city, reason_for_selling, expected_price. Each slot keeps `{value, confidence, source_turn}` internally; `"unknown"` marks a slot the seller said they don't know.
* **Opening:** one natural prompt, "Tell me about what you're selling: what it is, how old, its condition and where you are." Any language mix is accepted (Hinglish, typos).
* **Every seller message** → `understand` (Groq JSON, merge mode): fill or overwrite slots. **Corrections win** ("actually it's 3 years" overwrites age; the newest turn has priority). "Don't know / pata nahi" → slot = unknown, never asked again, confidence lowered.
* **Broker turn** (`clarify`, interrupt): the reply = acknowledgement of what was heard ("Got it, a 2-year-old Honda in Mumbai with minor scratches.") + at most 2 questions, chosen by **price impact**: CRITICAL fields first (§8.3.2), then ad-value fields (accessories, bill, warranty, reason). Never a known or unknown slot. The LLM phrases the turn; the *choice* of slots is deterministic Python (testable).
* **Stop rule:** stop when every CRITICAL slot is filled or unknown, **or** after 4 follow-up turns, **or** when the seller says "that's all / bas". Then the editable "Here's what I understood" card → research → proposal → photos/contact → write_ad → preview → publish (unchanged).
* The ad writer receives all filled slots (no unknowns, no expected_price, no reason unless the seller wants it in the ad).
* The response keeps the §8.7 contract: `ui:{type:"clarify", fields, choices, ack}`, with `understood` top-level.
* **Tests (QA + unit):** Hinglish "Honda Shine hai, 2 saal purani, thode scratches, Mumbai"; out-of-order details across 3 messages; a correction; a "don't know"; the turn cap of 4; never re-asking a known slot.

### 9.1 Response fields pinned (KB + broker), supersedes the names in ADR 0005 §4
* `proposal.research_path` (mirrored from `ui.research_path`): `"kb"` (knowledge base only), `"web"` (web only), `"mixed"` (KB rows + this turn's web results). The ADR 0005 value `kb_partial` is dropped: if the web fails and KB rows exist, the result is `"kb"` with `confidence:"low"` and a `missing` entry.
* `sources[]`: `{url, title, price, kind, source_name, observed_at (ISO 8601 date), city?}`. `kind` ∈ `market_used | market_new | listing | web_used | web_new`. `source_name` is a display name ("BikeWale"); listings use "DealFlow".
* clarify: `ui:{type:"clarify", ack, fields, choices}`. `choices` may be `{}`, in which case the UI shows the text box only.
* Events: `{type:"answer", text}` for answers and corrections. `{type:"skip"}` = "don't know" for **all fields asked in this turn** (they become `unknown`, never asked again). `{type:"skip", field:"km"}` marks only that field.
* **No estimate:** when nothing usable was found, `low/suggested/high` are `null` and `confidence` is `"none"`, with `missing[]` saying exactly what's absent. The UI shows "I couldn't find enough prices to suggest one yet" plus `missing`, never ₹0.
