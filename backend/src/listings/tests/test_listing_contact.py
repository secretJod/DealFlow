"""GET /api/listings/<id>/contact/ (#110)."""
import os
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from src.listings.models import Listing


@override_settings(EMBEDDINGS_ON_SAVE=False)
class ListingContactTests(TestCase):
    def setUp(self):
        cache.clear()
        self.seller = User.objects.create_user("seller", password="x")
        self.buyer = User.objects.create_user("buyer", password="x")
        self.listing = self.make(phone="+919876543210", whatsapp="+919123456789", contact_consent=True)
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)

    def tearDown(self):
        cache.clear()

    def make(self, **kw):
        return Listing.objects.create(title="Bike", description="d", price=Decimal("5000"), category="c",
                                      location="Pune", owner=self.seller, **kw)

    def url(self, listing):
        return f"/api/listings/{listing.pk}/contact/"

    def test_logged_in_buyer_gets_numbers_and_wa_link(self):
        resp = self.client.get(self.url(self.listing))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data, {"phone": "+919876543210", "whatsapp": "+919123456789",
                                     "whatsapp_url": "https://wa.me/919123456789"})
        self.assertEqual(resp["Cache-Control"], "private, no-store")

    def test_whatsapp_falls_back_to_phone(self):
        listing = self.make(phone="+919876543210", contact_consent=True)
        resp = self.client.get(self.url(listing))
        self.assertEqual(resp.data["whatsapp_url"], "https://wa.me/919876543210")

    def test_anonymous_gets_401(self):
        self.assertEqual(APIClient().get(self.url(self.listing)).status_code, 401)

    def test_no_consent_is_404(self):
        listing = self.make(phone="+919876543210", contact_consent=False)
        resp = self.client.get(self.url(listing))
        self.assertEqual(resp.status_code, 404)
        self.assertNotIn("98765", str(resp.data))

    def test_consent_without_numbers_is_404(self):
        self.assertEqual(self.client.get(self.url(self.make(contact_consent=True))).status_code, 404)

    def test_seller_can_hide_number_any_time(self):
        self.listing.contact_consent = False
        self.listing.save()
        self.assertEqual(self.client.get(self.url(self.listing)).status_code, 404)

    def test_unpublished_listing_is_404(self):
        listing = self.make(phone="+919876543210", contact_consent=True, status="draft")
        self.assertEqual(self.client.get(self.url(listing)).status_code, 404)

    @mock.patch.dict(os.environ, {"CONTACT_REVEAL_RATE": "2/hour"})
    def test_throttled_per_user(self):
        codes = [self.client.get(self.url(self.listing)).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
        other = APIClient()
        other.force_authenticate(self.seller)
        self.assertEqual(other.get(self.url(self.listing)).status_code, 200)  # separate bucket
