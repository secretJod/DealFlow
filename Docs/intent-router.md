# Intent router (`ai_service/router.py`)

The router classifies each chat message as `product_search` (buy), `selling_help` (sell / pricing), `policy_search` (shipping, returns, refunds, support) or `None` (small talk; the generic assistant answers).

## How it works
1. **Semantic match** ([semantic-router](https://github.com/aurelio-labs/semantic-router)).
   - The message is compared against 17–24 example phrases per route, embedded with `BAAI/bge-small-en-v1.5` (the same model as listing search, #17). `ROUTER_ENCODER_MODEL` overrides it.
   - It needs a match score of at least 0.6, otherwise the result is `None`.
2. **Buy/sell tie-breaker** (`intent_rules.py`).
   - The embedding model scores "sell my laptop" and "buy a laptop" as near duplicates, so clear wording decides between them:
     - "my X" with sell or price words (*sell my*, *worth*, *what should I ask/charge*, *put my X up for sale*) → `selling_help`
     - *buy*, *purchase*, *show me*, *do you have/sell*, *looking for*, *available*, *any X under/near* → `product_search`
   - It never overrides `policy_search`. When both kinds of wording appear, the semantic answer is kept.

## Evaluation
```bash
cd ai_service
uv run python -m evals.eval_intents             # labelled set: accuracy, confusion matrix, misses
uv run python -m evals.eval_intents --holdout   # held-out set: the honest score
uv run --with pytest python -m pytest tests/test_intent_rules.py tests/test_router_intents.py
```

| Set | Size | Before (MiniLM, 7/6/4 phrases) | After |
|---|---|---|---|
| `evals/intent_labels.json` (used for tuning) | 69 | 37.8% (on its first 37) | **97.1%** |
| `evals/intent_holdout.json` v2 (never tuned on) | 24 | n/a | **87.5%** |

- **Holdout v1:** the first holdout scored 81.2%, then 84.4% after the encoder switch. Fixing the rule gaps it exposed meant tuning on it, so it was merged into the labelled set and a new v2 was written before any run.
- **Remaining holdout misses:**
  - Two buy requests came out as `None`: *"is there a PS4 controller listed"* and *"do you guys have dumbbells"*.
  - *"what time is it"* came out as `policy_search`.
- **Rule for future changes:** add new phrases to `intent_labels.json`. Don't tune on the holdout; replace it with fresh phrases instead.

QA's eval suite (#26) reuses `evals.eval_intents.load_examples()` and `evaluate()`.

## Deploy note
The encoder is bge-small via **fastembed (ONNX Runtime, no torch)**, using a small `FastEmbedDenseEncoder` on semantic-router's base class. semantic-router's own FastEmbedEncoder pins fastembed<0.4. The first start downloads the quantized ONNX model (~35 MB); set `FASTEMBED_CACHE_DIR` and bake it into the image.

**Encoder history:** main used `HuggingFaceEncoder()` with its default model, all-MiniLM-L6-v2 (37.8% on the labelled set). #72 first switched to bge-small-en-v1.5, still via HuggingFaceEncoder (mean pooling), which reached 97.1%. **Switching from torch (2026-12-24):** that HuggingFaceEncoder mean-pooled, while fastembed's bge uses CLS pooling (bge's intended method). Similarity scores therefore came out higher, and small talk ("hello", "tell me a joke") started matching product_search at the old threshold of 0.6. A sweep on the labelled set only gave:

| threshold | 0.6 | **0.65** | 0.7 | 0.72 | 0.74 |
|---|---|---|---|---|---|
| labelled accuracy | 89.9% | **95.7%** | 94.2% | 91.3% | 87.0% |

At 0.65, the holdout (checked once, after picking the threshold) is **87.5%, the same as with torch**. The labelled set is 95.7% vs torch's 97.1% (2 examples). torch, transformers, langchain-huggingface and faiss are removed from the AI service; site-packages are now 254 MB.
