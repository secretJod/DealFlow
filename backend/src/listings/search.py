"""Hybrid listing search (issue #18).

Two retrievers run over the same SQL filters (category, price, location):
  * vector:    pgvector cosine distance on ListingEmbedding (bge query vector)
  * full-text: Postgres tsvector (`search_vector`) with websearch_to_tsquery
Their rankings are merged with Reciprocal Rank Fusion:
    score(listing) = sum over retrievers of 1 / (RRF_K + rank)
If the embedding model is unavailable, search degrades to full-text only.
"""
import logging

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db import connection, transaction
from django.db.models import F
from pgvector.django import CosineDistance

from . import embeddings
from .models import Listing, ListingEmbedding

logger = logging.getLogger(__name__)

RRF_K = 60
CANDIDATES_PER_RETRIEVER = 100


def filtered_listings(category=None, min_price=None, max_price=None, location=None):
    qs = Listing.objects.filter(status=Listing.Status.PUBLISHED)  # drafts are never searchable
    if category:
        qs = qs.filter(category__iexact=category)
    if min_price is not None:
        qs = qs.filter(price__gte=min_price)
    if max_price is not None:
        qs = qs.filter(price__lte=max_price)
    if location:
        qs = qs.filter(location__icontains=location)
    return qs


_iterative_scan_supported = None


def _pgvector_supports_iterative_scan():
    """pgvector >= 0.8 can keep scanning the HNSW graph when filters drop rows."""
    global _iterative_scan_supported
    if _iterative_scan_supported is None:
        with connection.cursor() as cur:
            cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            row = cur.fetchone()
        version = tuple(int(x) for x in row[0].split(".")[:2]) if row else (0, 0)
        _iterative_scan_supported = version >= (0, 8)
    return _iterative_scan_supported


def vector_ranking(query, listings, limit=CANDIDATES_PER_RETRIEVER):
    query_vector = embeddings.embed_query(query)
    with transaction.atomic(), connection.cursor() as cur:
        # HNSW returns at most ef_search rows (default 40): raise it to our
        # candidate count, and let filtered queries keep scanning (0.8+).
        cur.execute("SET LOCAL hnsw.ef_search = %s", [max(limit, 40)])
        if _pgvector_supports_iterative_scan():
            cur.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        return _vector_ids(query_vector, listings, limit)


def _vector_ids(query_vector, listings, limit):
    return list(
        ListingEmbedding.objects.filter(
            kind=ListingEmbedding.Kind.TEXT,
            model=embeddings.model_id(),
            listing__in=listings,
        )
        .annotate(distance=CosineDistance("embedding", query_vector))
        .order_by("distance")
        .values_list("listing_id", flat=True)[:limit]
    )


def fulltext_ranking(query, listings, limit=CANDIDATES_PER_RETRIEVER):
    ts_query = SearchQuery(query, search_type="websearch", config="english")
    return list(
        listings.filter(search_vector=ts_query)
        .annotate(rank=SearchRank(F("search_vector"), ts_query))
        .order_by("-rank", "-created_at")
        .values_list("id", flat=True)[:limit]
    )


def reciprocal_rank_fusion(rankings, k=RRF_K):
    scores = {}
    for ranking in rankings:
        for rank, listing_id in enumerate(ranking, start=1):
            scores[listing_id] = scores.get(listing_id, 0.0) + 1.0 / (k + rank)
    # ties: keep it deterministic (newer listing id first)
    return sorted(scores.items(), key=lambda item: (-item[1], -item[0]))


def hybrid_search(query, limit=20, **filters):
    """Return [(Listing, score)] best first."""
    listings = filtered_listings(**filters)
    rankings = []
    try:
        rankings.append(vector_ranking(query, listings))
    except Exception:
        logger.exception("Vector retrieval failed; falling back to full-text only")
    rankings.append(fulltext_ranking(query, listings))

    fused = reciprocal_rank_fusion(rankings)[:limit]
    by_id = Listing.objects.filter(status=Listing.Status.PUBLISHED).select_related("owner").in_bulk([lid for lid, _ in fused])
    return [(by_id[lid], score) for lid, score in fused if lid in by_id]
