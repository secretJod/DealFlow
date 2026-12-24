"""Auth throttling and password validation (#78)."""
import os
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient


class AuthHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User.objects.create_user("alice", password="Str0ng-pass-phrase")

    def tearDown(self):
        cache.clear()

    @mock.patch.dict(os.environ, {"AUTH_RATE": "3/min"})
    def test_login_is_throttled(self):
        codes = [self.client.post("/api/token/", {"username": "alice", "password": "wrong"}).status_code
                 for _ in range(4)]
        self.assertEqual(codes, [401, 401, 401, 429])

    @mock.patch.dict(os.environ, {"AUTH_RATE": "2/min"})
    def test_refresh_is_throttled(self):
        codes = [self.client.post("/api/token/refresh/", {"refresh": "bad"}).status_code for _ in range(3)]
        self.assertEqual(codes[-1], 429)

    @mock.patch.dict(os.environ, {"AUTH_REGISTER_RATE": "2/hour"})
    def test_register_is_throttled(self):
        codes = [self.client.post("/api/register/", {"username": f"u{i}", "password": "Str0ng-pass-phrase"}).status_code
                 for i in range(3)]
        self.assertEqual(codes, [201, 201, 429])

    def test_login_still_works(self):
        resp = self.client.post("/api/token/", {"username": "alice", "password": "Str0ng-pass-phrase"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("access", resp.data)

    def test_weak_passwords_rejected(self):
        for pw in ["short1", "password123", "12345678901", "bobsmith99"]:
            resp = self.client.post("/api/register/", {"username": "bobsmith99", "password": pw})
            self.assertEqual(resp.status_code, 400, pw)
            self.assertIn("error", resp.data)
        self.assertFalse(User.objects.filter(username="bobsmith99").exists())

    def test_strong_password_accepted(self):
        resp = self.client.post("/api/register/", {"username": "carol", "password": "Tangerine-Kite-42"})
        self.assertEqual(resp.status_code, 201)

    def test_missing_fields_keep_old_error(self):
        resp = self.client.post("/api/register/", {"username": "dave"})
        self.assertEqual(resp.status_code, 400)
