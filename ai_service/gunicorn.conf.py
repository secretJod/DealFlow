"""gunicorn settings for the AI service (#137). Every value can be overridden with an env var.

Run: gunicorn -c gunicorn.conf.py app:app

- One worker: torch + the router encoder (+ the re-ranker once #62 lands) take most of the
  container's memory, and a second copy would not fit. Threads handle concurrency (chat
  requests mostly wait on Groq I/O).
- No --preload: the re-ranker warm-up thread (#62) starts at import time, and threads started
  in the gunicorn master don't survive the fork into the worker.
- timeout must stay above AI_DEADLINE_SECONDS (22 s, #62) so a slow LLM call returns the
  friendly error instead of the worker being killed. It also bounds worker boot, so the first
  boot (which downloads the models into HF_HOME) is given more time.
"""
import os

bind = f"0.0.0.0:{os.getenv('PORT', '5001')}"
workers = int(os.getenv("WEB_CONCURRENCY", "1"))
worker_class = "gthread"
threads = int(os.getenv("GUNICORN_THREADS", "8"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "300"))  # covers first-boot model download
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "2000"))
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "200"))
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
accesslog = "-"
errorlog = "-"
