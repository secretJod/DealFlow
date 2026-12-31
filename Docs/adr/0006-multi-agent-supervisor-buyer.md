# ADR 0006: Multi-agent supervisor graph + Buyer deal agent (Phase 2B)

**Status:** accepted (client decisions 2026-12-27: "multi-agent with a LangGraph supervisor" and "a buyer deal agent that talks like a broker").
**Kept client choices:** LangGraph (StateGraph, subgraphs, `interrupt()`, PostgresSaver), Groq, Tavily, fastembed + pgvector, the Google Sign-In auth model.
**Builds on:** ADR 0003 (seller graph, §8 research agent, §9 broker conversation) and ADR 0005 (market_price KB).

## 1. Shape

One supervisor graph per conversation thread (`thread_id = "<mode>:<id>"`, so `seller:<draft_id>` stays valid and buyer threads are `buyer:<session_id>`). The supervisor is **deterministic Python routing**, not an LLM: it reads `state.mode` + `state.next` and calls one specialised agent. Each agent is a compiled **subgraph** with its own prompt, tools and provider.

```mermaid
flowchart TD
    U((User)) -->|"POST /api/seller/step or /api/buyer/step"| DJ[Django proxy<br/>auth, consent, attempts, DB writes]
    DJ --> SUP{supervisor<br/>route by mode + next}
    SUP --> MOD[moderation<br/>safety / PII / abuse]
    MOD --> SUP
    SUP --> IN[intake<br/>broker conversation<br/>buy & sell slots]
    SUP --> PR[pricing<br/>KB → web estimate]
    PR --> RS[research<br/>Tavily plan/search/extract]
    SUP --> LS[listing_search<br/>pgvector + filters]
    SUP --> DR[deal_ranker<br/>value vs market]
    SUP --> AW[ad_writer]
    IN -.interrupt.-> U
    DR -.interrupt: refine/save/contact.-> U
    SUP --> SELL[seller tail<br/>decide → photos/contact → preview → publish]
    PR --> KB[(market_price)]
    LS --> LST[(listings, published only)]
    RS --> TAV[(Tavily)]
    SUP --- CP[(PostgresSaver checkpoint)]
```

* **Seller mode** = today's graph, re-homed: `intake` (ADR 0003 §9) → `pricing` (kb_lookup + combine; calls `research` when needed) → existing `decide` / photos / contact / `ad_writer` / preview / publish nodes. **No behaviour change**; the seller tests must pass unchanged.
* **Buyer mode** (new): `moderation` → `intake` (buy slots) → `listing_search` → `pricing` (market estimate per candidate) → `deal_ranker` → interrupt (show deals; refine / save / contact) → loop.
* `moderation` runs on every user message before routing (prompt-injection strings, abuse, phone/email in free text is scrubbed exactly as today). It can short-circuit with a polite refusal.

## 2. Shared state (`AgentState`)

```
mode: "sell" | "buy"
next: str                       # supervisor routing key set by the last agent
messages: list[{role, text}]    # last 20 turns (checkpoint only)
slots: dict                     # intake output (seller: ADR 0003 §9 slots; buyer: §3 slots)
unknown_slots, asked, turns     # broker bookkeeping (shared code with the seller)
seller: {...}                   # existing SellerState keys, untouched
buyer: {candidates[], market_refs[], ranked[], saved_ids[], refinements[]}
usage: {timings_ms: {agent: ms}, tokens: {agent: n}, tavily_credits: n, provider: {agent: name}}
```
Agents return partial updates only to their own keys plus `next` and `usage` (reducer merges `usage`).

## 3. Buyer deal agent

**Slots** (intake, broker style, same rules as ADR 0003 §9: ≤2 questions/turn, corrections win, "don't know" → unknown, max 4 follow-ups, stop phrase only when the message is short): `category, brand, model/type, budget_min, budget_max (required), must_haves[], condition_min, city, max_distance_km, urgency`. CRITICAL = `what` (category or model) + `budget_max`.

**listing_search** (tool, Django internal `GET /api/internal/buyer/search`): published listings only; hybrid = pgvector similarity on the slots text + hard filters (category, price ≤ budget_max × 1.1, condition ≥ condition_min, city / distance when stated). Returns ≤ 30 rows. **Never** drafts, sold, hidden or the buyer's own listings.

**pricing**: per candidate, a market estimate from `market_price` (ADR 0005 lookup) with web fallback only when the KB has nothing for that model **and** the candidate set is small (≤ 3), to protect credits.

**market reference** (when < 3 buyable results): KB rows (and at most one Tavily search) are shown as **"Market reference: not for sale here"**, with source and date, never with a contact or save button, and never mixed into the buyable list.

**deal_ranker** (pure Python, testable): `score = 0.5·value + 0.2·condition + 0.2·distance + 0.1·freshness`, where `value = (market_estimate − price) / market_estimate`. Reasons are generated from numbers, e.g. "₹8,000 (12%) below market for a 2-year-old Shine", "4 km from you", "listed 2 days ago". If there's no market estimate, it says so and ranks on the rest.

**Refine**: free text ("cheaper", "only Mumbai", "with bill") → intake updates slots → re-run listing_search and the ranker (no new questions). Chips: Cheaper / Closer / Newer / Only <city>.

**Save / contact**: `save` → Django `SavedListing` (new small model, owner + listing, unique). `contact` → the existing reveal flow (consent rules, rate limits, login required). The agent never sees phone numbers.

**Never invent listings:** the ranker only accepts ids returned by listing_search in the same turn; the LLM only phrases reasons from the ranker's numbers. A test asserts that every listing id in the response exists and is published.

**Response contract** (`POST /api/buyer/step {session_id?, event}`): `{state, reply, ui:{type:"buyer_clarify"|"deals"|"market_reference"|"empty", ack, fields, choices, deals:[{listing_id, title, price, city, distance_km, condition, image, market_estimate, below_market_pct, reasons[], score}], market_refs:[{title, price, source_name, url, observed_at}]}, usage}`. Events: `answer{text}`, `skip{field?}`, `refine{text}`, `save{listing_id}`, `contact{listing_id}`.

`session_id` is a top-level key of every response (Django creates it on the first step). `save` and `contact` return the **same `ui`** as before, plus `notice` (e.g. "Saved") and the updated `buyer.saved_ids` in `state`. `contact` never carries a phone number: the UI opens the existing consent reveal.

## 4. Provider-pluggable agents

`multiagent/providers.py`: `get_llm(agent_name)` reads `AGENT_PROVIDER_<NAME>` (default `groq`) and `AGENT_MODEL_<NAME>`. Only Groq is implemented now. Adding NVIDIA or Gemini means a new adapter class plus a key from the client. **Ask ❓ the client before any new provider** (it needs a secret and may cost money). Every agent reports `usage.provider[agent]`, `tokens[agent]` and `timings_ms[agent]`.

## 5. Latency budgets

moderation ≤ 300 ms (rules ≤ 20 ms; the LLM check only when a rule flags the message) · intake ≤ 1.5 s/turn · listing_search ≤ 400 ms · pricing (KB) ≤ 1 s per batch · deal_ranker < 50 ms · buyer turn total ≤ 4 s (KB path) and ≤ 12 s if a web reference is fetched. The seller budgets are unchanged (ADR 0003 §8.4).

## 6. Migration plan (no big bang)

1. `ai_service/multiagent/` package (not `agents/`, which would shadow the existing `agents.py` chat module; #206): AgentState, supervisor, providers, moderation; wrap the existing seller nodes as subgraphs. The seller test suite must stay green (the gate).
2. Buyer: Django internal search + `SavedListing` + `/api/buyer/step` proxy; ai buyer intake + ranker; frontend buyer chat.
3. QA (buyer cases + Google Sign-In E2E) and Docs-Perf (latency per agent).

## 7. Ownership / issues

Architect: this ADR, reviews, merge order. Backend: supervisor + agents package (seller re-home), buyer ai nodes, Django buyer endpoints and SavedListing. Frontend: buyer chat (slots, deals cards with reasons, market reference section, refine chips, save/contact). QA: buyer test cases + Google Sign-In E2E. Docs-Perf: docs + per-agent latency.
