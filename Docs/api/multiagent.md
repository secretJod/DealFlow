# Multi-agent layer (ADR 0006, #199)

Package: `ai_service/multiagent/`. It is named `multiagent`, not `agents`, because `ai_service/agents.py` is the chat module.

| Module | What |
|---|---|
| `state.py` | `AgentState` (mode, next, messages ≤20, slots, seller, buyer, usage), `merge_usage` reducer |
| `supervisor.py` | Deterministic router: moderation → the mode's agent graph. Adds `usage.timings_ms[agent]`, `usage.provider[agent]`, `usage.supervisor` |
| `moderation.py` | Prompt injection and abuse → polite refusal, keeping the thread state. Phone and email are scrubbed in buy mode (sell mode keeps its own phone handling) |
| `providers.py` | `get_llm(agent)`: `AGENT_PROVIDER_<NAME>` (default `groq`), `AGENT_MODEL_<NAME>`. Only Groq is implemented; a new provider needs a client key |

In sell mode, the seller graph is mounted unchanged. Its nodes map to agents for latency reporting:

- intake = choose_path / collect_details / understand / clarify
- pricing = kb_lookup / combine / propose / research
- research = agent_research / plan_queries / web_research / extract_prices
- ad_writer = ad_builder / write_ad
- seller_tail = decide / preview / publish

A moderation refusal returns the current step response with `reply` set to the refusal and `ui.moderation = "injection" | "abuse"`. The graph is not advanced.
