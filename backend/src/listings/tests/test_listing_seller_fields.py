"""Phase 2A Listing seller fields and phone privacy (#118)."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from src.listings.models import Listing
from src.listings.phones import normalize_indian_phone

BASE = {"title": "iPhone 13", "description": "128GB, blue", "price": "42000",
        "category": "Mobiles", "location": "Pune"}


class PhoneNormalizeTests(SimpleTestCase):
    def test_accepts_common_indian_formats(self):
        for raw in ["9876543210", "98765 43210", "+91 98765-43210", "09876543210", "919876543210", "+919876543210"]:
            self.assertEqual(normalize_indian_phone(raw), "+919876543210", raw)

    def test_blank_stays_blank(self):
        self.assertEqual(normalize_indian_phone(""), "")
        self.assertEqual(normalize_indian_phone(None), "")

    def test_rejects_invalid(self):
        for raw in ["12345", "5876543210", "+1 415 555 0100", "98765432101", "abcdefghij", "+9198765"]:
            with self.assertRaises(ValidationError, msg=raw):
                normalize_indian_phone(raw)


@override_settings(EMBEDDINGS_ON_SAVE=False)
class ListingSellerFieldApiTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.seller)

    def create(self, **extra):
        return self.client.post("/api/listings/", {**BASE, **extra}, format="json")

    def test_create_with_new_fields(self):
        resp = self.create(condition="like_new", brand="Apple", age_months=14,
                           phone="98765 43210", whatsapp="+91 91234 56789", contact_consent=True)
        self.assertEqual(resp.status_code, 201, resp.data)
        listing = Listing.objects.get()
        self.assertEqual((listing.phone, listing.whatsapp), ("+919876543210", "+919123456789"))
        self.assertEqual(listing.condition, "like_new")
        self.assertEqual(listing.price_source, "self")
        self.assertEqual(listing.status, "published")

    def test_phone_and_whatsapp_never_returned(self):
        resp = self.create(phone="9876543210", whatsapp="9876543210", contact_consent=True)
        listing_id = resp.data["id"]
        anon = APIClient()
        for body in [resp.data, anon.get(f"/api/listings/{listing_id}/").data, anon.get("/api/listings/").data[0]]:
            self.assertNotIn("phone", body)
            self.assertNotIn("whatsapp", body)
            self.assertNotIn("9876543210", str(body))
            self.assertTrue(body["has_contact"])
            self.assertTrue(body["has_phone"])
            self.assertTrue(body["has_whatsapp"])

    def test_has_contact_false_without_consent(self):
        resp = self.create(phone="9876543210", contact_consent=False)
        self.assertFalse(resp.data["has_contact"])
        self.assertFalse(resp.data["has_phone"])
        self.assertFalse(resp.data["has_whatsapp"])

    def test_multipart_string_booleans(self):
        data = {**BASE, "condition": "good", "contact_consent": "true", "phone": "+919876543210"}
        resp = self.client.post("/api/listings/", data, format="multipart")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertTrue(resp.data["has_phone"])
        self.assertTrue(resp.data["has_whatsapp"])  # falls back to the phone

    def test_invalid_phone_rejected(self):
        resp = self.create(phone="12345")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("phone", resp.data)

    def test_price_must_be_positive(self):
        for bad in ["0", "-10"]:
            resp = self.create(price=bad)
            self.assertEqual(resp.status_code, 400, bad)
            self.assertIn("price", resp.data)

    def test_invalid_choice_rejected(self):
        self.assertEqual(self.create(condition="mint").status_code, 400)
        self.assertEqual(self.create(price_source="guess").status_code, 400)

    def test_status_is_read_only(self):
        resp = self.create(status="draft")
        self.assertEqual(resp.data["status"], "published")

    def test_unpublished_listings_hidden_from_public(self):
        hidden = Listing.objects.create(owner=self.seller, price=Decimal("10"), status="draft",
                                        **{k: v for k, v in BASE.items() if k != "price"})
        anon = APIClient()
        self.assertEqual(anon.get("/api/listings/").data, [])
        self.assertEqual(anon.get(f"/api/listings/{hidden.pk}/").status_code, 404)
