# AI Buyer Deal Agent (Phase 2B)

> **Status:** client decision 2026-12-27: "a buyer deal agent that talks like a broker". The design source of truth is [ADR 0006](../adr/0006-multi-agent-supervisor-buyer.md) §3; this page follows it, and the ADR wins if they differ. Docs issue #197.

## 1. What the buyer experiences
1. The agent opens like a broker: *"What are you looking for, and what's your budget?"*
2. The buyer answers in free text, in any order or language ("Shine chahiye, 50k tak, Mumbai, jaldi"). The agent fills the slots, acknowledges them, and asks **at most 2 questions per turn and at most 4 follow-ups**, only about what's missing.
3. It shows the **best deals** from DealFlow's **published** listings, each with reasons ("₹8,000 (12%) below market for a 2-year-old Shine", "4 km from you", "listed 2 days ago").
4. The buyer refines in plain words or with chips (**Cheaper / Closer / Newer / Only \<city\>**), **saves** a listing, or **contacts the seller** through the usual consent flow.
5. If fewer than 3 buyable listings match, real market prices are shown in a separate section: **"Market reference: not for sale here"**, with source and date.

## 2. Slots
| Slot | Notes |
|---|---|
| `category`, `brand`, `model/type` | "what": **critical** |
| `budget_min`, `budget_max` | `budget_max` is **required (critical)** |
| `must_haves[]` | e.g. "with bill", "dual SIM" |
| `condition_min` | |
| `city`, `max_distance_km` | |
| `urgency` | |

The broker rules are the same as the seller's (ADR 0003 §9): corrections overwrite, "don't know" marks a slot unknown, and no known fact is ever re-asked.

## 3. How deals are found and ranked
| Step | Agent | What it does |
|---|---|---|
| Search | `listing_search` | Hybrid search: pgvector + hard filters (category, price ≤ budget_max × 1.1, condition ≥ min, city/distance). **Published only**: never drafts, sold, hidden, or the buyer's own listings. ≤ 30 rows. |
| Market estimate | `pricing` | Per candidate, from the `market_price` KB (ADR 0005). Web (Tavily) **only** if the KB has nothing for that model **and** there are ≤ 3 candidates, to save credits. |
| Rank | `deal_ranker` (Python) | `score = 0.5·value + 0.2·condition + 0.2·distance + 0.1·freshness`, where `value = (market_estimate − price) / market_estimate`. With no estimate, it says so and ranks on the rest. |
| Market reference | `pricing` | When < 3 buyable results: KB rows plus at most **1** Tavily search, shown separately with **no save or contact buttons** |

**Never invents listings:** the ranker accepts only the ids `listing_search` returned in the same turn. The LLM only phrases reasons from the ranker's numbers. A test checks that every listing id in the response exists and is published.

**Privacy:** the agent never sees phone numbers. Contact uses the existing reveal endpoint (login, consent, 10/hour). Saving creates a `SavedListing` (owner + listing, unique).

## 4. API
`POST /api/buyer/step/` (login required, throttled), with body `{session_id?, event}`. Leaving out `session_id` starts a new session.
Events: `start`, `answer{text}`, `skip{field?}`, `refine{text}`, `save{listing_id}`, `unsave{listing_id}`, `contact{listing_id}`.
Response: `{session_id, state, reply, ui, notice, usage, request_id}`. Django drops any deal whose `listing_id` isn't a published listing, as a second guard against invented listings.

| `ui.type` | Shows |
|---|---|
| `buyer_clarify` | `ack`, `fields`, `choices` (a broker question) |
| `deals` | `deals[]`: `listing_id, title, price, city, distance_km, condition, image, market_estimate, below_market_pct, reasons[], score` |
| `market_reference` | `market_refs[]`: `title, price, source_name, url, observed_at` (not buyable) |
| `empty` | Nothing matched; it says what to relax. It never shows dummy data. |

| Status | When |
|---|---|
| 400 `bad_request` | Unknown `event.type`, or saving your own listing |
| 401 | No access token |
| 404 `not_found` | Unknown or someone else's `session_id`, or a listing that isn't published |
| 429 | Throttled |
| 503 `ai_unavailable` / 504 `ai_timeout` | AI service down or slow. `session_id` is still returned, so the buyer can retry |

**Saved listings:** `GET /api/buyer/saved/` returns `{results, count}` (published only). `DELETE /api/buyer/saved/{listing_id}/` returns 204.

**Postman:** folder **Buyer deal agent**. It needs `accessToken` from the Auth (Google) folder and logs `usage.timings_ms` per agent.

## 5. QA checklist
- [ ] Budget: no deal is above `budget_max × 1.1`. Without a budget, the agent asks for it (it's critical).
- [ ] Broker intake: Hinglish, out-of-order details, a correction, a "don't know". ≤ 2 questions per turn, ≤ 4 follow-ups.
- [ ] Every deal has reasons that come from real numbers (price vs market estimate, distance, age). No estimate → it says so.
- [ ] Refine ("cheaper", "only Mumbai") re-ranks without new questions.
- [ ] **No invented listings:** every `listing_id` exists and is published. Drafts, sold, hidden and own listings never appear.
- [ ] < 3 matches → a "Market reference" section with no save or contact buttons, never mixed into the deals.
- [ ] Save is unique per listing. Contact needs login and consent, and the 11th reveal in an hour → 429.
- [ ] No phone numbers in replies, prompts, logs or `usage`.
