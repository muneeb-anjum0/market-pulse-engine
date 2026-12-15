import hashlib
import json
import os
from functools import lru_cache

from redis import Redis


@lru_cache(maxsize=1)
def client():
    return Redis.from_url(os.environ['REDIS_URL'], decode_responses=True)


def key(query, sentiment, limit):
    parts = (
        query.strip().casefold(),
        sentiment or 'all',
        str(limit),
        os.getenv('SEARCH_MIN_RERANK_SCORE', '0.0'),
        os.getenv('SEARCH_MIN_SIMILARITY', '0.35'),
    )
    digest = hashlib.sha256('\0'.join(parts).encode()).hexdigest()
    return 'search:event:v4:' + digest


def get(query, sentiment, limit):
    try:
        value = client().get(key(query, sentiment, limit))
        return json.loads(value) if value else None
    except Exception:
        return None


def put(query, sentiment, limit, payload):
    try:
        ttl = max(1, int(os.getenv('SEARCH_CACHE_TTL_SECONDS', '30')))
        client().set(key(query, sentiment, limit), json.dumps(payload, separators=(',', ':')), ex=ttl)
    except Exception:
        return
