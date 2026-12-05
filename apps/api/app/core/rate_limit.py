"""Redis-backed rate limiting (slowapi/limits) — shared across API processes, not per-process
in-memory counters that reset on every restart or are meaningless behind multiple workers.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

settings = get_settings()

limiter = Limiter(key_func=get_remote_address, storage_uri=settings.redis_url)
