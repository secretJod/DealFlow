"""Issue #8: GET /api/profile/ returns the logged-in user's own listings."""
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from src.listings.models import Listing


@override_settings(EMBEDDINGS_ON_SAVE=False)
class ProfileAPITests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", password="pw")
        self.bob = User.objects.create_user("bob", password="pw")
        common = dict(description="d", price=10, category="Misc", location="Pune")
        self.a1 = Listing.objects.create(title="Alice old", owner=self.alice, **common)
        self.a2 = Listing.objects.create(title="Alice new", owner=self.alice, **common)
        Listing.objects.create(title="Bob's", owner=self.bob, **common)
        self.client = APIClient()

    def test_requires_auth(self):
        self.assertEqual(self.client.get("/api/profile/").status_code, 401)

    def test_returns_only_own_listings(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(self.alice)}")
        response = self.client.get("/api/profile/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(sorted(l["title"] for l in response.json()), ["Alice new", "Alice old"])
        self.assertTrue(all(l["owner"] == "alice" for l in response.json()))

    def test_user_without_listings_gets_empty_list(self):
        carol = User.objects.create_user("carol", password="pw")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(carol)}")
        self.assertEqual(self.client.get("/api/profile/").json(), [])

    def test_profile_is_read_only(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(self.alice)}")
        self.assertEqual(self.client.post("/api/profile/", {}).status_code, 405)
