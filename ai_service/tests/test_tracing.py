"""LangSmith tracing (#234): no-op without a key, PII scrubbed, tags per agent."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tracing  # noqa: E402
from multiagent.supervisor import Supervisor  # noqa: E402


def test_disabled_without_key(monkeypatch):
    for k in ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert not tracing.enabled()
    with tracing.run("seller", "bike", 7):
        pass
    monkeypatch.setenv("LANGSMITH_API_KEY", "x")
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    assert not tracing.enabled()


def test_scrub_removes_phone_email_and_contact_fields():
    out = tracing.scrub({"text": "call 9876543210 or a.b@x.in", "phone": "+919876543210", "has_phone": True,
                         "nested": [{"whatsapp": "9876543210", "contact": True}]})
    assert "9876543210" not in str(out) and "a.b@x.in" not in str(out)
    assert out["phone"] == "[hidden]" and out["has_phone"] is True and out["nested"][0]["contact"] is True


def test_tags_and_metadata_have_no_pii():
    tags, meta = tracing.tags_for("buyer", "car", 42)
    assert tags == ["agent:buyer", "item_type:car"] and meta == {"agent": "buyer", "item_type": "car", "user_id": 42}
    assert "user_id" not in tracing.tags_for("seller", None, "a@b.c")[1]


def test_traceable_helpers_work_without_key(monkeypatch):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    from seller.agent import combine as AX
    assert AX.combine([], [], [], {"category": "Vehicles"})["suggested"] is None


def test_supervisor_tags_run_when_enabled(monkeypatch):
    seen = {}
    monkeypatch.setattr(tracing, "enabled", lambda: True)

    import contextlib

    @contextlib.contextmanager
    def fake_run(agent, item_type=None, user_id=None, thread=None):
        seen.update(agent=agent, item_type=item_type, user_id=user_id, thread=thread)
        yield
    monkeypatch.setattr(tracing, "run", fake_run)
    sup = Supervisor({"sell": lambda k, e, f: {"state": {"node": "x"}, "usage": {}}},
                     current={"sell": lambda k: {"understood": {"item_type": "bike"}}})
    sup.step("sell", 5, {"type": "hello"}, None, user_id=9)
    assert seen == {"agent": "seller", "item_type": "bike", "user_id": 9, "thread": 5}
