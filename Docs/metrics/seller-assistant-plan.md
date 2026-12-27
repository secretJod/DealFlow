# Measurement plan: Research node latency and cost per proposal (Phase 2A)

> Status: **Plan**, 2026-12-23, issue #114. Nothing is measured yet. Results will go in `Docs/metrics/seller-assistant-results.md` using the commands below.
> Related open item: chat latency and tokens per request from the [Phase 0 baseline](baseline.md) are **not measured yet**. They wait on a `GROQ_API_KEY` in the Docs-Perf pane, and the same key unblocks this plan.

## 1. Questions this answers
1. How long does a seller wait for a proposal (p50/p95), and **which stage** is slow?
2. What does **one proposal cost** us (Tavily credits + LLM tokens), what does one *listing* cost when sellers retry up to 3 times, and how long does the 1,000 free Tavily credits/month last?
3. Are the proposed prices any good? (Accuracy matters as much as speed; a fast, wrong price is worse than none.)

## 2. What the code must expose (needed from Architect/Backend)
Every research result includes the `usage` block defined in [ADR 0003 §5](../adr/0003-ai-seller-assistant.md) (already implemented in PR #126):

| Field | Meaning | Source |
|---|---|---|
| `latency_ms.comparables` | `/api/search` comparables query | Estimate (#106) |
| `latency_ms.web_used` | Tavily call for used-market prices | Estimate (#106) |
| `latency_ms.web_new` | Tavily call for new prices | Estimate (#106) |
| `latency_ms.total` | research node entry → Estimate | Estimate (#106) |
| `web_queries` | Tavily calls made (= credits at `basic` depth) | Estimate (#106) |
| `web_skipped` | `null` · `no_provider` · `enough_comparables` · `monthly_limit` | Estimate (#106) |
| `llm` | `ok` · `none` · `fallback:<reason>`. Count fallbacks as failures | step response (#107, PR #133) |
| `prompt_tokens`, `completion_tokens` | the explain/summarise call | step response (PR #133) |
| `llm_latency_ms`, `model`, `total_ms` | LLM time, the `GROQ_MODEL` used, full step time | step response (PR #133) |
| `usage.write_ad` | `{runs (per-draft cumulative), status: ok \| none \| fallback:facts \| fallback:<ExceptionName>, problems[], model, prompt_tokens, completion_tokens, llm_latency_ms}`. Also in `ad_text.status` and the `seller_step` log line | every response at the preview interrupt (PR #133) |
| price-model latency | once #24/#25 exist | later |

**Counting rule:** `usage.write_ad.runs` is a per-draft cumulative count of real writer calls. Count a write_ad run, with its tokens and latency, **only when `runs` goes up** compared with the previous response for that draft. The writer re-runs on the first preview, on `rewrite`, and when the seller edits a fact at the preview (e.g. price or location). Cached previews repeat the last values with the same `runs`, so they're skipped. Per-draft writer cost = sum over the steps where `runs` increased.

The step response nests the Estimate fields under `usage.research`. All of them also go into a `seller_step rid=… usage=…` log line, so production can be measured without a client.

## 3. Test set
- **Inventory:** no dummy data (client decision 2026-12-27; `seed_listings` is removed). Measurements run against the real `market_price` knowledge base after the backfill (§9), plus whatever real published listings exist.
- **Queries:** 30 fixed seller descriptions in `Docs/metrics/scripts/seller_queries.json`, 3–4 per category (phones, laptops, bikes, scooters, furniture, appliances, books, fashion), each with a **reference price**. All 30 have a reference price set by hand from published new or used prices and recorded with its source and date.
- Every run uses the same 30 descriptions, so phases can be compared.

## 4. Metrics and targets
Targets are **proposed** starting points. They get confirmed against the first measured run and are not promises.

| Metric | How | Proposed target |
|---|---|---|
| Proposal latency p50 / p95 | k6, 1 VU, 30 calls, cold cache excluded (warm-up 3 calls) | p95 ≤ **8 s** |
| Stage breakdown p50 / p95 | from `usage.research.latency_ms.{comparables,web_used,web_new}` plus `usage.llm_latency_ms` | the slowest stage gets named in the results |
| Tavily credits per proposal | `usage.web_queries` × (1 basic / 2 advanced) | ≤ 2 (hard cap in code) |
| Web-skip rate | share of proposals with `web_skipped` ≠ null, split by `no_provider` / `enough_comparables` / `monthly_limit` | track. A higher rate means less spend |
| Monthly headroom | `/api/internal/search-usage/` `used` vs `SEARCH_MONTHLY_LIMIT` (900) | proposals/month supported ≈ 900 ÷ mean credits per proposal |
| Tokens per proposal | prompt + completion | track (no target until first run) |
| **Cost per proposal** | formula §5 | track. The **cost per listing at 3 tries** is the number the client sees |
| Price accuracy | MAPE of `suggested_price` vs reference; % of references inside `range` | MAPE ≤ 20%, coverage ≥ 70% |
| Source validity | % of DealFlow source ids that exist; % of web URLs returning 200 | 100% / ≥ 90% |
| Failure rate | non-200 research responses | ≤ 5% |
| write_ad latency p50 / p95 | `usage.write_ad.llm_latency_ms` (timeout 8 s) | p95 ≤ 4 s (proposed) |
| write_ad fallback rate | share of `usage.write_ad.status = fallback:*`, split into `fallback:facts` vs `fallback:<Exception>`. Top `problems[]` reasons (e.g. `new claim: warranty`, `new number: 512`) | track. A high `fallback:facts` rate means the prompt needs work |
| write_ad fact safety | over the 30-query set with messy inputs (Hinglish, typos): a fallback with non-empty `problems` = a violation that was **caught** (never shown). Then independently re-check every `text_source=ai` published text with `check_facts`, and count violations that were **shown** | **0 shown** (guaranteed by `check_facts` plus Django's publish guard; the measurement confirms it) |

## 5. Cost formula
```
tavily_credits_per_proposal = web_queries × (1 if TAVILY_SEARCH_DEPTH=basic else 2)     # 0 when skipped
llm_cost_per_proposal       = prompt_tokens × PRICE_IN(GROQ_MODEL) + completion_tokens × PRICE_OUT(GROQ_MODEL)
cost_per_listing_worst_case = 3 attempts × (2 credits + llm_cost) + write_ad.runs × write_ad_llm_cost   # runs = first preview + rewrites (≤3) + fact edits      # = 6 Tavily credits + LLM
proposals_per_month_free    = SEARCH_MONTHLY_LIMIT (900) ÷ mean(tavily_credits_per_proposal)
```
- **Tavily:** 1,000 free credits/month with no card (client decision 2026-12-23); `basic` = 1 credit, `advanced` = 2. While we stay under the 900 cap, the **cash cost of web search is ₹0**, so what we measure is credits used and how long the quota lasts. Going above the free tier would be a **client (money) decision**.
- **Groq:** the unit prices for the configured `GROQ_MODEL` get recorded in the results file on the day of measurement, from Groq's pricing page. They aren't hard-coded here because they change.

## 6. How to run (once the endpoints exist)
```bash
# Stack: scripts/dev.sh (#56) or docker compose, with GROQ_API_KEY and TAVILY_API_KEY exported (SEARCH_PROVIDER=tavily)
cd backend && python manage.py ingest_market_prices --category bikes phones   # real data, see §9 for its credit cost
cd ..
# 1. Latency + usage: sequential, so web/LLM rate limits don't skew p95
k6 run -e BASE_URL=http://127.0.0.1:8000 -e TOKEN=$JWT -e ITER=30 \
  Docs/metrics/scripts/seller_research.js --summary-export=seller-summary.json
# 2. Accuracy + cost: replays the same 30 queries, reads usage, writes a CSV + summary table
python Docs/metrics/scripts/seller_eval.py --base-url http://127.0.0.1:8000 --token $JWT \
  --queries Docs/metrics/scripts/seller_queries.json --out seller-eval.csv
```
The scripts (`seller_research.js`, `seller_eval.py`, `seller_queries.json`) get added in a follow-up PR once the research endpoint's real shape is merged, so they aren't written against a contract that might still change.

## 7. Guardrails while measuring
- One run = 30 proposals ≤ **60 Tavily credits** worst case (6% of the free month). At most 2 runs per PR. Credits used are recorded from `/api/internal/search-usage/` before and after.
- If the client provides a separate Tavily key for benchmarks, use it so benchmark runs never use up production's 900 cap.
- Also run once with `SEARCH_PROVIDER=none`, so the comparables-only fallback gets its own latency and accuracy numbers.
- Never put real seller phone numbers in the test set. The Ad Builder contact fields use `+919999999999`-style test numbers.

## 8. Research agent ("Help me sell", ADR 0003 §8, client requirement 2026-12-27)
> Status: **plan**, issue #170. It supersedes §2–§5 for the help path. The comparables-first estimate fields above still apply to the `self` path only.

### 8.1 Fields read (every turn, per ADR §8.4)
| Field | Meaning |
|---|---|
| `usage.timings_ms.{understand, clarify, plan_queries, web_research, extract_prices, combine, propose}` | ms per node, for the nodes that ran this turn |
| `usage.tavily_credits` | credits spent this turn (cache hits = 0). The Django counter `SEARCH_MONTHLY_LIMIT` (listings/search_usage.py) **will count credits** (not calls), with the same math as §8.3, once Backend's credit-weighting PR [#174](https://github.com/secretJod/DealFlow/pull/174) lands. Until then it counts calls |

**Proposal latency** = the sum of `timings_ms` over the turns from the last seller input (the free text or the clarify answer) to the `price_proposal`. **The seller's thinking time at `clarify` is excluded.**

### 8.2 Targets (ADR §8.4)
| Node | Budget | Measured p50 / p95 |
|---|---|---|
| understand | ≤ 1.5 s | not measured yet |
| plan_queries | ≤ 1 s | not measured yet |
| web_research (parallel) | ≤ 8 s | not measured yet |
| extract_prices (parallel) | ≤ 3 s | not measured yet |
| combine | < 50 ms | not measured yet |
| **Total to proposal** | **< 15 s** (p95) | not measured yet |

Also tracked: cache-hit rate, the share of proposals with ≥ 1 web source (target 100% while under budget), clarify questions per draft (≤ 2), extraction accuracy on the 10 free-text cases (target 10/10), and price accuracy (MAPE / range coverage, as in §4).

### 8.3 Credits per proposal
Tavily prices (verify on the day of measurement on Tavily's pricing page): search `advanced` = **2 credits**; `/extract` basic = **1 credit per 5 successful URLs**. `include_raw_content` adds no credits.
```
credits_per_attempt  = 2 × uncached_queries (2–4)  +  1 if /extract was needed (top 3 URLs)
worst_case_attempt   = 2 × 4 + 1 = 9 credits          typical (3 queries, raw content OK) = 6
worst_case_listing   = 3 attempts × 9 = 27 credits
proposals_per_month  = SEARCH_MONTHLY_LIMIT ÷ mean(usage.tavily_credits per proposal)   # 900 ÷ 6–9 ≈ 100–150
```
This is about **5–9× the old basic-depth plan** (≤ 2 credits per proposal, ≈ 450+ proposals/month). That's the price of always searching at advanced depth on the help path.

### 8.4 How to run
1. Unit/fixture: `pytest ai_service/seller/agent` (the mocked Tavily + Groq fixtures from ADR §8.6) proves `timings_ms` is present on every turn. It costs 0 credits.
2. Live: the bike example plus 9 more of the free-text cases (bike, phone, laptop, sofa; Hinglish/typos), **once each, sequentially, cold cache**, then the same 10 again **warm** (all cache hits, so it should be ≈ 0 credits). A script (`seller_agent_eval.py`, added once the endpoint merges) reads `usage.timings_ms` and `usage.tavily_credits` from each turn and writes `Docs/metrics/seller-agent-results.md`.
3. Budget for one live run: 10 cold proposals × ≤ 9 = **≤ 90 credits** (10% of the 900 month). Record `/api/internal/search-usage/` `used` before and after.

## 9. Knowledge base vs web, and backfill credits
> Status: **plan**, issue #183. Design: [market-knowledge-base.md](../features/market-knowledge-base.md). Nothing measured yet.

### 9.1 Backfill credits (`ingest_market_prices`)
```
credits_per_category = queries × 2 (advanced) + ceil(urls_extracted / 5) × 1 (/extract)
example: 20 queries + 60 URLs extracted  →  40 + 12 = 52 credits
initial backfill (6 categories)          →  ≈ 300 credits ≈ 1/3 of the 900-credit month
```
- **Hard cap (ADR 0005):** `ingest_market_prices --max-credits` defaults to **300 per month**, so live research always keeps ≥ 600. The run log reports rows added, updated and dropped, credits used, and duration.
- Backfill credits count against the **same** `SEARCH_MONTHLY_LIMIT` as live research. The real numbers come from the command's own summary (it should print credits used per category) and from `/api/internal/search-usage/` before and after.
- Run the backfill **one category at a time** and record each one in `Docs/metrics/market-kb-results.md`: rows inserted, duplicates skipped, outliers dropped, rows rejected for PII, credits.
- The scheduled refresh's monthly credits = (refresh queries per run × 2 + extract) × runs per month, recorded the same way.

### 9.2 Latency: KB path vs web path
| Path | How it's identified | Target (proposed) | Measured p50 / p95 |
|---|---|---|---|
| KB ("From our market data") | `proposal.research_path = kb`, `usage.timings_ms.kb_lookup`, `usage.tavily_credits = 0` | < **3 s** to proposal (ADR 0005) | not measured yet |
| Web ("Searched the web now") | `proposal.research_path = web` or `mixed` (`mixed` reported as its own row in the results) | < 15 s (ADR §8.4) | not measured yet |

**Method:** the Honda Shine, Mumbai example plus 9 more, run once with an empty KB (web path, which also writes rows), then again (KB path). Report the KB hit rate, the credits saved (web run minus KB run), and p50/p95 for each path.
