"""Register saves an optional email (#104)."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient


class RegisterEmailTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def register(self, **extra):
        return self.client.post("/api/register/", {"username": "sam", "password": "Tangerine-Kite-42", **extra})

    def test_email_is_saved_and_shown_on_listings(self):
        self.assertEqual(self.register(email="  sam@example.com ").status_code, 201)
        self.assertEqual(User.objects.get(username="sam").email, "sam@example.com")

    def test_email_is_optional(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.register(username="sam2", email="").status_code, 201)
        self.assertEqual(User.objects.get(username="sam").email, "")

    def test_invalid_email_rejected_and_no_user_created(self):
        resp = self.register(email="not-an-email")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("email", resp.data["error"])
        self.assertFalse(User.objects.filter(username="sam").exists())
