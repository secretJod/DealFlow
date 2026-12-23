# AI service production image (#137): small, CPU-only, no torch.
# - Embeddings / routing run on ONNX Runtime through fastembed.
# - Models are baked in at build time (no download at boot, works offline).
# - gunicorn instead of the Flask dev server (gunicorn.conf.py).
FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt requirements.prod.txt ./
# requirements.txt (uv.lock export) pins versions; heavy torch-only lines are dropped from it.
RUN grep -vE '^(llama-cpp-python|torch|transformers|sentence-transformers|nvidia-|triton|langchain-huggingface)' requirements.txt > constraints.txt \
 && python -m venv /opt/venv \
 && /opt/venv/bin/pip install -r requirements.prod.txt -c constraints.txt \
 && ! /opt/venv/bin/pip show torch >/dev/null 2>&1

# Bake the ONNX models into the image (#141): router MiniLM, bge-small embeddings, MiniLM reranker.
ENV FASTEMBED_CACHE_PATH=/opt/models FASTEMBED_CACHE_DIR=/opt/models
COPY scripts/bake_models.py /build/
RUN /opt/venv/bin/python /build/bake_models.py \
    sentence-transformers/all-MiniLM-L6-v2 BAAI/bge-small-en-v1.5 rerank:Xenova/ms-marco-MiniLM-L-6-v2 \
 && find /opt/venv -name '__pycache__' -prune -exec rm -rf {} + \
 && find /opt/models -name '*.lock' -delete

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH" \
    FASTEMBED_CACHE_PATH=/opt/models FASTEMBED_CACHE_DIR=/opt/models HF_HUB_OFFLINE=1 PORT=5001
COPY --from=build /opt/venv /opt/venv
COPY --from=build /opt/models /opt/models
WORKDIR /app
COPY *.py ./
RUN useradd --uid 10001 --create-home app
USER app
EXPOSE 5001
CMD ["gunicorn", "-c", "gunicorn.conf.py", "app:app"]
