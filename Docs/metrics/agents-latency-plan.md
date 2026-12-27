# Measurement plan: latency, tokens and credits per agent (Phase 2B)

> Status: **plan**, 2026-12-27, issue #197. Nothing is measured yet. Results will go in `Docs/metrics/agents-latency-results.md`.
> Design: [ADR 0006](../adr/0006-multi-agent-supervisor-buyer.md) §4 (usage fields) and §5 (budgets). The seller agents' detailed plan stays in [seller-assistant-plan.md](seller-assistant-plan.md).

## 1. Fields read (every turn)
| Field | Meaning |
|---|---|
| `usage.timings_ms[agent]` | ms spent in that agent this turn |
| `usage.tokens[agent]` | LLM tokens used by that agent |
| `usage.provider[agent]` | e.g. `groq`. The model name is recorded with the results |
| `usage.tavily_credits` | credits this turn (research, or a buyer market reference) |

**Turn latency** = time from the request to the response at Django, measured by the client script and compared with the sum of `timings_ms`. The difference is the overhead (proxy, checkpointer, supervisor).

## 2. Budgets (ADR 0006 §5) and results
| Agent / turn | Budget | Measured p50 / p95 |
|---|---|---|
| `moderation` | ≤ 300 ms (rules ≤ 20 ms; the LLM check runs only when a rule flags the message) | not measured yet |
| `intake` | ≤ 1.5 s per turn | not measured yet |
| `listing_search` | ≤ 400 ms | first data point: max **61 ms** ¹ |
| `pricing` (KB) | ≤ 1 s per batch | first data point: max **18 ms** ¹ |
| `deal_ranker` | < 50 ms | not measured yet |
| `research` | seller: web_research ≤ 8 s (ADR 0003 §8.4) | not measured yet |
| `ad_writer` | proposed p95 ≤ 4 s (seller plan) | not measured yet |
| **Buyer turn total, KB path** | **≤ 4 s** | not measured yet |
| **Buyer turn total, with a web reference** | **≤ 12 s** | not measured yet |
| Seller proposal total | < 15 s web · < 3 s KB (unchanged) | not measured yet |
| Overhead (proxy + checkpointer + supervisor) | track | not measured yet |

¹ **Provisional, not a benchmark.** These are the maximum `usage.timings_ms` values seen in Frontend's live run on 2026-12-27, local, against a **throwaway DB with very few listings** (release/1.0 @ ef5f6b0), as relayed by the Architect. There's no p50/p95 and no realistic inventory size. They get replaced by the §4 run.

## 3. Test set
- **Buyer:** 10 scripted conversations (bike, phone, laptop, sofa, TV; Hinglish, typos, a correction, a "don't know"), each with 1 refine ("cheaper" / "only Mumbai"). They run against real published listings plus the `market_price` KB. **No dummy data.** If the inventory is too small for a category, that's recorded as an empty-state case, not padded.
- **Seller:** the existing set ([seller-assistant-plan.md §8–9](seller-assistant-plan.md)), re-run after the re-home to show **no regression**: per-node timings before vs after the supervisor.

## 4. How to run (once `/api/buyer/step` is merged)
```bash
# 0 credits: unit/fixture timings, which prove usage.* is present for every agent
pytest ai_service/agents -k "usage or timings"
# Live: sequential, cold then warm, recording usage per turn
python Docs/metrics/scripts/agents_eval.py --base-url http://127.0.0.1:8000 --token $ACCESS \
  --conversations Docs/metrics/scripts/buyer_conversations.json --out agents-eval.csv
```
The script and conversation file are added once the endpoint shape is merged. The access token comes from Google Sign-In (it's kept in memory, so copy it from DevTools for the run).

## 5. Credits guardrail
Buyer turns use Tavily only for a market reference (**≤ 1 search, 2 credits**), and only when there are < 3 buyable results and the KB has nothing. One buyer run (10 conversations) ≤ **20 credits**. Record `/api/internal/search-usage/` before and after.
