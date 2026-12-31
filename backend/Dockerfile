# Backend production image (#137): multi-stage, no build tools or dev deps at runtime,
# static files collected at build time, gunicorn (backend/gunicorn command in the compose overlay).
FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
# Skip the machine-specific "-e file:///..." line in requirements.txt
RUN grep -v '^-e ' requirements.txt > req.txt \
 && python -m venv /opt/venv && /opt/venv/bin/pip install -r req.txt \
 && find /opt/venv -name '__pycache__' -prune -exec rm -rf {} +
# Embeddings model (#64/#142, fastembed ONNX): baked at build time when fastembed is a dependency.
ENV FASTEMBED_CACHE_PATH=/opt/models FASTEMBED_CACHE_DIR=/opt/models
RUN mkdir -p /opt/models && if /opt/venv/bin/python -c "import fastembed" 2>/dev/null; then \
      /opt/venv/bin/python -c "from fastembed import TextEmbedding as T; list(T('BAAI/bge-small-en-v1.5', cache_dir='/opt/models').embed(['warm']))"; \
    else echo "fastembed not installed yet: no model to bake"; fi

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH" \
    FASTEMBED_CACHE_PATH=/opt/models FASTEMBED_CACHE_DIR=/opt/models HF_HUB_OFFLINE=1
COPY --from=build /opt/venv /opt/venv
COPY --from=build /opt/models /opt/models
WORKDIR /app
COPY . .
# collectstatic needs importable settings only: throwaway key, never used at runtime.
RUN DJANGO_SECRET_KEY=build-only DJANGO_DEBUG=True python manage.py collectstatic --noinput >/dev/null \
 && useradd --uid 10001 --create-home app && mkdir -p /app/media && chown app /app/media
USER app
EXPOSE 8000
# Workers/threads via env (WEB_CONCURRENCY, GUNICORN_THREADS). Each worker that serves a search
# loads its own bge copy (~130 MB, ONNX sessions can't be shared across fork), see PROD-MAC.md.
CMD ["sh", "-c", "exec gunicorn src.core.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${WEB_CONCURRENCY:-1} --threads ${GUNICORN_THREADS:-8} --timeout 40 --access-logfile - --error-logfile -"]
