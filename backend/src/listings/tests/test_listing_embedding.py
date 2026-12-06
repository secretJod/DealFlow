"""Issue #16: pgvector extension, ListingEmbedding model and HNSW index.

These tests need PostgreSQL with the pgvector extension (e.g. the
pgvector/pgvector:pg16 image). They are skipped on any other database.
"""
from unittest import skipUnless

from django.contrib.auth.models import User
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from pgvector.django import CosineDistance

from src.listings.models import EMBEDDING_DIMENSIONS, Listing, ListingEmbedding

MODEL_ID = "BAAI/bge-small-en-v1.5"


def unit_vector(hot_index):
    vec = [0.0] * EMBEDDING_DIMENSIONS
    vec[hot_index] = 1.0
    return vec


@skipUnless(connection.vendor == "postgresql", "pgvector tests need PostgreSQL")
class ListingEmbeddingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username="seller", password="pw")
        cls.bike = Listing.objects.create(
            title="Road bike", description="Aluminium frame", price=300,
            category="Sports", location="Pune", owner=cls.owner,
        )
        cls.sofa = Listing.objects.create(
            title="Sofa", description="3-seater", price=150,
            category="Furniture", location="Mumbai", owner=cls.owner,
        )

    def test_vector_extension_is_installed(self):
        with connection.cursor() as cur:
            cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            self.assertIsNotNone(cur.fetchone())

    def test_embedding_round_trips_384_dimensions(self):
        ListingEmbedding.objects.create(listing=self.bike, model=MODEL_ID, embedding=unit_vector(0))
        stored = ListingEmbedding.objects.get(listing=self.bike)
        self.assertEqual(len(stored.embedding), EMBEDDING_DIMENSIONS)
        self.assertEqual(stored.kind, ListingEmbedding.Kind.TEXT)
        self.assertAlmostEqual(float(stored.embedding[0]), 1.0)

    def test_wrong_dimension_is_rejected(self):
        with self.assertRaises(Exception), transaction.atomic():
            ListingEmbedding.objects.create(listing=self.bike, model=MODEL_ID, embedding=[1.0, 0.0, 0.0])

    def test_one_embedding_per_listing_and_kind(self):
        ListingEmbedding.objects.create(listing=self.bike, model=MODEL_ID, embedding=unit_vector(0))
        with self.assertRaises(IntegrityError), transaction.atomic():
            ListingEmbedding.objects.create(listing=self.bike, model=MODEL_ID, embedding=unit_vector(1))

    def test_deleting_listing_deletes_embedding(self):
        ListingEmbedding.objects.create(listing=self.sofa, model=MODEL_ID, embedding=unit_vector(1))
        self.sofa.delete()
        self.assertFalse(ListingEmbedding.objects.filter(listing_id=self.sofa.id).exists())

    def test_cosine_nearest_neighbour_order(self):
        ListingEmbedding.objects.create(listing=self.bike, model=MODEL_ID, embedding=unit_vector(0))
        ListingEmbedding.objects.create(listing=self.sofa, model=MODEL_ID, embedding=unit_vector(1))
        query = unit_vector(0)
        query[1] = 0.2  # close to the bike, far from the sofa
        ranked = list(
            ListingEmbedding.objects.order_by(CosineDistance("embedding", query))
            .values_list("listing__title", flat=True)
        )
        self.assertEqual(ranked, ["Road bike", "Sofa"])

    def test_nearest_neighbour_query_uses_hnsw_index(self):
        ListingEmbedding.objects.create(listing=self.bike, model=MODEL_ID, embedding=unit_vector(0))
        qs = ListingEmbedding.objects.order_by(CosineDistance("embedding", unit_vector(0)))[:5]
        with connection.cursor() as cur:
            # With only a few rows the planner prefers a seq scan; disable it to
            # prove the index is usable for ORDER BY embedding <=> query LIMIT k.
            cur.execute("SET LOCAL enable_seqscan = off")
            sql, params = qs.query.sql_with_params()
            cur.execute("EXPLAIN " + sql, params)
            plan = "\n".join(row[0] for row in cur.fetchall())
        self.assertIn("listing_embedding_hnsw", plan)
