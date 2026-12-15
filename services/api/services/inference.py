import os
from functools import lru_cache

import httpx


@lru_cache(maxsize=1)
def client():
    return httpx.Client(timeout=httpx.Timeout(8.0, connect=2.0))


def headers():
    return {'x-worker-token': os.environ.get('SYNTHESIS_TOKEN', '')}


def embed_query(text):
    response = client().post(
        os.getenv('WORKER_URL', 'http://gpu-worker:8001') + '/embed',
        headers=headers(),
        json={'text': 'Represent this sentence for searching relevant passages: ' + text},
    )
    response.raise_for_status()
    return response.json()['embedding']
