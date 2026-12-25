"""Only a listing's owner may edit or delete it (issue #82)."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from src.listings.models import Listing


@override_settings(EMBEDDINGS_ON_SAVE=False)
class ListingOwnerPermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password="pw-123456!")
        self.other = User.objects.create_user("intruder", password="pw-123456!")
        self.listing = Listing.objects.create(
            title="Bike", description="Road bike", price=Decimal("5000"),
            category="Sports", location="Pune", owner=self.owner,
        )
        self.url = f"/api/listings/{self.listing.pk}/"
        self.client = APIClient()

    def test_anyone_can_read(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_anonymous_cannot_edit(self):
        self.assertEqual(self.client.patch(self.url, {"title": "x"}).status_code, 401)

    def test_other_user_cannot_patch_put_or_delete(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.patch(self.url, {"title": "hacked"}).status_code, 403)
        self.assertEqual(self.client.put(self.url, {
            "title": "hacked", "description": "d", "price": "1", "category": "c", "location": "l",
        }).status_code, 403)
        self.assertEqual(self.client.delete(self.url).status_code, 403)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.title, "Bike")

    def test_owner_can_patch_and_delete(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.patch(self.url, {"title": "Fast bike"}).status_code, 200)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.title, "Fast bike")
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertFalse(Listing.objects.filter(pk=self.listing.pk).exists())
