"""Router accuracy on the labelled intent set (needs the bge-small model).

Run: cd ai_service && uv run pytest tests/test_router_intents.py
Skipped when the model/router cannot load (e.g. offline CI).
"""
import pytest

from evals.eval_intents import HOLDOUT_PATH, LABELS_PATH, evaluate, load_examples

router = pytest.importorskip("router", reason="semantic router / encoder model unavailable")


def test_labelled_set_meets_target():
    examples, target = load_examples(LABELS_PATH)
    accuracy, rows, _ = evaluate(router.get_intent, examples)
    misses = [(r["text"], r["intent"], r["predicted"]) for r in rows if not r["ok"]]
    assert accuracy >= target, f"accuracy {accuracy:.1%} < {target:.0%}; misses: {misses}"


@pytest.mark.parametrize("text,intent", [
    ("Show me iPhones under 50000", "product_search"),   # bot-test regression
    ("sell my macbook", "selling_help"),                 # bot-test regression
])
def test_reported_misroutes_are_fixed(text, intent):
    assert router.get_intent(text) == intent


def test_holdout_is_reported(capsys):
    """Honest generalisation score; reported, not enforced (see Docs/intent-router.md)."""
    examples, _ = load_examples(HOLDOUT_PATH)
    accuracy, _, _ = evaluate(router.get_intent, examples)
    print(f"holdout accuracy: {accuracy:.1%}")
    assert accuracy >= 0.8
