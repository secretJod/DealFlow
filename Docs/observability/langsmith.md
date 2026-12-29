# Debugging with LangSmith

LangSmith records a **trace** for each AI run: the seller assistant (LangGraph research agent) and the buyer deal agent. A trace shows each node and helper call with its inputs, outputs, latency and tokens. Use it to see *why* a proposal or a buyer reply came out the way it did. Issue: #234.

> Status: env names and projects confirmed by DevOps (branch `feat/234-langsmith`). Run tags and `@traceable` (Backend) are still in progress; values marked **(pending)** will be confirmed before merge.

## 1. Turn it on
Tracing is **off unless a key is set**. With no key, the code doesn't trace at all and makes no network calls.

| Variable | Value | Notes |
|---|---|---|
| `LANGSMITH_API_KEY` | your key (smith.langchain.com → Settings → API Keys) | **secret**, never committed; `.env.example` has the name only |
| `LANGSMITH_TRACING` | `true` | forced to `false` when the key is empty |
| `LANGSMITH_PROJECT` | `dealflow-prod` (prod) / `dealflow-dev` (local + Codespaces) | |

- **Local:** in `ai_service/.env`, set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY=…` and `LANGSMITH_PROJECT=dealflow-dev`, then run `make up`.
- **Codespaces:** add `LANGSMITH_API_KEY` as a Codespaces repo secret (Settings → Secrets and variables → Codespaces), then rebuild the codespace. Tracing turns on automatically only when the secret exists. Project: `dealflow-dev`.
- **Prod:** `deploy/env.production.example` lists `LANGSMITH_API_KEY` under `[secrets]`, and `LANGSMITH_TRACING=true` and `LANGSMITH_PROJECT=dealflow-prod` under `[variables]`. `deploy.yml` writes the key to `ai.env`, and the tracing and project settings to the compose env (root `.env`), which prod compose passes to `ai_service`. Only DevOps deploys.
- No image change: `langsmith` is already installed as a dependency of `langgraph`.

## 2. What gets traced
- **LangGraph nodes** (traced automatically): seller `understand → clarify → kb_lookup → plan_queries → web_research → extract_prices → combine → propose`, and the buyer supervisor's agents (moderation, intake, listing_search, pricing, research, deal_ranker, ad_writer).
- **Helpers with `@traceable`** (Backend, #234): Tavily search, the `/extract` fallback, and price `combine`.
- **LLM calls:** prompt, completion, token counts and latency for each Groq call.

## 3. Run tags and metadata (filter by these)
| Tag / metadata | Example | Notes |
|---|---|---|
| agent | `seller`, `buyer` | **(pending)** exact key names |
| item type | `bike`, `car`, `phone` | **(pending)** |
| user id | numeric DB id | **IDs only:** no email, name, phone or Google token (no PII) |

In LangSmith, open the project, then **Filter → Tags / Metadata**, for example `agent = buyer` with latency > 4 s to find slow buyer turns (budgets: [metrics/agents-latency-plan.md](../metrics/agents-latency-plan.md)).

## 4. Common debugging recipes
| Question | Where to look in the trace |
|---|---|
| Why did a proposal use `web` and not `kb`? | `kb_lookup` output: match count against `KB_MIN_MATCHES` (5, from ≥ 2 sources) |
| Why is the price range wide or low-confidence? | `extract_prices` outputs, then `combine` inputs (sources and source kinds) |
| Why was the turn slow? | Waterfall view: the longest span (usually `web_research` / Tavily) |
| How many Tavily credits did this use? | The Tavily spans; compare with `usage.tavily_credits` in the API response |
| Why did the buyer agent ask that question? | The intake agent's LLM span (prompt + completion) |

## 5. Privacy and cost
- **Traces contain user text** (item descriptions, chat messages). Only the team has access to the LangSmith project. Don't share trace links publicly.
- Never put PII in tags or metadata (§3).
- LangSmith's free Developer plan has a monthly trace limit. Check the current limit on LangSmith's pricing page before enabling tracing in prod, and ask the client before any paid plan.
