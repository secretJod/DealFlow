"""gunicorn settings for the AI service (#85). Every value can be overridden with an env var.

Run: gunicorn -c gunicorn.conf.py app:app

- One worker: torch + encoder + re-ranker take ~1-1.5 GB, and a second copy would not
  fit on a 2 GB instance. Threads handle concurrency (chat requests wait on Groq I/O).
- No --preload: the re-ranker warm-up thread (#62) is started at import time, and
  threads started in the gunicorn master don't survive the fork into the worker.
- timeout must stay above AI_DEADLINE_SECONDS (22 s, #62) so a slow LLM call returns
  the friendly error instead of the worker being killed. It also covers worker boot
  (models load from the image in a few seconds).
"""
import os

bind = f"0.0.0.0:{os.getenv('PORT', '5001')}"
workers = int(os.getenv("WEB_CONCURRENCY", "1"))
worker_class = "gthread"
threads = int(os.getenv("GUNICORN_THREADS", "8"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "35"))
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "2000"))
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "200"))
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
accesslog = "-"
errorlog = "-"
