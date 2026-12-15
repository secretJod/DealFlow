"""Request ID middleware and JSON logs (#79)."""
import io
import json
import logging

from django.test import TestCase

from src.core.logging import JsonFormatter, RequestIdFilter, request_id_var


class CaptureJson:
    """Attach a JSON handler to a logger for the duration of a with-block."""

    def __init__(self, name):
        self.logger = logging.getLogger(name)
        self.stream = io.StringIO()
        self.handler = logging.StreamHandler(self.stream)
        self.handler.addFilter(RequestIdFilter())
        self.handler.setFormatter(JsonFormatter())

    def __enter__(self):
        self.logger.addHandler(self.handler)
        self.old_level = self.logger.level
        self.logger.setLevel(logging.INFO)
        return self

    def __exit__(self, *exc):
        self.logger.removeHandler(self.handler)
        self.logger.setLevel(self.old_level)

    def lines(self):
        return [json.loads(line) for line in self.stream.getvalue().splitlines()]


class RequestIdTests(TestCase):
    def test_generates_and_echoes_id(self):
        resp = self.client.get("/api/listings/")
        self.assertRegex(resp["X-Request-ID"], r"^[0-9a-f]{32}$")

    def test_keeps_safe_incoming_id(self):
        resp = self.client.get("/api/listings/", HTTP_X_REQUEST_ID="abc-123.x_y")
        self.assertEqual(resp["X-Request-ID"], "abc-123.x_y")

    def test_replaces_unsafe_incoming_id(self):
        for bad in ["a b", "x" * 65, "<script>", "a\nb"]:
            resp = self.client.get("/api/listings/", HTTP_X_REQUEST_ID=bad)
            self.assertNotEqual(resp["X-Request-ID"], bad)
            self.assertRegex(resp["X-Request-ID"], r"^[0-9a-f]{32}$")

    def test_access_log_is_json_with_request_fields(self):
        with CaptureJson("dealflow.access") as cap:
            self.client.get("/api/listings/", HTTP_X_REQUEST_ID="trace-1")
        [line] = cap.lines()
        self.assertEqual(line["request_id"], "trace-1")
        self.assertEqual(line["method"], "GET")
        self.assertEqual(line["path"], "/api/listings/")
        self.assertEqual(line["status"], 200)
        self.assertIsInstance(line["duration_ms"], float)
        self.assertIsNone(line["user_id"])
        self.assertEqual(line["level"], "INFO")

    def test_404_is_logged_too(self):
        with CaptureJson("dealflow.access") as cap:
            self.client.get("/api/nope/")
        self.assertEqual(cap.lines()[0]["status"], 404)

    def test_request_id_reset_after_request(self):
        self.client.get("/api/listings/", HTTP_X_REQUEST_ID="trace-2")
        self.assertEqual(request_id_var.get(), "-")


class JsonFormatterTests(TestCase):
    def test_app_logs_carry_current_request_id_and_exceptions(self):
        token = request_id_var.set("rid-9")
        try:
            with CaptureJson("src.test") as cap:
                try:
                    raise ValueError("boom")
                except ValueError:
                    logging.getLogger("src.test").exception("failed %s", "x", extra={"listing_id": 7})
        finally:
            request_id_var.reset(token)
        [line] = cap.lines()
        self.assertEqual(line["request_id"], "rid-9")
        self.assertEqual(line["msg"], "failed x")
        self.assertEqual(line["listing_id"], 7)
        self.assertIn("ValueError: boom", line["exc"])
