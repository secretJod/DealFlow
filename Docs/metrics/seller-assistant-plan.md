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
- **Inventory:** `python manage.py seed_listings --reset` (200 listings, seed 42, #50) plus the embedding backfill (#17).
- **Queries:** 30 fixed seller descriptions in `Docs/metrics/scripts/seller_queries.json`, 3–4 per category (phones, laptops, bikes, scooters, furniture, appliances, books, fashion), each with a **reference price**. 15 are taken from seeded listings, where the generator's price is the reference. 15 are new, with the reference set by hand from published new or used prices and recorded with its source and date.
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
cd backend && python manage.py seed_listings --reset && python manage.py backfill_embeddings && cd ..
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
