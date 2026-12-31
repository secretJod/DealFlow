"""#73: cited listing ids reach the frontend. #74: configurable timeout + friendly errors."""
from unittest import mock

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from src.listings.models import Listing
from src.listings.views import DEFAULT_AI_CHAT_TIMEOUT_SECONDS, ai_chat_timeout_seconds

URL = "/api/ai/chat/"


def ai_ok(**body):
    resp = mock.Mock(status_code=200)
    resp.json.return_value = {"intent": "product_search", "reply": "ok", "cited_listing_ids": [], **body}
    return resp


@override_settings(EMBEDDINGS_ON_SAVE=False)
class ChatCitationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("alice", password="pw")
        mk = lambda t, c: Listing.objects.create(title=t, description="d", price=100, category=c,
                                                 location="Pune", owner=self.user)
        self.a, self.b, self.c = mk("Bike", "Sports"), mk("Lamp", "Home"), mk("Sofa", "Furniture")
        self.client.force_authenticate(self.user)

    def chat(self, post, cited):
        post.return_value = ai_ok(cited_listing_ids=cited)
        return self.client.post(URL, {"message": "bike"}, format="json")

    @mock.patch("src.listings.views.requests.post")
    def test_cited_ids_are_passed_through_in_citation_order(self, post):
        body = self.chat(post, [self.c.id, self.a.id]).json()
        self.assertEqual(body["cited_listing_ids"], [self.c.id, self.a.id])
        self.assertEqual([l["id"] for l in body["listings"]], [self.c.id, self.a.id])

    @mock.patch("src.listings.views.requests.post")
    def test_string_ids_are_accepted(self, post):
        body = self.chat(post, [str(self.a.id), f" {self.b.id} "]).json()
        self.assertEqual(body["cited_listing_ids"], [self.a.id, self.b.id])
        self.assertEqual(len(body["listings"]), 2)

    @mock.patch("src.listings.views.requests.post")
    def test_unknown_duplicate_and_junk_ids_are_dropped(self, post):
        body = self.chat(post, [self.a.id, 999999, self.a.id, "abc", None, True, 1.5]).json()
        self.assertEqual(body["cited_listing_ids"], [self.a.id])

    @mock.patch("src.listings.views.requests.post")
    def test_missing_or_null_citations_give_empty_lists(self, post):
        for cited in (None, []):
            with self.subTest(cited=cited):
                body = self.chat(post, cited).json()
                self.assertEqual((body["cited_listing_ids"], body["listings"]), ([], []))

    @mock.patch("src.listings.views.requests.post")
    def test_card_shape_matches_frontend_contract(self, post):
        card = self.chat(post, [self.a.id]).json()["listings"][0]
        self.assertEqual(card, {"id": self.a.id, "title": "Bike", "price": "100.00", "image_url": None,
                                "location": "Pune", "category": "Sports"})


    @mock.patch("src.listings.views.requests.post")
    def test_price_estimate_is_passed_through(self, post):
        est = {"low": 30000, "mid": 35000, "high": 40000, "currency": "INR", "n": 4,
               "comparable_ids": [self.a.id], "source": "comparables"}
        post.return_value = ai_ok(intent="selling_help", price_estimate=est)
        body = self.client.post(URL, {"message": "sell my macbook"}, format="json").json()
        self.assertEqual(body["price_estimate"], est)
        post.return_value = ai_ok()
        body = self.client.post(URL, {"message": "bike"}, format="json").json()
        self.assertIsNone(body["price_estimate"])


class ChatTimeoutTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("bob", password="pw")
        self.client.force_authenticate(self.user)

    def test_timeout_setting_parsing(self):
        cases = {None: DEFAULT_AI_CHAT_TIMEOUT_SECONDS, "40": 40.0, "7.5": 7.5,
                 "abc": DEFAULT_AI_CHAT_TIMEOUT_SECONDS, "0": DEFAULT_AI_CHAT_TIMEOUT_SECONDS,
                 "-3": DEFAULT_AI_CHAT_TIMEOUT_SECONDS}
        for raw, expected in cases.items():
            env = {} if raw is None else {"AI_CHAT_TIMEOUT_SECONDS": raw}
            with self.subTest(raw=raw), mock.patch.dict("os.environ", env, clear=False):
                if raw is None:
                    import os; os.environ.pop("AI_CHAT_TIMEOUT_SECONDS", None)
                self.assertEqual(ai_chat_timeout_seconds(), expected)

    @mock.patch.dict("os.environ", {"AI_CHAT_TIMEOUT_SECONDS": "40"})
    @mock.patch("src.listings.views.requests.post")
    def test_configured_timeout_is_used(self, post):
        post.return_value = ai_ok()
        self.client.post(URL, {"message": "hi"}, format="json")
        self.assertEqual(post.call_args.kwargs["timeout"], 40.0)

    @mock.patch("src.listings.views.requests.post", side_effect=requests.Timeout)
    def test_timeout_returns_504_with_friendly_reply(self, post):
        with self.assertLogs("src.listings.views", level="WARNING"):
            resp = self.client.post(URL, {"message": "hi"}, format="json")
        self.assertEqual(resp.status_code, 504)
        body = resp.json()
        self.assertIn("try again", body["reply"])
        self.assertEqual(body["error"]["code"], "ai_timeout")
        self.assertTrue(body["error"]["retryable"])
        self.assertTrue(body["error"]["request_id"])

    @mock.patch("src.listings.views.requests.post", side_effect=requests.ConnectionError)
    def test_unreachable_returns_503_with_friendly_reply(self, post):
        with self.assertLogs("src.listings.views", level="WARNING"):
            resp = self.client.post(URL, {"message": "hi"}, format="json")
        self.assertEqual(resp.status_code, 503)
        self.assertIn("temporarily unavailable", resp.json()["reply"])

    @mock.patch("src.listings.views.requests.post")
    def test_upstream_error_keeps_code_and_adds_reply(self, post):
        post.return_value = mock.Mock(status_code=502)
        post.return_value.json.return_value = {"error": {"code": "retrieval_failed", "message": "search down"}}
        resp = self.client.post(URL, {"message": "hi"}, format="json")
        self.assertEqual(resp.status_code, 502)
        self.assertEqual(resp.json()["error"]["code"], "retrieval_failed")
        self.assertIn("couldn't search", resp.json()["reply"])

    @mock.patch("src.listings.views.requests.post")
    def test_upstream_400_is_not_retryable(self, post):
        post.return_value = mock.Mock(status_code=400)
        post.return_value.json.return_value = {"error": {"code": "bad_request", "message": "bad"}}
        body = self.client.post(URL, {"message": "hi"}, format="json").json()
        self.assertFalse(body["error"]["retryable"])
