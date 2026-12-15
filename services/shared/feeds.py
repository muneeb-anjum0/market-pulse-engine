import os
import threading
import hashlib
from pathlib import Path

import yaml

_DEFAULT = Path(__file__).resolve().parents[2] / 'infra' / 'feeds.yaml'
_LOCK = threading.RLock()
_CACHE = {'fingerprint': None, 'feeds': []}


def get_feeds(enabled_only=True):
    path = Path(os.getenv('FEEDS_FILE', _DEFAULT))
    content = path.read_bytes()
    stat = path.stat()
    fingerprint = (stat.st_mtime_ns, stat.st_size, hashlib.sha256(content).digest())
    with _LOCK:
        if _CACHE['fingerprint'] != fingerprint:
            document = yaml.safe_load(content) or {}
            feeds = document.get('feeds', [])
            seen = set()
            for feed in feeds:
                if feed.get('id') in seen or not feed.get('urls'):
                    raise ValueError(f'Invalid or duplicate feed entry: {feed.get("id")}')
                seen.add(feed['id'])
            _CACHE.update(fingerprint=fingerprint, feeds=feeds)
        feeds = _CACHE['feeds']
        return [feed for feed in feeds if feed.get('enabled', True)] if enabled_only else list(feeds)
