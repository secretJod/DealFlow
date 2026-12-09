"""Issue #18: GET /api/search (pgvector cosine + tsvector full-text, RRF, filters)."""
from unittest import mock, skipUnless

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from src.listings import embeddings
from src.listings.models import EMBEDDING_DIMENSIONS, Listing
from src.listings.search import reciprocal_rank_fusion

# Each concept is one dimension, so synonyms share a direction ("bike" ~ "bicycle").
CONCEPTS = {
    "bike": 0, "bicycle": 0, "cycle": 0,
    "sofa": 1, "couch": 1,
    "phone": 2, "iphone": 2, "smartphone": 2,
    "lamp": 3,
}


class ConceptEncoder:
    def encode(self, texts, normalize_embeddings=True, batch_size=32):
        out = []
        for text in texts:
            vec = [0.0] * EMBEDDING_DIMENSIONS
            vec[EMBEDDING_DIMENSIONS - 1] = 0.01  # never an all-zero vector
            for word in text.lower().replace("\n", " ").split():
                word = word.strip(".,:!?")
                if word in CONCEPTS:
                    vec[CONCEPTS[word]] += 1.0
            out.append(vec)
        return out


def unit_rrf(*ranks):
    return sum(1.0 / (60 + r) for r in ranks)


@skipUnless(connection.vendor == "postgresql", "search tests need PostgreSQL + pgvector")
@override_settings(EMBEDDINGS_ON_SAVE=True, EMBEDDINGS_ASYNC=False)
class SearchAPITests(TestCase):
    def setUp(self):
        embeddings.set_encoder(ConceptEncoder())
        self.addCleanup(embeddings.set_encoder, None)
        self.client = APIClient()
        owner = User.objects.create_user(username="seller", password="pw")

        def add(**kw):
            with self.captureOnCommitCallbacks(execute=True):
                return Listing.objects.create(owner=owner, **kw)

        self.road_bike = add(title="Road bike", description="Aluminium frame, 21 gears",
                             price=300, category="Sports", location="Pune")
        self.bicycle = add(title="Kids bicycle", description="Small cycle with training wheels",
                           price=80, category="Sports", location="Mumbai")
        self.sofa = add(title="Leather sofa", description="3-seater couch",
                        price=450, category="Furniture", location="Pune")
        self.phone = add(title="iPhone 13", description="128 GB smartphone, good battery",
                         price=500, category="Electronics", location="Delhi")
        self.lamp = add(title="Desk lamp", description="LED, bike-light bright",
                        price=20, category="Furniture", location="Pune")

    def search(self, **params):
        return self.client.get("/api/search", params)

    def ids(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        return [r["id"] for r in response.json()["results"]]

    # --- ranking -------------------------------------------------------
    def test_vector_leg_finds_synonyms_without_word_overlap(self):
        # "cycle" matches the kids bicycle's description in text, but the
        # road bike has no shared word: only the vector leg can find it.
        ids = self.ids(self.search(q="bicycle"))
        self.assertIn(self.road_bike.id, ids)
        self.assertIn(self.bicycle.id, ids)
        self.assertNotIn(self.sofa.id, ids[:2])

    def test_listing_found_by_both_legs_ranks_first(self):
        ids = self.ids(self.search(q="couch"))
        self.assertEqual(ids[0], self.sofa.id)

    def test_fulltext_only_term_still_found(self):
        ids = self.ids(self.search(q="aluminium"))
        self.assertEqual(ids[0], self.road_bike.id)

    def test_scores_are_rrf_and_sorted(self):
        results = self.search(q="bike").json()["results"]
        scores = [r["score"] for r in results]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertLessEqual(scores[0], unit_rrf(1, 1) + 1e-6)

    # --- filters -------------------------------------------------------
    def test_category_filter_is_case_insensitive(self):
        ids = self.ids(self.search(q="bike", category="sports"))
        self.assertEqual(set(ids), {self.road_bike.id, self.bicycle.id})

    def test_price_filters(self):
        ids = self.ids(self.search(q="bike", max_price="100"))
        self.assertIn(self.bicycle.id, ids)
        self.assertNotIn(self.road_bike.id, ids)
        ids = self.ids(self.search(q="bike", min_price="100", max_price="400"))
        self.assertIn(self.road_bike.id, ids)
        self.assertNotIn(self.bicycle.id, ids)

    def test_location_filter_is_partial_match(self):
        ids = self.ids(self.search(q="bike", location="pun"))
        self.assertIn(self.road_bike.id, ids)
        self.assertNotIn(self.bicycle.id, ids)

    def test_limit(self):
        body = self.search(q="bike sofa phone lamp", limit=2).json()
        self.assertEqual(body["count"], 2)
        self.assertEqual(len(body["results"]), 2)

    # --- contract ------------------------------------------------------
    def test_response_shape(self):
        response = self.search(q="iphone")
        body = response.json()
        self.assertEqual(set(body), {"results", "count"})
        hit = body["results"][0]
        self.assertEqual(
            set(hit),
            {"id", "title", "description", "price", "category", "location",
             "image", "image_url", "owner", "created_at", "score"},
        )
        self.assertEqual(hit["id"], self.phone.id)
        self.assertEqual(hit["description"], self.phone.description)  # full text
        self.assertEqual(hit["owner"], "seller")
        self.assertIsNone(hit["image"])
        self.assertEqual(hit["image"], hit["image_url"])

    def test_relative_image_becomes_absolute(self):
        from types import SimpleNamespace
        from rest_framework.test import APIRequestFactory
        from src.listings.serializers import SearchResultSerializer

        request = APIRequestFactory().get("/api/search")
        ser = SearchResultSerializer(context={"request": request, "scores": {}})
        local = SimpleNamespace(image=SimpleNamespace(url="/media/listing_images/x.jpg"))
        cloud = SimpleNamespace(image=SimpleNamespace(url="https://res.cloudinary.com/x.jpg"))
        self.assertEqual(ser.get_image(local), "http://testserver/media/listing_images/x.jpg")
        self.assertEqual(ser.get_image(cloud), "https://res.cloudinary.com/x.jpg")
        self.assertEqual(ser.get_image_url(local), ser.get_image(local))

    def test_request_id_is_echoed(self):
        response = self.client.get("/api/search", {"q": "bike"}, HTTP_X_REQUEST_ID="req-123")
        self.assertEqual(response["X-Request-ID"], "req-123")

    def test_public_even_with_a_bad_token(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
        self.assertEqual(self.search(q="bike").status_code, 200)

    def test_trailing_slash_also_works(self):
        self.assertEqual(self.client.get("/api/search/", {"q": "bike"}).status_code, 200)

    def test_no_match_returns_empty_list(self):
        body = self.search(q="zzzqqq", category="Nope").json()
        self.assertEqual(body, {"results": [], "count": 0})

    # --- validation ----------------------------------------------------
    def test_validation_errors(self):
        for params in ({}, {"q": ""}, {"q": "x", "limit": 0}, {"q": "x", "limit": 51},
                       {"q": "x", "max_price": "-1"}, {"q": "x", "min_price": 50, "max_price": 10}):
            with self.subTest(params=params):
                self.assertEqual(self.search(**params).status_code, 400)

    # --- resilience ----------------------------------------------------
    def test_falls_back_to_fulltext_if_vector_search_fails(self):
        embeddings.set_encoder(mock.Mock(encode=mock.Mock(side_effect=RuntimeError("model down"))))
        with self.assertLogs("src.listings.search", level="ERROR"):
            ids = self.ids(self.search(q="aluminium"))
        self.assertEqual(ids, [self.road_bike.id])

    def test_hnsw_settings_applied_for_vector_leg(self):
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as ctx:
            self.search(q="bike")
        sql = " ".join(q["sql"] for q in ctx.captured_queries)
        self.assertIn("hnsw.ef_search", sql)
        self.assertIn("hnsw.iterative_scan", sql)  # local image is pgvector 0.8.x

    def test_listings_api_does_not_expose_search_vector(self):
        body = self.client.get(f"/api/listings/{self.phone.id}/").json()
        self.assertNotIn("search_vector", body)


class ReciprocalRankFusionTests(TestCase):
    def test_item_in_both_rankings_wins(self):
        fused = reciprocal_rank_fusion([[1, 2, 3], [3, 4]])
        self.assertEqual(fused[0][0], 3)
        self.assertAlmostEqual(fused[0][1], unit_rrf(3, 1))

    def test_empty(self):
        self.assertEqual(reciprocal_rank_fusion([[], []]), [])
