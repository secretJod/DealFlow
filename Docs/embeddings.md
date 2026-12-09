# Listing embeddings (#16, #17)

Every listing has one **text embedding**: a 384-d vector of
`title + description + category + location`, made with
[`BAAI/bge-small-en-v1.5`](https://huggingface.co/BAAI/bge-small-en-v1.5).
The model runs locally and is free. Vectors are stored in `listings_listingembedding`
(pgvector, HNSW index with `vector_cosine_ops`). They power `/api/search` (#18) and the RAG pipeline (#20).

## When a listing is embedded
- **On save** (`post_save` signal → `transaction.on_commit` → `enqueue_listing_embedding`).
  - The work runs on a background thread, so it doesn't slow the request down.
  - It is only re-embedded when its text changes; a price-only edit is skipped. A sha256 of model + text is stored in `content_hash`.
  - If embedding fails, the error is logged and the listing still saves. The backfill command catches up.
- **Backfill**: `python manage.py embed_listings [--force] [--batch-size 64]` embeds missing or stale listings. Run it after the first deploy, after `loaddata`, and after changing `EMBEDDING_MODEL`.

`enqueue_listing_embedding` (in `src/listings/embeddings.py`) is the single place to swap in a real task queue (Celery/RQ) later.

## Queries
bge v1.5 expects search **queries** (not documents) to carry the instruction
`"Represent this sentence for searching relevant passages: "`. Use `embeddings.embed_query(text)`, which adds it for you.

## Settings
`EMBEDDING_MODEL`, `EMBEDDINGS_ON_SAVE`, `EMBEDDINGS_ASYNC`. See [environment.md](environment.md).

## Deploy notes
- The first call downloads about 130 MB of model weights from HuggingFace. To avoid a slow first request, warm the model at boot or run `embed_listings` during release.
- `torch` is installed from the CPU-only wheel index (see `backend/requirements.txt`), which is much smaller than the default CUDA build.
