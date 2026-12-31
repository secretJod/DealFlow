"""Issue #20 / ADR 0002: AIChatView speaks contract v2 (no inventory dump)."""
from unittest import mock

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APITestCase

from src.listings.models import Listing

URL = "/api/ai/chat/"


def ai_ok(**body):
    resp = mock.Mock(status_code=200)
    resp.json.return_value = {"intent": "product_search", "reply": "ok", "cited_listing_ids": [], **body}
    return resp


class AIChatV2Tests(APITestCase):
    def setUp(self):
        cache.clear()  # throttle history lives in the cache
        self.user = User.objects.create_user("alice", password="pw")
        self.bike = Listing.objects.create(title="Trek bike", description="road bike", price=12500,
                                           category="Bikes", location="Pune", owner=self.user)
        self.lamp = Listing.objects.create(title="Lamp", description="desk lamp", price=500,
                                           category="Home", location="Pune", owner=self.user)

    @mock.patch("src.listings.views.requests.post")
    def test_sends_v2_payload_without_inventory(self, post):
        post.return_value = ai_ok()
        self.client.force_authenticate(self.user)
        self.client.post(URL, {"message": "road bike"}, format="json")
        url = post.call_args.args[0]
        payload = post.call_args.kwargs["json"]
        self.assertTrue(url.endswith("/v2/chat"))
        self.assertEqual(payload, {"user_id": self.user.id, "conversation_id": f"user:{self.user.id}",
                                   "message": "road bike"})
        self.assertNotIn("inventory", payload)
        self.assertIn("X-Request-ID", post.call_args.kwargs["headers"])

    @mock.patch("src.listings.views.requests.post")
    def test_hydrates_cited_listings_in_order_and_drops_unknown_ids(self, post):
        self.client.force_authenticate(self.user)
        post.return_value = ai_ok(reply="[listing:%d] [listing:%d]" % (self.lamp.id, self.bike.id),
                                  cited_listing_ids=[self.lamp.id, 99999, self.bike.id])
        res = self.client.post(URL, {"message": "stuff"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual([c["id"] for c in res.data["listings"]], [self.lamp.id, self.bike.id])
        self.assertEqual(set(res.data["listings"][0]), {"id", "title", "price", "location", "image_url", "category"})  # agreed card shape (#73)

    @mock.patch("src.listings.views.requests.post")
    def test_anonymous_user_is_401_and_ai_not_called(self, post):
        res = self.client.post(URL, {"message": "hi"}, format="json")
        self.assertEqual(res.status_code, 401)
        post.assert_not_called()

    @mock.patch("src.listings.views.AIChatThrottle.rate", "2/min")
    @mock.patch("src.listings.views.requests.post")
    def test_per_user_rate_limit_is_429(self, post):
        from django.core.cache import cache
        cache.clear()
        post.return_value = ai_ok()
        self.client.force_authenticate(self.user)
        codes = [self.client.post(URL, {"message": "hi"}, format="json").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    def test_empty_message_is_400(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post(URL, {"message": "  "}, format="json").status_code, 400)

    @mock.patch("src.listings.views.requests.post", side_effect=requests.Timeout)
    def test_timeout_maps_to_504(self, _):
        self.client.force_authenticate(self.user)
        res = self.client.post(URL, {"message": "hi"}, format="json")
        self.assertEqual(res.status_code, 504)
        self.assertEqual(res.data["error"]["code"], "ai_timeout")

    @mock.patch("src.listings.views.requests.post")
    def test_ai_error_code_is_forwarded(self, post):
        self.client.force_authenticate(self.user)
        post.return_value = mock.Mock(status_code=502)
        post.return_value.json.return_value = {"error": {"code": "retrieval_failed", "message": "search down"}}
        res = self.client.post(URL, {"message": "bike"}, format="json")
        self.assertEqual(res.status_code, 502)
        self.assertEqual(res.data["error"]["code"], "retrieval_failed")
