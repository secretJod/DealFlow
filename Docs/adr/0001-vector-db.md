# ADR 0001 — Vector database: pgvector on existing Neon Postgres

- **Status:** Proposed
- **Date:** 2026-12-06
- **Decider:** Client (on the Architect's recommendation)

## Context
DealFlow 2.0 needs semantic and hybrid search over listings, RAG retrieval, image similarity (CLIP) and want-matching alerts. Today the chat endpoint sends the entire listing table to the LLM, which doesn't scale. We already run Postgres on Neon (Django ORM, prod `DATABASE_URL`). Expected scale over the next year: 10³–10⁵ listings, low QPS.

## Options considered
| Option | Pros | Cons |
|---|---|---|
| **pgvector on Neon** | Already in our stack; no new service, bill or secret; vectors are transactionally consistent with listings; SQL joins and filters (price, category, location) happen in the same query as the vector search; hybrid search with built-in `tsvector`; HNSW index; supported natively by Neon; Django support via the `pgvector` Python package | Less tuning headroom than dedicated engines at the 10M+ scale; index builds use Neon compute |
| Pinecone / Weaviate Cloud / Qdrant Cloud | Managed, scales far, extra features (namespaces, built-in hybrid) | New vendor, cost and secret; **dual-write sync** between Postgres and the vector store (drift and consistency bugs); filters need duplicated metadata; network hop |
| Self-hosted Qdrant / Milvus | Fast, rich filtering | Another service to deploy and monitor on Render; ops burden for a small team |
| FAISS in-process | Very fast, free | Not persistent or shared; rebuild on every deploy; no filtering; doesn't fit a multi-instance deploy |

## Decision
Use **pgvector** in our existing Neon Postgres.
- Table `listing_embedding(listing_id FK, kind {'text','image'}, model, embedding vector(384|512), updated_at)` with an **HNSW** index (`vector_cosine_ops`).
- Hybrid search = pgvector cosine top-k ∪ `tsvector` full-text top-k, merged with **Reciprocal Rank Fusion**, then a cross-encoder re-rank in the AI service.
- Text embeddings: `BAAI/bge-small-en-v1.5` (384-d). Image embeddings: CLIP ViT-B/32 (512-d), Phase 3.
- Store `model` per row so we can re-embed and migrate models without downtime.

## Consequences
- ✅ No new infrastructure; one backup and restore story; listing deletes cascade to their vectors.
- ✅ Filters and vector search happen in one query, so results respect price, category and location exactly.
- ⚠️ Requires `CREATE EXTENSION vector;` on Neon (supported) and a Django migration.
- ⚠️ Re-evaluate if we pass ~1M vectors or p95 vector query time exceeds 100 ms. The migration path would be to Qdrant, with the retriever kept behind a `Retriever` interface so swapping is cheap.
