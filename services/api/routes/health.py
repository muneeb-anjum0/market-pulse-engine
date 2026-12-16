import json
import os
import time
from functools import lru_cache

from fastapi import APIRouter
from redis import Redis

router = APIRouter()


@lru_cache(maxsize=1)
def redis_client():
    return Redis.from_url(os.environ['REDIS_URL'], decode_responses=True)


def parse_metrics(values):
    parsed = {}
    for field, value in values.items():
        if field == 'feed_failures':
            try:
                parsed[field] = json.loads(value)
            except (TypeError, ValueError):
                parsed[field] = []
            continue
        if field in {'last_refreshed_at', 'worker_id', 'role'}:
            parsed[field] = value
            continue
        try:
            parsed[field] = float(value)
        except (TypeError, ValueError):
            parsed[field] = value
    return parsed


@router.get('/health')
def health():
    redis = redis_client()
    counts = {key: int(float(value)) for key, value in redis.hgetall('telemetry:queue').items() if key != 'timestamp'}
    metrics = {
        key: parse_metrics(redis.hgetall('telemetry:' + key))
        for key in ('gpu_worker', 'scraper')
    }
    stale = {
        key: time.time() - float(value.get('timestamp', 0)) > (
            max(600, int(os.getenv('SCRAPE_INTERVAL_SECONDS', '300')) + 120) if key == 'scraper' else 180
        )
        for key, value in metrics.items()
    }
    return {
        'queue': {key: counts.get(key, 0) for key in ('pending', 'processing', 'done', 'failed')},
        **metrics,
        'stale': stale,
        'synthesis': json.loads(redis.get('synthesis:state') or '{}'),
        'last_refreshed_at': metrics['scraper'].get('last_refreshed_at'),
        'timestamp': time.time(),
    }
