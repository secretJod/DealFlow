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
    AdBuilder --> WriteAd: fields valid
    WriteAd --> Preview: AI text (or original on fallback)
    Preview --> WriteAd: rewrite (max 3)
    Preview --> Preview: use AI text / keep original / edit text
    Preview --> AdBuilder: edit a field
    Preview --> Published: seller clicks Publish
    Published --> [*]
```

**Research node inputs → output**

| Source | What | Notes |
|---|---|---|
| (a) DealFlow comparables | pgvector + full-text hybrid search over live listings (same retriever as #18), filtered by category | Gives listing IDs, which are shown as sources |
| (b) Live web prices | **Tavily Search API** (`SEARCH_PROVIDER=tavily`, `TAVILY_API_KEY`, `basic` depth = 1 credit) for new and used market prices. **Skipped** when comparables already give ≥ `COMPARABLES_ENOUGH` (5) priced matches | **Only the product description is sent**, never PII (§4.3). Exa, Serper and Brave are possible future providers behind the same `SearchProvider` interface (no code today) |
| (c) Price model | the #24/#25 model once it exists | Optional until it ships |

**Proposal shown to the seller:** suggested price, a low–high range, 2–4 reasons ("3 similar iPhone 13s in Pune listed at ₹38k–₹44k", "new price ₹59,900 on retailer X"), and **clickable sources** (DealFlow listing cards and web URLs). It also shows the tries left, e.g. "Try 2 of 3".

**Retry rules:** the 3 tries are **per draft listing** (`research_attempts` on the draft). A retry sends the seller's extra details along with the earlier description. After 3 tries the UI shows only "Set my own price". Django enforces the cap (`429` from `/research-attempts/`), and the agent graph checks it again, so the UI isn't the only guard.

**Web search budget (Tavily guardrails):**
| Guardrail | Value |
|---|---|
| Comparables first | Tavily is called only if `/api/search` finds < 5 priced matches |
| Cache | 24 h, keyed on provider + normalised query. Cache hits cost nothing |
| Calls per research attempt | ≤ 2 (used price + new price), so ≤ 6 credits per listing |
| Monthly cap | `SEARCH_MONTHLY_LIMIT=900` (under Tavily's 1,000 free credits). Once it's reached, research uses **comparables only** and the proposal says so |
| Per-user cap | `SELLER_RESEARCH_DAILY=10` research calls per day |
| Depth | `basic` (1 credit). `advanced` (2 credits) only via `TAVILY_SEARCH_DEPTH=advanced` |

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
