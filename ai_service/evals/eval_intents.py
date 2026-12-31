"""Score ai_service/router.py on the labelled set (evals/intent_labels.json).

    cd ai_service && uv run python -m evals.eval_intents [--holdout] [--verbose]

Prints accuracy, a per-intent breakdown and a confusion matrix; exits 1 if
accuracy is below the target in the JSON (0.9). QA's eval suite (#26) reuses
`load_examples()` and `evaluate()`.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

LABELS_PATH = Path(__file__).with_name("intent_labels.json")
HOLDOUT_PATH = Path(__file__).with_name("intent_holdout.json")


def load_examples(path=LABELS_PATH):
    data = json.loads(Path(path).read_text())
    return data["examples"], data.get("target_accuracy", 0.9)


def evaluate(classify, examples):
    """classify(text) -> intent name or None. Returns (accuracy, rows, confusion)."""
    rows, confusion = [], defaultdict(Counter)
    for ex in examples:
        predicted = classify(ex["text"])
        rows.append({**ex, "predicted": predicted, "ok": predicted == ex["intent"]})
        confusion[str(ex["intent"])][str(predicted)] += 1
    accuracy = sum(r["ok"] for r in rows) / len(rows)
    return accuracy, rows, confusion


def main(argv):
    from router import get_intent

    path = HOLDOUT_PATH if "--holdout" in argv else LABELS_PATH
    examples, target = load_examples(path)
    print(f"Set: {path.name}")
    accuracy, rows, confusion = evaluate(get_intent, examples)
    labels = ["product_search", "selling_help", "policy_search", "None"]
    print(f"Intent accuracy: {accuracy:.1%} on {len(rows)} examples (target {target:.0%})\n")
    print("expected \\ predicted".ljust(22) + "".join(l[:14].rjust(16) for l in labels))
    for exp in labels:
        print(exp.ljust(22) + "".join(str(confusion[exp][p]).rjust(16) for p in labels))
    misses = [r for r in rows if not r["ok"]]
    if misses or "--verbose" in argv:
        print("\nMisclassified:" if misses else "")
        for r in misses:
            print(f"  {r['text']!r}: expected {r['intent']}, got {r['predicted']}")
    return 0 if accuracy >= target else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
