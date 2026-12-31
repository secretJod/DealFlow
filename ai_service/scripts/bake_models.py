"""Download fastembed ONNX models into FASTEMBED_CACHE_PATH at image build time (#137/#141).

Usage: python bake_models.py <model> [rerank:<model>] ...
Each model is loaded once and run on one input, so a broken download fails the build.
"""
import os
import sys

from fastembed import TextEmbedding

cache = os.environ["FASTEMBED_CACHE_PATH"]
for spec in sys.argv[1:]:
    if spec.startswith("rerank:"):
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        name = spec.split(":", 1)[1]
        list(TextCrossEncoder(name, cache_dir=cache).rerank("warm", ["up"]))
    else:
        name = spec
        list(TextEmbedding(name, cache_dir=cache).embed(["warm"]))
    print("baked", name)
