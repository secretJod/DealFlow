"""Listing embedding pipeline (issue #17).

Embeds ``title + description + category + location`` with
``BAAI/bge-small-en-v1.5`` (384-d, runs locally) into ``ListingEmbedding``.

* ``enqueue_listing_embedding`` is called on save (see signals.py). It is the
  single place to swap in a real task queue (Celery/RQ) later. Today it runs
  the work on one background thread so requests are not slowed down.
* ``embed_listings`` is used by the ``embed_listings`` backfill command.
* A sha256 of the input text is stored, so a listing is only re-embedded when
  its text (or the model) changes, e.g. a price edit does not re-embed.
"""
import hashlib
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.db import close_old_connections

from .models import EMBEDDING_DIMENSIONS, Listing, ListingEmbedding

logger = logging.getLogger(__name__)

DEFAULT_MODEL_ID = "BAAI/bge-small-en-v1.5"
# bge v1.5: queries (not passages) get this instruction for retrieval.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "

_encoder = None
_encoder_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="embed")


def model_id():
    return getattr(settings, "EMBEDDING_MODEL", DEFAULT_MODEL_ID)


class FastEmbedEncoder:
    """bge-small via fastembed (ONNX Runtime, no torch). Same ``encode`` signature
    the pipeline always used, so tests can still swap in a fake. Checked against
    the torch model: cosine >= 0.99999 on sample listings and queries, so vectors
    stored by the earlier torch version stay valid (Docs/embeddings.md)."""

    def __init__(self, name):
        from fastembed import TextEmbedding

        cache_dir = getattr(settings, "EMBEDDING_CACHE_DIR", None) or None
        self._model = TextEmbedding(model_name=name, cache_dir=cache_dir)

    def encode(self, texts, normalize_embeddings=True, batch_size=32):
        vectors = list(self._model.embed(list(texts), batch_size=batch_size))
        if normalize_embeddings:  # bge output is already unit-length; be explicit anyway
            import numpy as np

            vectors = [v / (np.linalg.norm(v) or 1.0) for v in vectors]
        return vectors


def get_encoder():
    """Load the encoder once per process (lazy: ~35 MB quantized ONNX model)."""
    global _encoder
    if _encoder is None:
        with _encoder_lock:
            if _encoder is None:
                _encoder = FastEmbedEncoder(model_id())
    return _encoder


def set_encoder(encoder):
    """Override the encoder (tests, or warming at boot). ``None`` resets it."""
    global _encoder
    _encoder = encoder


def listing_text(listing):
    parts = [listing.title, listing.description, listing.category, listing.location]
    return "\n".join(p.strip() for p in parts if p and p.strip())


def content_hash(text):
    return hashlib.sha256(f"{model_id()}\n{text}".encode()).hexdigest()


def encode(texts):
    vectors = get_encoder().encode(list(texts), normalize_embeddings=True, batch_size=32)
    vectors = [list(map(float, v)) for v in vectors]
    for v in vectors:
        if len(v) != EMBEDDING_DIMENSIONS:
            raise ValueError(f"{model_id()} returned {len(v)} dims, expected {EMBEDDING_DIMENSIONS}")
    return vectors


def embed_query(text):
    """Vector for a search query (used by /api/search, #18)."""
    return encode([QUERY_INSTRUCTION + text])[0]


def embed_listings(listings, force=False):
    """Create/refresh text embeddings for ``listings``. Returns how many were (re)embedded."""
    listings = list(listings)
    if not listings:
        return 0
    existing = {
        e.listing_id: e
        for e in ListingEmbedding.objects.filter(
            listing__in=listings, kind=ListingEmbedding.Kind.TEXT
        )
    }
    todo = []
    for listing in listings:
        text = listing_text(listing)
        digest = content_hash(text)
        current = existing.get(listing.id)
        if force or current is None or current.content_hash != digest:
            todo.append((listing, text, digest))
    if not todo:
        return 0

    vectors = encode(t for _, t, _ in todo)
    for (listing, _, digest), vector in zip(todo, vectors):
        ListingEmbedding.objects.update_or_create(
            listing=listing,
            kind=ListingEmbedding.Kind.TEXT,
            defaults={"model": model_id(), "embedding": vector, "content_hash": digest},
        )
    return len(todo)


def _embed_listing_id(listing_id):
    try:
        listing = Listing.objects.filter(pk=listing_id, status=Listing.Status.PUBLISHED).first()
        if listing is not None:
            embed_listings([listing])
    except Exception:
        # Never break saving a listing; `manage.py embed_listings` catches up.
        logger.exception("Embedding listing %s failed", listing_id)


def _run_in_background(listing_id):
    close_old_connections()
    try:
        _embed_listing_id(listing_id)
    finally:
        close_old_connections()


def enqueue_listing_embedding(listing_id):
    if not getattr(settings, "EMBEDDINGS_ON_SAVE", True):
        return
    if getattr(settings, "EMBEDDINGS_ASYNC", True):
        _executor.submit(_run_in_background, listing_id)
    else:
        _embed_listing_id(listing_id)
