# Debugging with LangSmith

LangSmith records a **trace** for each AI run: the seller assistant (LangGraph research agent) and the buyer deal agent. A trace shows each node and helper call with its inputs, outputs, latency and tokens. Use it to see *why* a proposal or a buyer reply came out the way it did. Issue: #234.

> Code: `ai_service/tracing.py` (Backend PR #236); tags are set in `ai_service/multiagent/supervisor.py`. Env wiring: DevOps (`feat/234-langsmith`).

## 1. Turn it on
Tracing is **off unless a key is set** (`LANGSMITH_API_KEY`, or the legacy `LANGCHAIN_API_KEY`). With no key, the code doesn't trace at all and makes no network calls.

| Variable | Value | Notes |
|---|---|---|
| `LANGSMITH_API_KEY` | your key (smith.langchain.com → Settings → API Keys) | **secret**, never committed; `.env.example` has the name only |
| `LANGSMITH_TRACING` | `true` | the key alone turns tracing on; `false` turns it off even with a key; forced to `false` when the key is empty |
| `LANGSMITH_PROJECT` | `dealflow-prod` (prod) / `dealflow-dev` (local + Codespaces) | code default `dealflow` if unset |

- **Local:** in `ai_service/.env`, set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY=…` and `LANGSMITH_PROJECT=dealflow-dev`, then run `make up`.
- **Codespaces:** add `LANGSMITH_API_KEY` as a Codespaces repo secret (Settings → Secrets and variables → Codespaces), then rebuild the codespace. Tracing turns on automatically only when the secret exists. Project: `dealflow-dev`.
- **Prod:** `deploy/env.production.example` lists `LANGSMITH_API_KEY` under `[secrets]`, and `LANGSMITH_TRACING=true` and `LANGSMITH_PROJECT=dealflow-prod` under `[variables]`. `deploy.yml` writes the key to `ai.env`, and the tracing and project settings to the compose env (root `.env`), which prod compose passes to `ai_service`. Only DevOps deploys.
- No image change: `langsmith` is already installed as a dependency of `langgraph`.

## 2. What gets traced
- **LangGraph nodes** and **LLM calls** (Groq prompts, completions, tokens, latency) appear automatically.
- **Helpers with `@traceable`**, by run name:

| Run name | What it is |
|---|---|
| `tavily.fetch_pages` | Tavily search plus the `/extract` fallback |
| `seller.extract_prices` | Price extraction from fetched pages |
| `seller.combine` | Combining prices into the proposed range |
| `buyer.listing_search` | DealFlow listing search for the buyer |
| `buyer.kb_rows` | Market KB rows used by the buyer |
| `buyer.web_refs` | Tavily market reference when the KB is empty |

## 3. Tags and metadata (filter by these)
| Kind | Name | Values |
|---|---|---|
| Tag | `agent:<x>` | `agent:seller`, `agent:buyer` |
| Tag | `item_type:<x>` | `bike`, `scooter`, `car`, `mobile`, `electronics`, `furniture`, `other`; **missing on early turns** before the type is known; for the buyer it can be the category |
| Metadata | `agent` | `seller` / `buyer` |
| Metadata | `item_type` | as above |
| Metadata | `user_id` | Django's internal integer id only |
| Metadata | `thread` | `draft_id` (seller) or `session_id` (buyer); use it to see a whole conversation |

In LangSmith, open the project, then use **Filter → Tags** (`agent:buyer`) or **Metadata** (`thread = <session_id>`). For example, `agent:buyer` with latency > 4 s finds slow buyer turns (budgets: [metrics/agents-latency-plan.md](../metrics/agents-latency-plan.md)).

## 4. Common debugging recipes
| Question | Where to look in the trace |
|---|---|
| Why did a proposal use `web` and not `kb`? | `kb_lookup` output: match count against `KB_MIN_MATCHES` (5, from ≥ 2 sources) |
| Why is the price range wide or low-confidence? | `seller.extract_prices` outputs, then `seller.combine` inputs (sources and source kinds) |
| Why was the turn slow? | Waterfall view: the longest span (usually `web_research` / Tavily) |
| How many Tavily credits did this use? | The `tavily.fetch_pages` / `buyer.web_refs` spans; compare with `usage.tavily_credits` in the API response |
| Why did the buyer agent ask that question? | The intake agent's LLM span (prompt + completion) |

## 5. Privacy and cost
- **PII scrubbing:** every traced input and output is scrubbed. Phone numbers and emails are masked, and fields named phone, whatsapp, email, contact or token show as `[hidden]`.
- Traces still contain other user text (item descriptions, chat messages). Only the team has access to the LangSmith project. Don't share trace links publicly.
- Tags and metadata never carry PII, only the internal `user_id` (§3).
- LangSmith's free Developer plan has a monthly trace limit. Check the current limit on LangSmith's pricing page before enabling tracing in prod, and ask the client before any paid plan.
