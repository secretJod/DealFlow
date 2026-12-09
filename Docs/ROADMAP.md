# DealFlow 2.0 — Roadmap

> Status: **Proposed**, awaiting client approval. Author: Architect. Date: 2026-12-06.
> No GitHub issues have been created yet. Once the phases are approved, each bullet under "Features" becomes one issue.

## Where we start (baseline, main @ 94da315)

| Area | Today | Problem |
|---|---|---|
| Retrieval | `ChatView` puts **every** listing (`Listing.objects.all()`) into the LLM prompt | Cost and latency grow with inventory size. This is not real RAG and it breaks past a few hundred listings |
| Intent | Semantic Router with 3 routes (buy / sell / policy), HuggingFace encoder | Accuracy is never measured. The thresholds were tuned by hand |
| Memory | One global `chat_memory` list in Flask | Every user shares the same history (privacy bug). It is lost on restart |
| Pricing | The LLM guesses from general world knowledge | Not grounded in our own sales data. Can't be tested |
| Quality | No tests, no CI, no evals | We can't tell whether a change makes the AI better or worse |
| Ops | `print()` logging, `debug=True` | No latency, error or token-cost visibility |

## Target architecture (end of Phase 3)

```
React ──► Django DRF ──────────────► Neon Postgres + pgvector
             │   (listings, users,       ├─ listing_embedding (vector)
             │    conversations,          ├─ tsvector (full-text)
             │    price model registry)   └─ conversation / message
             ▼
          AI service (Flask → FastAPI optional)
             ├─ intent router (evaluated)
             ├─ retriever: hybrid (vector + BM25/tsvector) → RRF → cross-encoder re-rank
             ├─ price model (XGBoost, versioned artifact)
             ├─ Groq LLM (grounded prompt, cites listing IDs)
             └─ telemetry: latency, tokens, cost, retrieval hits → logs/metrics
```

Design principles:
1. **Postgres is the single source of truth.** Vectors live next to the listings (see [ADR 0001](adr/0001-vector-db.md)).
2. **The AI service is stateless.** All memory and state lives in the DB and is keyed by user and conversation.
3. **Every AI feature ships with an eval.** No eval, no merge.

---

## Phase 0 — Foundations and safety (≈1 week)

**Goal:** make the current system safe and measurable before we build on it.

| Feature | Owner |
|---|---|
| Fix the shared `chat_memory` bug: key memory by user (stopgap; it becomes DB-backed in Phase 1) | Backend Dev |
| Harden settings: env-driven `DEBUG`, `ALLOWED_HOSTS`, CORS, `SECRET_KEY`; Flask `debug=False` | Backend Dev |
| Frontend `VITE_API_URL` | Frontend Dev |
| CI (GitHub Actions): lint and tests for backend, ai_service and frontend | DevOps |
| Test harness: pytest for Django and the AI service, Vitest for the frontend; first smoke tests | QA Tester |
| Baseline metrics: p50/p95 chat latency, tokens per request, page speed | Docs & Perf |

**Definition of done:** CI runs green on every PR. The shared-memory bug has a regression test. Baseline numbers are recorded in `Docs/perf/baseline.md`.

---

## Phase 1 — Real retrieval: vector DB, hybrid search, RAG, memory (≈2–3 weeks)

**Goal:** replace "send everything to the prompt" with real retrieval-augmented generation, and give each user private, persistent memory.

| Feature | Owner |
|---|---|
| Enable **pgvector** on Neon and add `ListingEmbedding(listing, model, vector(384), updated_at)` with an HNSW index ([ADR 0001](adr/0001-vector-db.md)) | Architect + Backend Dev |
| Embedding pipeline: embed `title + description + category + location` on create/update (signal → task) and backfill with a management command. Model: `BAAI/bge-small-en-v1.5` (384-d, local, free) | Backend Dev |
| **Semantic + hybrid search API** `GET /api/search?q=&category=&max_price=`: pgvector cosine + Postgres `tsvector` full-text, merged with Reciprocal Rank Fusion, plus structured filters (price, category, location) | Backend Dev |
| Search bar in the UI backed by `/api/search` (replaces client-side filtering) | Frontend Dev |
| **RAG pipeline:** query rewrite (with history) → hybrid top-30 → **cross-encoder re-rank** (`BAAI/bge-reranker-base` or `ms-marco-MiniLM-L-6-v2`) → top-5 into the prompt → answer must cite `[listing:ID]` | Architect + Backend Dev |
| **Per-user conversation memory:** `Conversation(user)` and `Message(conversation, role, content, tokens)` tables; last N turns plus a rolling summary for long chats; the frontend can list and resume conversations | Backend Dev + Frontend Dev |
| Django ↔ AI contract v2: Django sends `{user_id, conversation_id, message}`; the AI service calls back for retrieval (no more inventory dump) | Architect |

**Definition of done:**
- No chat request sends more than the top-k (≤5) listings to the LLM.
- Retrieval eval on a labeled set of 50+ queries: **Recall@10 ≥ 0.85** and **nDCG@5 improves on vector-only**.
- Two users chatting at the same time never see each other's history (automated test).
- p95 chat latency is no worse than the Phase 0 baseline, and tokens per request drop by at least 50%.

---

## Phase 2 — Own the intelligence: price model, evals, observability (≈2–3 weeks)

**Goal:** make the AI measurable and trustworthy, and replace LLM price guesses with our own model.

| Feature | Owner |
|---|---|
| **Price-estimation model** (scikit-learn pipeline + **XGBoost** regressor). Features: category, TF-IDF/embedding of title + description, condition, location, age. Trained on our listings plus a seeded public dataset to start. Quantile regression gives a price **range** | Architect + Backend Dev |
| Training script `ml/train_price.py`, model registry table (version, metrics, artifact path), `POST /api/price-estimate`; the LLM explains the model's number instead of inventing one | Backend Dev |
| **Evaluation suite** `evals/`: intent accuracy (labeled set, confusion matrix, target ≥ 90%); retrieval Recall@k / nDCG; **grounding checks** (every product the answer mentions must exist in the retrieved set; LLM-as-judge faithfulness score); price-model MAE/MAPE. Runs in CI on AI changes | QA Tester |
| **Observability:** structured JSON logs and a request ID across Django → AI; per-request latency (retrieve / re-rank / LLM), tokens in/out, **$ cost**, intent, retrieval hit count; OpenTelemetry or Langfuse (self-host/free tier); a dashboard | DevOps + Docs & Perf |
| Guardrails: refuse or hedge when retrieval returns nothing relevant (score threshold), so the AI never invents inventory | Backend Dev |

**Definition of done:**
- Price model MAPE is reported, and it beats the LLM-only baseline on a held-out set.
- The eval suite runs in CI and fails the PR if intent accuracy drops below 90% or the hallucination rate (non-existent listings mentioned) rises above 2%.
- The dashboard shows p50/p95 latency, cost per day and error rate.

---

## Phase 3 — Standout features (≈3 weeks)

**Goal:** features that set DealFlow apart from a basic classifieds site.

| Feature | Owner |
|---|---|
| ⭐ **Snap-to-List (smart listing generator):** the seller uploads a photo; a vision LLM drafts the title, description and category; the price model suggests a range; the seller edits and posts | Backend Dev + Frontend Dev |
| ⭐ **Image-based search:** "find things like this photo". CLIP embeddings (`clip-ViT-B-32`) are stored in pgvector next to the text vectors, so text and images can be searched in one space | Backend Dev |
| ⭐ **Buyer/seller match alerts:** a buyer saves a "want" (natural language, e.g. "road bike under $400 near Pune"). Each new listing is embedded and matched against saved wants, and above a similarity threshold the buyer gets a notification (in-app plus email). Sellers see "N buyers are looking for this" | Backend Dev + Frontend Dev |
| Docs, Postman collection and a demo video for each feature | Docs & Perf |

**Definition of done:** each feature has an eval:
- Snap-to-List: category accuracy ≥ 85% on a test set of images.
- Image search: Recall@10 on labeled pairs.
- Alerts: precision ≥ 0.8 on a labeled set of wants.

Each feature also has docs and Postman requests, and has been verified by QA on staging.

---

## Cross-cutting rules
- Every phase ends with a QA sign-off and a DevOps deploy to staging, then production.
- Embedding or model changes require re-running `evals/` and attaching the results to the PR.
- Cost budget: target **< $0.002 per chat turn** (Groq plus local embeddings). The Phase 2 dashboard enforces it.

## Risks
| Risk | Mitigation |
|---|---|
| Neon free tier: compute and storage limits with HNSW indexes | 384-d vectors are small (~1.5 KB/row); 100k listings ≈ 150 MB. Re-evaluate at 1M |
| Local embedding / re-ranker models slow cold starts on Render | Warm the model at boot; consider a hosted embedding API if p95 regresses |
| Too little real price data to train on | Seed with a public used-goods dataset; retrain on a schedule as listings grow |
| Vision LLM cost for Snap-to-List | Rate-limit per user; cache by image hash |
