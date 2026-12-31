# AI Seller Assistant (Phase 2A)

> Status: **Draft**, 2026-12-23. Issue #114. Source of truth for the product rules: `MASTER_PROMPT.md` → "Change: AI Seller Assistant".
> Architecture and API contract: **[ADR 0003](../adr/0003-ai-seller-assistant.md)** (Architect, PR #122). §5 below summarises it; if the two ever differ, the ADR wins.
> Web search provider: **Tavily** (client decision 2026-12-23).
> Screenshots get added once the seller UI ships (redesign #98/#100/#102 plus the Phase 2A frontend issue).

## 1. What it is

When a user arrives as a **seller**, DealFlow offers two paths:

| Path | Button | What happens |
|---|---|---|
| **A** | "List it myself" | The **AI Ad Builder** asks for each detail one at a time, validates it, shows a preview card, and publishes **only when the seller clicks Publish**. |
| **B** | "Help me sell" | The **Research node** estimates a price from real data, and the AI presents a proposal with a price, a range, the reasons and the sources. The seller approves (→ Ad Builder with the price filled in) or rejects (→ self-pricing, or retry). **Up to 3 research tries per listing.** |

Non-negotiables:
1. **The AI never publishes.** Publishing is a Django action (`POST /api/listings/drafts/{id}/publish/`, owner-only, required fields checked) that only the frontend Publish button calls. `build_ad` in the AI service only validates and previews. It has no tool that publishes.
2. **The LLM never invents the price.** The number comes from comparables, web prices and (later) the price model. The LLM only summarises and explains the figures it was given.
3. **Contact numbers are private by default** (§4).
4. **AI-written ad text never adds facts.** `write_ad` may polish wording but can't add numbers, specs or claims the seller didn't give. Code checks this, and on any violation the seller's original text is used (§2.1).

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
Once all required fields are valid → **write_ad** polishes the title and description (§2.1) → **Preview** (the card exactly as buyers will see it, with the number masked) → the seller picks the text and clicks **Publish** → the listing goes live and is embedded for search (#17).

### 2.1 AI ad text (`write_ad`, client requirement 2026-12-24)

This runs on **both paths**, after the fields are validated and before the preview.

| | |
|---|---|
| **Input** | Validated fields: title, category, brand, condition, age, price, location, the seller's own description, photo count. **Never contact numbers.** |
| **Output** | A title of ≤ 70 chars, plus a description (short paragraphs, 3–6 key-spec bullets, a condition note). English, friendly, no emoji |
| **Model** | `GROQ_MODEL`, JSON mode, `AD_WRITER_TEMPERATURE=0.4`, `AD_WRITER_TIMEOUT_SECONDS=8` |
| **"No new facts" rule** (`seller/ad_writer.py::check_facts`) | Every number in the output must appear in the input. No new claims (warranty, bill/invoice, box, charger/accessories, original/genuine, unused, scratch-free, serviced, negotiable) unless the seller wrote them. No phone numbers, links or emoji |
| **On violation or LLM error** | The original text is kept and `ad_status = fallback:<reason>`. Publishing still works |
| **Regenerates** | Only when a fact changes, or when the seller asks for a rewrite |

**Preview choices** (resume events at the preview interrupt):

| Event | Effect | `text_source` |
|---|---|---|
| `use_ai_text` | Publish the AI title and description | `ai` |
| `keep_original` | Publish the seller's own text | `original` |
| `edit {field: "title" \| "description", text}` | Seller edits the text by hand. Phone numbers in edits are refused | `edited` |
| `rewrite` | New AI text. **Max 3**, after which the button is hidden | `ai` |
| `publish` | The only way to reach the publish node, and only from preview | – |

The response carries `ad_text {ai_title, ai_description, text_source, publish_title, publish_description}`. Django stores `ai_title`, `ai_description` and `text_source` on the draft and publishes `publish_title` / `publish_description` (#108).

## 3. Path B: "Help me sell", a web-research agent (client requirement 2026-12-27)

> The seller types **one free-text message**. The agent understands it, asks only what's critical, researches the web (search **and** reading the pages), and proposes a price with its reasons and source links. It's built as LangGraph nodes inside the existing seller graph, using LangGraph, Tavily and Groq (all client decisions). The design is [ADR 0003 §8](../adr/0003-ai-seller-assistant.md) (Architect), and this section follows it; if they differ, the ADR wins. Docs issue: #170.

**Example.** The seller types "my bike honda 2 years old some scratch mumbai". The agent replies with "Here's what I understood: Bike · Honda · ~2 years · good, cosmetic scratches · Mumbai", then asks "Which Honda model: Shine, Unicorn, Activa, SP 125? And roughly how many km?" The seller answers "shine, 18000 km". The agent searches the web, reads 3–5 pages, and proposes a range, a suggested price and a confidence level, with 3–5 reasons and the links.

```mermaid
stateDiagram-v2
    [*] --> Understand: free text ("Help me sell")
    Understand --> Clarify: an important slot is missing (1–2 questions)
    Clarify --> Understand: seller answers / corrects / "don't know" (≤ ~4 turns)
    Understand --> KBLookup: enough for a price → "Here's what I understood"
    KBLookup --> Combine: ≥ N fresh matches ("From our market data")
    KBLookup --> PlanQueries: not enough → web ("Searched the web now")
    PlanQueries --> WebResearch: 2–4 queries (+ 1 new-price query)
    WebResearch --> ExtractPrices: page text (Tavily advanced + raw content / extract)
    ExtractPrices --> Combine: used prices + new-price reference, outliers removed
    Combine --> Propose: low/suggested/high, confidence, missing[]
    Propose --> Proposal: range + confidence + reasons + sources
    Proposal --> AdBuilder: Approve (price + understood details pre-filled)
    Proposal --> PlanQueries: Retry → NEW/broader queries (tries left > 0)
    Proposal --> AdBuilder: Set my own price
    AdBuilder --> WriteAd
    WriteAd --> Preview
    Preview --> Published: seller clicks Publish
    Published --> [*]
```

| Node | Type | What it does | Rules |
|---|---|---|---|
| `understand` | LLM, JSON schema, **every message** | Talks like a **broker**. It opens with "Tell me about what you're selling", and the seller answers in free text, in any order or length, in Hinglish or mixed language ("Honda Shine hai, 2 saal purani, thode scratches, Mumbai"). A structured slot state is filled from **every** message: `category, brand, model, year/age, condition + defects, km/storage/specs, accessories/bill/warranty, city, reason, expected price`. | Acknowledges what it heard ("Got it, a 2-year-old Honda in Mumbai with minor scratches"). Handles **corrections** ("actually it's 3 years" overwrites the slot) and **"don't know"** (the slot is skipped and confidence goes down). Missing values are `null`, never guessed. |
| `clarify` | interrupt, conversational | Follow-ups like a broker: **1–2 at a time**, only for slots that are missing **and** matter for the price or the ad. Price-critical slots come first (vehicle → model, km; phone → model, storage; other → model). | Never re-asks a known fact. Stops when there's enough for a good price, **at most about 4 follow-up turns**. It then shows the editable **"Here's what I understood"** card. |
| `plan_queries` | LLM | 2–4 specific queries, e.g. "Honda Shine 2023 used price Mumbai", plus **one new-price query** for depreciation | Uses `include_domains` for Indian marketplaces/reviews when the category fits (OLX, BikeDekho, BikeWale, CarDekho, Cashify, Quikr). A retry **must** produce different or broader queries. |
| `kb_lookup` | Postgres + pgvector | **Knowledge base first:** looks for ≥ N **fresh** (≤ 30 days) close matches in [`market_price`](market-knowledge-base.md) (same brand + model, similar age and condition, same city or state) | If found, the proposal uses them and says **"From our market data"**, at 0 Tavily credits. If not, the agent goes to `plan_queries` → `web_research`. |
| `web_research` | Tavily | `search_depth="advanced"` + `include_raw_content` (or `/extract` on the top 3–5 URLs). This is the "crawl". Queries run **in parallel**. | 24 h cache per query. Monthly budget guard (`SEARCH_MONTHLY_LIMIT` (900 credits)). The Help path **always** searches the web (no `enough_comparables` skip). |
| `extract_prices` | LLM | Pulls concrete prices from the page text, each with URL, title and any stated year/km/condition | New / on-road prices are **not** in the used set; they're used only as the depreciation reference. A price is accepted only if the number literally appears in the page text (anti-hallucination). Outliers: outside 1.5×IQR (≥ 4 points), or outside 0.4×–2.5× the median. |
| `combine` | Python, no LLM | Merges web prices with **published, exact-match** DealFlow listings and adjusts for age, condition (like_new 1.0 · good 0.92 · fair 0.82 · poor 0.6), km band and city | low/suggested/high = P25/median/P75. Confidence: high ≥ 5 points from 2+ sources, medium 3–4, low < 3 |
| `propose` | LLM phrases only | Renders the estimate. **The numbers come from `combine`**, not the LLM | Output: low–suggested–high, a confidence level, 3–5 reasons that use the seller's details ("2 years old, minor scratches → about 8% below a clean example"), and clickable sources. If the data is thin, it says **exactly what's missing**. "Not enough data" alone isn't allowed. |

**Retry rules:** the 3 tries per draft are unchanged. Django enforces the cap (`429` from `/research-attempts/`) and the graph checks it again. Each retry re-runs `plan_queries` with different or broader queries, so it never returns the same result set.

**Path shown and flywheel:** the proposal shows **"From our market data"** or **"Searched the web now"**, plus a source link and a date for every data point. Every web result is also written to `market_price`. DealFlow's own listings count only if they're **published and an exact match**.

**After the proposal:** photos/contact → `write_ad` → preview → publish.

**Ad writer:** `write_ad` gets the **full understood slots** (model, age, km, condition, defects, accessories, city), not just the title, so the description is rich. The no-new-facts rule (§2.1) still applies, checked against those details.

**Privacy:** only product details go to Groq and Tavily. Contact numbers, names and emails never do (§4.3).

**Web search budget (Tavily guardrails, Help path):**
| Guardrail | Value |
|---|---|
| Depth | `advanced` (2 credits per search) with raw content. If `/extract` is used instead, it's billed separately (see the [measurement plan](../metrics/seller-assistant-plan.md#5-cost-formula)) |
| Queries per attempt | 2–4 used-price queries + 1 new-price query, in parallel |
| Cache | 24 h per normalised query. Cache hits cost 0 credits |
| Monthly cap | `SEARCH_MONTHLY_LIMIT` (900 credits). Once it's reached, the proposal falls back to DealFlow listings only and **says so** |
| Tries | 3 per draft (server-side) |
| Latency target | < **15 s** total: understand ≤ 1.5 s, plan ≤ 1 s, web_research ≤ 8 s, extract ≤ 3 s, combine < 50 ms (ADR §8.4). Reported in `usage.timings_ms` and `usage.tavily_credits` |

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
- Numbers come only from `GET /api/listings/{id}/contact/` (#110 / PR #127), which needs login and is **rate-limited to 10/hour per buyer** (`429` + `Retry-After`) to stop scraping. Listing payloads carry only `has_phone` / `has_whatsapp` / `has_contact`, so the UI knows which buttons to show. Reveals should be logged with listing id, buyer id and timestamp, but **not the number**.
- Hiding the number, or withdrawing consent, takes effect immediately on the next reveal call.

### 4.3 Where numbers must never go
- Never into **LLM prompts** (Groq: chat, explain and `write_ad`), **web search queries** (Tavily), **embeddings** (pgvector) or AI chat replies.
- Never into **ad text**: `check_facts` rejects phone numbers in AI output, and hand edits containing a phone number are refused.
- Never into **logs**: request-body logging must redact `phone` and `whatsapp` (relevant to the #79 JSON logs).
- The Ad Builder collects the number through a **form field, not free chat text**, so it never enters the conversation history. If a seller types a number into chat anyway, the backend strips it before the message is stored or sent to the LLM.

## 5. API surface (summary of ADR 0003)

| Who calls | Method | Path | Purpose |
|---|---|---|---|
| Frontend | POST | `/api/seller/step` | One seller turn `{draft_id?, event}`. Django loads the draft (a `Listing` with `status=draft` + `agent_state`) and forwards it to the AI |
| Django → AI | POST | `/v2/seller/step` | Stateless agent graph: `{state, event}` → `{state, reply, ui}` |
| AI → Django | GET | `/api/search` | Comparables (internal token) |
| AI → Django | POST | `/api/listings/drafts/{id}/research-attempts/` | Use up a try. `429` after 3 |
| AI → Django | POST | `/api/internal/search-usage/` | `{calls:n}` → `{allowed, used, limit}`, the monthly Tavily budget |
| Frontend (Publish button only) | POST | `/api/listings/drafts/{id}/publish/` | Owner-only. The AI service never calls it |
| Buyer (logged in) | GET | `/api/listings/{id}/contact/` | `{phone, whatsapp, whatsapp_url}`. `401` anonymous, `404` no consent or hidden, `429` over 10/hour |

Every step response includes `usage`: the research fields `{latency_ms per stage, web_queries, web_skipped}` plus the LLM fields `{llm, prompt_tokens, completion_tokens, llm_latency_ms, model, total_ms}`, with `write_ad` tokens added when it runs (PR #133). The [measurement plan](../metrics/seller-assistant-plan.md) reads these.
Exact request and response bodies get documented in `Docs/api/README.md` and the Postman collection (#115) once #108, #110 and #107 merge.

## 6. Acceptance checklist (for QA)
- [ ] Path A asks one field at a time and re-asks when the server rejects a value.
- [ ] Publish by a non-owner → 403/404. Publish with missing required fields → 400. The agent graph has no publish tool.
- [ ] Path B proposal shows price, range, reasons and ≥1 source. Every DealFlow source id exists.
- [ ] 4th research attempt on the same draft → 429, and only "Set my own price" is offered.
- [ ] With the Tavily monthly cap reached (or `SEARCH_PROVIDER=none`), research still returns a comparables-only proposal and says so.
- [ ] Approve → price is pre-filled → write_ad → preview → publish.

**Research-agent cases** (client requirement 2026-12-27):
- [ ] The bike example ("my bike honda 2 years old some scratch mumbai") → understood card shows Bike/Honda/~2 yrs/good + scratches/Mumbai → asks only what's missing and matters (model, km) → proposal with ≥ 1 **web** source link (live Tavily key).
- [ ] Broker conversation: the Hinglish bike example; details given out of order; a correction ("actually it's 3 years") updates the card; a "don't know" is skipped and lowers confidence. ≤ ~4 follow-up turns, and no known fact is re-asked.
- [ ] KB path vs web path: see [market-knowledge-base.md §5](market-knowledge-base.md#5-checks-for-qa).
- [ ] 10 free-text inputs (bike, phone, laptop, sofa; Hinglish/typos) are extracted correctly. Nothing already said is asked again. At most 2 questions.
- [ ] Proposal has low–suggested–high, confidence, 3–5 reasons that mention the seller's details, and clickable sources. Thin data → it names what's missing.
- [ ] New/on-road prices aren't in the used set. Outliers are dropped (mocked Tavily test).
- [ ] Retry → different queries (`plan_queries` output differs) → a different source set.
- [ ] Budget cap reached → DealFlow-only proposal that says so.
- [ ] Total proposal time < 15 s, with each node's time in `usage`.
- [ ] The ad description uses the understood details (model, km, defects), not just the title.

**write_ad cases** (Architect, issue #112):
- [ ] **No new facts:** with messy input (Hinglish, typos), the AI text has no numbers, specs, warranty, bill, box or accessories the seller didn't give. Price, model, storage, age, condition and location are unchanged. If a violation gets through the check, the preview shows the original text.
- [ ] **Use AI text** → the published text is the AI version (`text_source=ai`).
- [ ] **Edit** (title or description) → `text_source=edited`, published as edited. An edit containing a phone number is refused.
- [ ] **Keep original** → published as the seller's raw text (`text_source=original`).
- [ ] **Rewrite** → new AI text. After 3 rewrites the button is hidden.
- [ ] After **any** choice, publishing still needs an explicit Publish click.
- [ ] **LLM down / timeout (8 s)** → the original text is shown and publishing still works.
- [ ] Anonymous user gets 401 from reveal. Number hidden or no consent → 404. 11th reveal in an hour → 429.
- [ ] No phone number appears in listing, search or chat payloads, LLM prompts, Tavily queries or logs (grep test on captured traffic).

## 7. Screenshots
_To be added when the UI lands: seller entry choice, Ad Builder question, proposal card, "Try 3 of 3", preview with AI-text choices (use / keep / edit / rewrite), published card with "Show number"._
