"""Tests for the AI service GET /health (issue #76)."""
import pytest
from flask import Flask

from health import bp


@pytest.fixture
def client():
    app = Flask(__name__)
    app.register_blueprint(bp)
    return app.test_client()


def test_health_ok_when_key_set(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("GROQ_MODEL", "some/model")
    resp = client.get("/health")
    assert resp.status_code == 200
    assert {k: resp.json[k] for k in ("status", "llm_configured", "model")} == \
        {"status": "ok", "llm_configured": True, "model": "some/model"}
    assert resp.json["reranker"] in {"ready", "loading", "failed", "unavailable"}
    assert resp.headers["Cache-Control"] == "no-store"


def test_health_503_without_key(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.json["status"] == "down"
    assert resp.json["llm_configured"] is False


def test_health_never_leaks_key(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "secret-key-123")
    assert b"secret-key-123" not in client.get("/health").data


def test_app_registers_health_route():
    src = open(__file__.replace("tests/test_health.py", "app.py")).read()
    assert "app.register_blueprint(health_bp)" in src
