"""Gunicorn configuration for production containers.

Workers are uvicorn workers (ASGI), so WebSockets keep working. Each worker is a separate
process: the in-process WebSocket registry is per-worker, which is why the docs call out a Redis
pub/sub as the next step for multi-replica fan-out.
"""
from __future__ import annotations

import multiprocessing
import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
worker_class = "uvicorn.workers.UvicornWorker"
workers = int(os.getenv("WEB_CONCURRENCY", max(2, min(2 * multiprocessing.cpu_count(), 8))))
threads = int(os.getenv("WORKER_THREADS", "1"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "60"))
graceful_timeout = 30
keepalive = 5
# recycle workers periodically so slow leaks cannot accumulate
max_requests = 2000
max_requests_jitter = 200
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(M)sms ua="%(a)s"'
forwarded_allow_ips = "*"
