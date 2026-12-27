# Buyer deal agent: AI service (ADR 0006 §3, #201)

`POST /v2/buyer/step` (internal token). Django's `/api/buyer/step` (#200) calls it with `{user_id, session_id, state:{saved_ids}, event}`. The thread is `buyer:<session_id>` (LangGraph + Postgres checkpointer). Every call goes through the supervisor (moderation first).

Graph: `intake` → `listing_search` → `pricing` → `deal_ranker` → `deals` (interrupt). A refine goes back to `listing_search`.

- **intake** (rules, no LLM):
  - Slots: category / brand / model, budget_min / budget_max, must_haves, condition_min, city, max_distance_km, urgency.
  - Budget phrases understood: "under 50k", "40-45k", "around 15k", "1.2 lakh tak", "₹45,000".
  - Critical slots: what + budget_max. At most 2 questions per turn and at most 4 turns. Corrections win.
  - "Don't know", skip, or a short stop phrase moves on.
- **listing_search**: Django `GET /api/internal/buyer/search`. Published listings only, never the buyer's own.
- **pricing**: `market_price` KB lookup gives a per-candidate estimate (median of rows within ±1 year of the listing's age, else the overall median). When there are fewer than 3 buyable results, KB rows are returned as `market_refs` ("not for sale here", no id, no save or contact).
- **deal_ranker**:
  - `0.5·value + 0.2·condition + 0.2·distance + 0.1·freshness`.
  - Reasons are built from numbers ("₹6,000 (12%) below market for a 2-year-old one", "In Mumbai", "Listed 1 day ago").
  - Only ids returned by listing_search this turn are kept, and Django drops any non-published id again.
- **refine** (free text or a chip):
  - "cheaper" sets the cap to 0.9 × the median shown price.
  - "only <city>" filters to that city.
  - "newer" raises the minimum condition by one step; "any condition" clears it.
  - Other slots in the text are merged in.
- `save` / `unsave` / `contact`: the same deals ui is returned. `saved_ids` comes from Django, and the notice comes from Django.

Response: `{state:{node, slots, unknown, turns, buyer:{candidate_ids, ranked_ids, saved_ids, refinements, market_refs}}, reply, ui:{type: buyer_clarify|deals|market_reference|empty, ack, fields, choices, deals[], market_refs[], slots}, notice, usage:{timings_ms:{moderation, intake, listing_search, pricing, deal_ranker}, provider, supervisor, total_ms}}`.

Not in this PR: the single Tavily web reference when the KB is empty. It is a follow-up; the KB reference covers it for now.

**LLM phrasing (#211):**
- The `intake_ask` node phrases the acknowledgement and questions with `providers.get_llm("intake")` (default Groq; `AGENT_PROVIDER_INTAKE` / `AGENT_MODEL_INTAKE`). It matches the buyer's style, Hinglish included.
- It runs before the interrupt, so a resume never calls the LLM again.
- A reply is rejected, and the template is used instead, when it:
  - is under 10 or over 350 characters;
  - has no "?";
  - contains a phone number;
  - contains any number that is not in the facts we gave it.
- The opening message stays the template.
- Usage reports `provider.intake`, `tokens.intake` and `intake_llm{model, rejected, error}`. Slot extraction stays rules-only.
- Turn it off with `BUYER_LLM_PHRASING=0`.
**Web reference (#210):** when there are fewer than 3 buyable results AND the KB has no rows, the agent runs ONE Tavily search (brand + model required; credits go through the Django monthly budget). Prices found are returned as `market_refs` (`kind: web_used | web_new`, never buyable) and written back to the KB (origin live). The same item on the same thread never searches twice. `usage.tavily_credits` reports the cost. Turn it off with `BUYER_WEB_REFERENCE=0`.
