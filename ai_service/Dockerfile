# AI service image (#137). Used by dev compose and production (prod-mac, arm64).
# - CPU-only torch: the PyTorch CPU index provides torch==X+cpu (checked for linux arm64 and
#   x86_64; no NVIDIA packages), far smaller than the default build.
# - gunicorn instead of the Flask dev server (see gunicorn.conf.py).
# - HuggingFace models are NOT baked in: they go to HF_HOME, a named volume in production,
#   so they download once on first boot and survive every release.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf

WORKDIR /app

# requirements.txt is generated from uv.lock (pinned).
COPY requirements.txt .
RUN pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu \
 && python -c "import torch; assert not torch.version.cuda, 'CUDA torch installed'; print('torch', torch.__version__)"

COPY . .

RUN useradd --uid 10001 --create-home app && mkdir -p /opt/hf && chown app /opt/hf
USER app

ENV PORT=5001
EXPOSE 5001
CMD ["gunicorn", "-c", "gunicorn.conf.py", "app:app"]
