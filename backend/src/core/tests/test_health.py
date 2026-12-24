"""Tests for GET /api/health/ (issue #76)."""
import os
from unittest import mock

import requests
from django.test import TestCase
from rest_framework.test import APIClient

from src.core import health


def ai_up(*args, **kwargs):
    return mock.Mock(status_code=200)


def ai_down(*args, **kwargs):
    raise requests.ConnectionError("refused")


class HealthEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def get(self):
        return self.client.get("/api/health/")

    @mock.patch("src.core.health.requests.get", side_effect=ai_up)
    def test_all_ok(self, _):
        resp = self.get()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "ok")
        self.assertTrue(resp.data["checks"]["database"]["ok"])
        self.assertTrue(resp.data["checks"]["pgvector"]["ok"])
        self.assertTrue(resp.data["checks"]["pgvector"]["version"])
        self.assertTrue(resp.data["checks"]["ai_service"]["ok"])
        self.assertEqual(resp["Cache-Control"], "no-store")

    @mock.patch("src.core.health.requests.get", side_effect=ai_up)
    def test_public_no_auth_needed(self, _):
        resp = self.client.get("/api/health/", HTTP_AUTHORIZATION="Bearer garbage")
        self.assertEqual(resp.status_code, 200)

    @mock.patch("src.core.health.requests.get", side_effect=ai_down)
    def test_ai_down_is_degraded_not_fatal(self, _):
        resp = self.get()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "degraded")
        self.assertFalse(resp.data["checks"]["ai_service"]["ok"])
        self.assertNotIn("refused", str(resp.data))  # no error details leak

    @mock.patch.dict(os.environ, {"HEALTH_REQUIRE_AI": "True"})
    @mock.patch("src.core.health.requests.get", side_effect=ai_down)
    def test_ai_down_fatal_when_required(self, _):
        resp = self.get()
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data["status"], "down")

    @mock.patch("src.core.health.requests.get", return_value=mock.Mock(status_code=503))
    def test_ai_non_200_is_not_ok(self, _):
        self.assertFalse(self.get().data["checks"]["ai_service"]["ok"])

    @mock.patch("src.core.health.requests.get", side_effect=ai_up)
    @mock.patch("src.core.health.check_database", side_effect=RuntimeError("db gone"))
    def test_db_down_is_503(self, *_):
        resp = self.get()
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data["status"], "down")
        self.assertFalse(resp.data["checks"]["database"]["ok"])
        self.assertNotIn("db gone", str(resp.data))

    @mock.patch("src.core.health.requests.get", side_effect=ai_up)
    @mock.patch("src.core.health.check_pgvector", return_value={"ok": False, "version": None})
    def test_pgvector_missing_is_503(self, *_):
        self.assertEqual(self.get().status_code, 503)

    def test_ai_health_url_strips_chat_paths(self):
        for value, expected in [
            ("http://ai:5001", "http://ai:5001/health"),
            ("http://ai:5001/", "http://ai:5001/health"),
            ("http://ai:5001/chat", "http://ai:5001/health"),
            ("http://ai:5001/v2/chat", "http://ai:5001/health"),
        ]:
            with mock.patch.dict(os.environ, {"FLASK_AI_URL": value}):
                self.assertEqual(health.ai_health_url(), expected)
