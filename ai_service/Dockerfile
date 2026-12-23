# AI service production image (#85).
# - CPU-only torch wheels (~200 MB instead of multi-GB CUDA builds)
# - HuggingFace models baked in at build time, so boot never downloads them
# - gunicorn (one worker, threads); see gunicorn.conf.py
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf

WORKDIR /app

# requirements.txt is generated from uv.lock (pinned). The extra index provides
# torch==X+cpu, which pip prefers over the CUDA build for the same pinned version.
COPY requirements.txt .
RUN pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu \
 && python -c "import torch; assert not torch.version.cuda, 'CUDA torch installed'; print('torch', torch.__version__)"

# Models used at runtime: semantic-router encoder (main: MiniLM; #72: bge-small),
# listing-query embeddings (bge-small) and the RAG re-ranker (#62).
# Override with --build-arg HF_MODELS="..." if a model env var changes.
ARG HF_MODELS="sentence-transformers/all-MiniLM-L6-v2 BAAI/bge-small-en-v1.5 cross-encoder/ms-marco-MiniLM-L-6-v2"
RUN python -c "import sys; from huggingface_hub import snapshot_download; [print('baked', m, snapshot_download(m)) for m in sys.argv[1:]]" $HF_MODELS

COPY . .

# Runtime must not reach the Hub: every model comes from the image.
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PORT=5001
EXPOSE 5001
CMD ["gunicorn", "-c", "gunicorn.conf.py", "app:app"]
