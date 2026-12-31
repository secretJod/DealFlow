"""Download the fastembed (ONNX) models listed in hf-models.txt into FASTEMBED_CACHE_PATH.

Used by CI so tests don't hit the Hub on every run (the cache is restored by
actions/cache). Skips quietly if fastembed isn't installed in this env.
"""
import os
import pathlib
import sys

try:
    from fastembed import TextEmbedding
    from fastembed.rerank.cross_encoder import TextCrossEncoder
except ImportError:
    print("fastembed not installed; skipping model prefetch")
    sys.exit(0)

cache_dir = os.environ.get("FASTEMBED_CACHE_PATH") or None
loaders = {"embed": TextEmbedding, "rerank": TextCrossEncoder}
for line in pathlib.Path(__file__).with_name("hf-models.txt").read_text().splitlines():
    line = line.split("#", 1)[0].strip()
    if not line:
        continue
    kind, name = line.split()
    loaders[kind](model_name=name, cache_dir=cache_dir)
    print(f"cached {kind} {name} -> {cache_dir or 'fastembed default cache'}")
