"""Download the HuggingFace models listed in hf-models.txt into HF_HOME.

Used by CI so tests don't hit the Hub on every run (the cache is restored by
actions/cache). Skips quietly if huggingface_hub isn't installed in this env.
"""
import pathlib
import sys

try:
    from huggingface_hub import snapshot_download
except ImportError:
    print("huggingface_hub not installed; skipping model prefetch")
    sys.exit(0)

models_file = pathlib.Path(__file__).with_name("hf-models.txt")
for line in models_file.read_text().splitlines():
    repo_id = line.split("#", 1)[0].strip()
    if repo_id:
        path = snapshot_download(repo_id)
        print(f"cached {repo_id} -> {path}")
