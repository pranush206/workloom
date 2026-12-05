from functools import lru_cache

import redis
from rq import Queue

from app.config import get_settings

INGESTION_QUEUE = "ingestion"


@lru_cache
def get_redis_connection() -> redis.Redis:
    settings = get_settings()
    return redis.from_url(settings.redis_url)


def get_ingestion_queue() -> Queue:
    return Queue(INGESTION_QUEUE, connection=get_redis_connection())
