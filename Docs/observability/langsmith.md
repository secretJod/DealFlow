# Debugging with LangSmith

LangSmith records a **trace** for each AI run: the seller assistant (LangGraph research agent) and the buyer deal agent. A trace shows each node and helper call with its inputs, outputs, latency and tokens. Use it to see *why* a proposal or a buyer reply came out the way it did. Issue: #234.

> Status: the env wiring (DevOps) and the run tags plus `@traceable` (Backend) for #234 are still in progress. Any value marked **(pending)** will be confirmed against their PRs before merge.

## 1. Turn it on
Tracing is **off unless a key is set**. With no key, the code doesn't trace at all and makes no network calls.

| Variable | Value | Where |
|---|---|---|
| `LANGSMITH_TRACING` | `true` | prod secret env, Codespaces secret, local `ai_service/.env` |
| `LANGSMITH_API_KEY` | your key (smith.langchain.com → Settings → API Keys) | **secret**, never committed; `.env.example` lists only the name |
| `LANGSMITH_PROJECT` | e.g. `dealflow-prod`, `dealflow-dev` **(pending)** | same places |
| `LANGSMITH_ENDPOINT` | only for the EU region: `https://eu.api.smith.langchain.com` | optional |

- **Local:** add the variables to `ai_service/.env`, then run `make up`.
- **Codespaces:** add them as Codespaces secrets (see [codespaces.md §3](../codespaces.md#3-secrets-all-optional)), then rebuild the codespace.
- **Prod:** DevOps adds them to the prod secret env. Only DevOps deploys.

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
