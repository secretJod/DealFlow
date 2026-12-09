# DealFlow — Master Prompt (owner-editable)

> Edit this file to change the application's direction. The orchestrator re-reads it at the start of every session.

## Product
DealFlow is an AI-powered community marketplace. Users register and log in (JWT), post listings with images, browse and manage them, and chat with an AI assistant that:
- **Buy:** finds matching products from the live inventory (RAG over PostgreSQL) and shows their images in the chat
- **Sell:** estimates the price for items users want to sell
- **Support:** answers platform policy questions (shipping, returns)

## Stack (as built)
- `backend/`: Django REST Framework, PostgreSQL (Neon in prod), SimpleJWT, Cloudinary media
- `ai_service/`: Flask, Groq (Llama 3.3-70b), Semantic Router (HuggingFace encoder)
- `frontend/`: React + Vite + Tailwind, Axios

## Working agreement
- The 6-agent team works through GitHub issues, branches and PRs on `secretJod/DealFlow`.
- The client (repo owner) approves every PR before it is merged. Only DevOps deploys to production.
- Every feature ships with docs in `Docs/`, Postman requests and measured performance metrics.

## Current goals
_(Owner: add the next feature requests here.)_

## Direction: DealFlow 2.0 (set 2026-12-06)
Rebuild DealFlow in phases into an advanced AI marketplace: a vector database, semantic search, real RAG, a price model we train ourselves, evaluation and observability, plus standout features. The Architect drafts `Docs/ROADMAP.md` and the client approves the phases before any build work starts.

## Team setup
- The client takes part directly: every agent explains its work in plain language in its tmux pane (`tmux attach -t dealflow-team`).
- The QA Tester runs on **Codex CLI**. All other agents run on Claude Code.
