# Multi-agent architecture (LangGraph supervisor)

> **Status:** client decision 2026-12-27. The design source of truth is [ADR 0006](../adr/0006-multi-agent-supervisor-buyer.md), which has the full diagram. This page is the team overview. Docs issue #197.

## 1. In one picture
```mermaid
flowchart LR
  U((User)) --> DJ[Django<br/>auth · consent · DB writes]
  DJ --> SUP{supervisor<br/>Python routing}
  SUP --> MOD[moderation] & IN[intake] & PR[pricing] & LS[listing_search] & DR[deal_ranker] & AW[ad_writer]
  PR --> RS[research · Tavily]
  SUP --- CP[(Postgres checkpointer)]
```
- **The supervisor is deterministic Python, not an LLM.** It reads `state.mode` (`sell` or `buy`) and `state.next`, and calls one agent at a time.
- Each agent is a compiled **subgraph** with its own prompt, tools and LLM provider.
- **Threads:** `seller:<draft_id>` (unchanged) and `buyer:<session_id>`. State is checkpointed in Postgres (`PostgresSaver`), so a conversation survives restarts.
- **Human input** goes through LangGraph `interrupt()`: intake questions, deal refine/save/contact, and the seller's preview/publish.

## 2. The agents
| Agent | Job | Tools / data | Used in |
|---|---|---|---|
| `moderation` | Runs on **every** user message: prompt injection, abuse, scrubbing phones/emails | rules + LLM | buy, sell |
| `intake` | Broker conversation that fills the slots | LLM (JSON) | buy, sell |
| `pricing` | Market estimate: KB first, web if needed | `market_price` (ADR 0005), calls `research` | buy, sell |
| `research` | Plan queries → Tavily search/extract → prices | Tavily | sell (buy: ≤ 1 search for a market reference) |
| `listing_search` | Published listings, hybrid search | Django internal search, pgvector | buy |
| `deal_ranker` | Scores deals by value, condition, distance, freshness | pure Python | buy |
| `ad_writer` | Ad text with no new facts | LLM | sell |

**Seller mode** is today's graph, re-homed with **no behaviour change**: the seller tests must pass unchanged. **Buyer mode** is new; see [ai-buyer-deal-agent.md](../features/ai-buyer-deal-agent.md).

## 3. Providers per agent
- `AGENT_PROVIDER_<NAME>` (default `groq`) and `AGENT_MODEL_<NAME>` choose each agent's LLM.
- Only Groq is implemented. NVIDIA or Gemini would need an adapter **and a key from the client**: the team asks ❓ first, because it's a secret and may cost money.
- Every agent reports `usage.provider[agent]`, `usage.tokens[agent]` and `usage.timings_ms[agent]`. Latency is measured in [agents-latency-plan.md](../metrics/agents-latency-plan.md).

## 4. Rollout (ADR 0006 §6)
1. The `agents/` package: state, supervisor, providers, moderation. The seller nodes get wrapped as subgraphs, and the seller suite must stay green.
2. Buyer: Django internal search, `SavedListing`, the `/api/buyer/step` proxy, the AI buyer nodes, and the frontend buyer chat.
3. QA (buyer cases + Google Sign-In E2E) and Docs-Perf (latency per agent).
