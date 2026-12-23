# Measurement plan: Research node latency and cost per proposal (Phase 2A)

> Status: **Plan**, 2026-12-23, issue #114. Nothing is measured yet. Results will go in `Docs/metrics/seller-assistant-results.md` using the commands below.
> Related open item: chat latency and tokens per request from the [Phase 0 baseline](baseline.md) are **not measured yet**. They wait on a `GROQ_API_KEY` in the Docs-Perf pane, and the same key unblocks this plan.

## 1. Questions this answers
1. How long does a seller wait for a proposal (p50/p95), and **which stage** is slow?
2. What does **one proposal cost** us (web search + LLM), and what does one *listing* cost when sellers retry up to 3 times?
3. Are the proposed prices any good? (Accuracy matters as much as speed; a fast, wrong price is worse than none.)

## 2. What the code must expose (needed from Architect/Backend)
Every research response must include the `usage` block from the [feature doc §5.2](../features/ai-seller-assistant.md#52-research-and-proposals-path-b):

| Field | Meaning |
|---|---|
| `latency_ms.comparables` | pgvector/hybrid comparables query |
| `latency_ms.web` | all Brave/Google calls (wall-clock, including retries) |
| `latency_ms.model` | price-model inference (0 until #24/#25) |
| `latency_ms.llm` | Groq summarise/explain call |
| `latency_ms.total` | node entry → response |
| `web_queries` | number of search-API calls made |
| `prompt_tokens`, `completion_tokens` | from Groq `usage` |

The same fields also go into the JSON log line (#79) with `request_id`, so production can be measured without a client.

## 3. Test set
- **Inventory:** `python manage.py seed_listings --reset` (200 listings, seed 42, #50) plus the embedding backfill (#17).
- **Queries:** 30 fixed seller descriptions in `Docs/metrics/scripts/seller_queries.json`, 3–4 per category (phones, laptops, bikes, scooters, furniture, appliances, books, fashion), each with a **reference price**. 15 are taken from seeded listings, where the generator's price is the reference. 15 are new, with the reference set by hand from published new or used prices and recorded with its source and date.
- Every run uses the same 30 descriptions, so phases can be compared.

## 4. Metrics and targets
Targets are **proposed** starting points. They get confirmed against the first measured run and are not promises.

| Metric | How | Proposed target |
|---|---|---|
| Proposal latency p50 / p95 | k6, 1 VU, 30 calls, cold cache excluded (warm-up 3 calls) | p95 ≤ **8 s** |
| Stage breakdown p50 / p95 | from `usage.latency_ms.*` | the slowest stage gets named in the results |
| Web queries per proposal | `usage.web_queries` | ≤ 3 |
| Tokens per proposal | prompt + completion | track (no target until first run) |
| **Cost per proposal** | formula §5 | track. The **cost per listing at 3 tries** is the number the client sees |
| Price accuracy | MAPE of `suggested_price` vs reference; % of references inside `range` | MAPE ≤ 20%, coverage ≥ 70% |
| Source validity | % of DealFlow source ids that exist; % of web URLs returning 200 | 100% / ≥ 90% |
| Failure rate | non-200 research responses | ≤ 5% |

## 5. Cost formula
```
cost_per_proposal = web_queries × PRICE_PER_SEARCH_QUERY
                  + prompt_tokens     × PRICE_PER_INPUT_TOKEN(GROQ_MODEL)
                  + completion_tokens × PRICE_PER_OUTPUT_TOKEN(GROQ_MODEL)
cost_per_listing_worst_case = 3 × cost_per_proposal
cost_per_listing_expected   = mean(tries per listing) × cost_per_proposal   # from prod logs
```
Unit prices are **not hard-coded here**, because they change and depend on the plan the client buys. At measurement time, the current values from the Brave Search API pricing page and Groq's pricing for the configured `GROQ_MODEL` get recorded in the results file, with the date. Free-tier quotas are noted separately: they cap volume, they don't make it free. Choosing a paid search plan is a **client (money) decision**.

## 6. How to run (once the endpoints exist)
```bash
# Stack: scripts/dev.sh (#56) or docker compose, with GROQ_API_KEY and BRAVE_SEARCH_API_KEY exported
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
- Use a **separate search API key / quota** for benchmarks if the client provides one, so a benchmark can't use up the production quota.
- 30 proposals per run, at most 2 runs per PR. Each run's search and token spend is recorded in the results file.
- Never put real seller phone numbers in the test set. The Ad Builder contact fields use `+919999999999`-style test numbers.
