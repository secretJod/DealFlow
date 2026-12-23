"""Issue #17: embedding pipeline (post_save signal + embed_listings backfill).

A deterministic fake encoder stands in for bge-small-en-v1.5, so these tests
are fast and need no model download. They need PostgreSQL + pgvector.
"""
import hashlib
from io import StringIO
from unittest import mock, skipUnless

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings

from src.listings import embeddings
from src.listings.models import EMBEDDING_DIMENSIONS, Listing, ListingEmbedding


class FakeEncoder:
    """Maps text -> a deterministic 384-d vector; records every call."""

    def __init__(self):
        self.calls = []

    def encode(self, texts, normalize_embeddings=True, batch_size=32):
        texts = list(texts)
        self.calls.append(texts)
        out = []
        for t in texts:
            seed = hashlib.sha256(t.encode()).digest()
            out.append([seed[i % len(seed)] / 255.0 for i in range(EMBEDDING_DIMENSIONS)])
        return out

    @property
    def texts(self):
        return [t for call in self.calls for t in call]


@skipUnless(connection.vendor == "postgresql", "pgvector tests need PostgreSQL")
@override_settings(EMBEDDINGS_ON_SAVE=True, EMBEDDINGS_ASYNC=False)
class EmbeddingPipelineTests(TestCase):
    def setUp(self):
        self.encoder = FakeEncoder()
        embeddings.set_encoder(self.encoder)
        self.addCleanup(embeddings.set_encoder, None)
        self.owner = User.objects.create_user(username="seller", password="pw")

    def make_listing(self, **overrides):
        data = dict(title="Road bike", description="Aluminium frame", price=300,
                    category="Sports", location="Pune", owner=self.owner)
        data.update(overrides)
        with self.captureOnCommitCallbacks(execute=True):
            return Listing.objects.create(**data)

    def test_listing_text_joins_the_four_fields(self):
        listing = Listing(title="Bike ", description="Fast", category="Sports", location="Pune")
        self.assertEqual(embeddings.listing_text(listing), "Bike\nFast\nSports\nPune")

    def test_create_embeds_listing(self):
        listing = self.make_listing()
        emb = ListingEmbedding.objects.get(listing=listing)
        self.assertEqual(emb.kind, ListingEmbedding.Kind.TEXT)
        self.assertEqual(emb.model, "BAAI/bge-small-en-v1.5")
        self.assertEqual(len(emb.embedding), EMBEDDING_DIMENSIONS)
        self.assertEqual(self.encoder.texts, ["Road bike\nAluminium frame\nSports\nPune"])

    def test_editing_text_re_embeds(self):
        listing = self.make_listing()
        old_hash = ListingEmbedding.objects.get(listing=listing).content_hash
        listing.title = "Carbon road bike"
        with self.captureOnCommitCallbacks(execute=True):
            listing.save()
        emb = ListingEmbedding.objects.get(listing=listing)
        self.assertNotEqual(emb.content_hash, old_hash)
        self.assertEqual(ListingEmbedding.objects.filter(listing=listing).count(), 1)
        self.assertEqual(len(self.encoder.calls), 2)

    def test_price_only_edit_does_not_re_embed(self):
        listing = self.make_listing()
        listing.price = 250
        with self.captureOnCommitCallbacks(execute=True):
            listing.save()
        self.assertEqual(len(self.encoder.calls), 1)

    def test_encoder_failure_does_not_break_saving(self):
        embeddings.set_encoder(mock.Mock(encode=mock.Mock(side_effect=RuntimeError("model down"))))
        with self.assertLogs("src.listings.embeddings", level="ERROR"):
            listing = self.make_listing()
        self.assertTrue(Listing.objects.filter(pk=listing.pk).exists())
        self.assertFalse(ListingEmbedding.objects.filter(listing=listing).exists())

    @override_settings(EMBEDDINGS_ON_SAVE=False)
    def test_signal_can_be_disabled(self):
        listing = self.make_listing()
        self.assertFalse(ListingEmbedding.objects.filter(listing=listing).exists())

    def test_backfill_embeds_missing_and_stale_only(self):
        with override_settings(EMBEDDINGS_ON_SAVE=False):
            a = self.make_listing(title="Sofa")
            b = self.make_listing(title="Lamp")
        c = self.make_listing(title="Desk")  # embedded on save, current
        ListingEmbedding.objects.filter(listing=c).update(content_hash="stale")  # now stale
        self.encoder.calls.clear()

        out = StringIO()
        call_command("embed_listings", "--batch-size", "2", stdout=out)
        self.assertIn("Embedded 3 of 3", out.getvalue())
        self.assertEqual(
            set(ListingEmbedding.objects.values_list("listing_id", flat=True)), {a.id, b.id, c.id}
        )

        self.encoder.calls.clear()
        out = StringIO()
        call_command("embed_listings", stdout=out)
        self.assertIn("Embedded 0 of 3", out.getvalue())
        self.assertEqual(self.encoder.calls, [])

    def test_backfill_force_re_embeds_everything(self):
        self.make_listing(title="Sofa")
        self.make_listing(title="Lamp")
        self.encoder.calls.clear()
        out = StringIO()
        call_command("embed_listings", "--force", stdout=out)
        self.assertIn("Embedded 2 of 2", out.getvalue())

    def test_changing_model_marks_embeddings_stale(self):
        listing = self.make_listing()
        with override_settings(EMBEDDING_MODEL="other/model"):
            self.assertEqual(embeddings.embed_listings([listing]), 1)
            self.assertEqual(ListingEmbedding.objects.get(listing=listing).model, "other/model")

    def test_wrong_dimension_from_encoder_raises(self):
        embeddings.set_encoder(mock.Mock(encode=mock.Mock(return_value=[[0.1, 0.2]])))
        with self.assertRaises(ValueError):
            embeddings.encode(["x"])

    def test_embed_query_adds_bge_instruction(self):
        embeddings.embed_query("road bike")
        self.assertEqual(self.encoder.texts[-1], embeddings.QUERY_INSTRUCTION + "road bike")


import os as _os
import unittest as _unittest


@_unittest.skipUnless(_os.getenv("RUN_MODEL_TESTS"), "set RUN_MODEL_TESTS=1 to download and run the real model")
class RealFastEmbedModelTests(_unittest.TestCase):
    """Real bge-small via fastembed: 384-d, unit length, and sensible similarity."""

    def test_real_model(self):
        from src.listings.embeddings import FastEmbedEncoder, QUERY_INSTRUCTION

        enc = FastEmbedEncoder("BAAI/bge-small-en-v1.5")
        phone, bike, query = enc.encode(["iPhone 13 128GB blue, Mobiles, Pune",
                                         "Royal Enfield Classic 350, Bikes, Bengaluru",
                                         QUERY_INSTRUCTION + "iphone under 50000"])
        self.assertEqual(len(phone), 384)
        self.assertAlmostEqual(float((phone ** 2).sum()) ** 0.5, 1.0, places=4)
        self.assertGreater(float(query @ phone), float(query @ bike))


class EmbeddingCacheDirSettingTests(_unittest.TestCase):
    """EMBEDDING_CACHE_DIR falls back to FASTEMBED_CACHE_DIR (what the Docker image sets)."""

    def _setting(self, **env):
        import subprocess
        import sys
        from pathlib import Path

        full = {k: v for k, v in _os.environ.items() if k not in ("EMBEDDING_CACHE_DIR", "FASTEMBED_CACHE_DIR")}
        full.update({"DJANGO_DEBUG": "True", "DJANGO_SETTINGS_MODULE": "src.core.settings", **env})
        code = "from django.conf import settings; print(repr(settings.EMBEDDING_CACHE_DIR))"
        out = subprocess.run([sys.executable, "-c", "import django; django.setup(); " + code],
                             cwd=Path(__file__).resolve().parents[3], env=full,
                             capture_output=True, text=True, timeout=120)
        return out.stdout.strip()

    def test_fallback_order(self):
        self.assertEqual(self._setting(), "''")
        self.assertEqual(self._setting(FASTEMBED_CACHE_DIR="/opt/models"), "'/opt/models'")
        self.assertEqual(self._setting(EMBEDDING_CACHE_DIR="/x", FASTEMBED_CACHE_DIR="/opt/models"), "'/x'")
