"""gunicorn settings (#77). Every value can be overridden with an env var.

Run: gunicorn -c gunicorn.conf.py src.core.wsgi:application
"""
import multiprocessing
import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
# Default 1: one fastembed/ONNX model copy per worker; prod budget is 1 worker (orchestrator decision, #139).
workers = int(os.getenv("WEB_CONCURRENCY", "1"))
threads = int(os.getenv("GUNICORN_THREADS", "4"))  # the AI chat call waits on I/O
worker_class = "gthread"
# Must be above AI_CHAT_TIMEOUT_SECONDS (25) so slow chats get the friendly error, not a killed worker.
timeout = int(os.getenv("GUNICORN_TIMEOUT", "40"))
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))  # recycle workers (memory)
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "100"))
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
forwarded_allow_ips = os.getenv("FORWARDED_ALLOW_IPS", "*")  # behind Render's proxy
