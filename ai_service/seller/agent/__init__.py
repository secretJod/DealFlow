"""Help-path web-research agent (ADR 0003 §8): understand → clarify → plan_queries → web_research →
extract_prices → combine. Each step is a plain function here; seller/workflow.py wires them as LangGraph
nodes. LLM calls go through an injectable ``llm_json(task, payload) -> (dict, usage)`` so tests never
touch the network and every node has a deterministic fallback when Groq is down."""
