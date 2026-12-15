import asyncio
import logging
import os
import signal
import socket
import time
from datetime import datetime, timezone

import httpx
from psycopg_pool import AsyncConnectionPool
from redis.asyncio import Redis

from services.scraper.fetcher import fetch_feed, isolated_poll
from services.scraper.registry import INTERVAL, registry

log = logging.getLogger(__name__)


def worker_id():
    return os.getenv('WORKER_ID') or f'{socket.gethostname()}-{os.getpid()}'


async def main():
    logging.basicConfig(level=os.getenv('LOG_LEVEL', 'INFO'))
    identifier = worker_id()
    redis = Redis.from_url(os.environ['REDIS_URL'], decode_responses=True)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    pool = AsyncConnectionPool(os.environ['DATABASE_URL'], min_size=1, max_size=4, open=False)
    await pool.open()
    next_request = {}
    semaphores = {}
    active = {}

    async def heartbeat():
        while not stop.is_set():
            try:
                metrics = {
                    'worker_id': identifier,
                    'role': 'scraper',
                    'timestamp': time.time(),
                    **active,
                }
                await redis.hset('workers:' + identifier, mapping=metrics)
                await redis.expire('workers:' + identifier, 30)
                await redis.hset('telemetry:scraper', mapping={key: value for key, value in metrics.items() if key != 'worker_id'})
            except Exception:
                log.exception('Scraper heartbeat failed')
            try:
                await asyncio.wait_for(stop.wait(), timeout=5)
            except asyncio.TimeoutError:
                pass

    heartbeat_task = asyncio.create_task(heartbeat())
    timeout = httpx.Timeout(15.0, connect=5.0)
    try:
        async with httpx.AsyncClient(http2=True, timeout=timeout, follow_redirects=True) as client:
            while not stop.is_set():
                started = time.monotonic()
                feeds = list(registry().values())
                tasks = []
                for feed in feeds:
                    for url in feed['urls']:
                        poll = lambda source, target, current=feed: fetch_feed(
                            client, pool, redis, current, target, semaphores, next_request
                        )
                        tasks.append(asyncio.create_task(isolated_poll(poll, feed['id'], url)))
                results = await asyncio.gather(*tasks, return_exceptions=True)
                inserted = sum(value for value in results if isinstance(value, int))
                failed = sum(value is None or isinstance(value, Exception) for value in results)
                refreshed = datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')
                active = {
                    'last_refreshed_at': refreshed,
                    'inserted': inserted,
                    'sources_ok': len(results) - failed,
                    'sources_failed': failed,
                    'batch_latency_ms': (time.monotonic() - started) * 1000,
                    'docs_per_sec': inserted / max(time.monotonic() - started, 0.001),
                }
                await redis.hset('telemetry:scraper', mapping={**active, 'timestamp': time.time()})
                log.info('Scrape completed: %s new articles across %s feed URLs', inserted, len(results))
                try:
                    await asyncio.wait_for(stop.wait(), timeout=max(1, INTERVAL - (time.monotonic() - started)))
                except asyncio.TimeoutError:
                    pass
    finally:
        stop.set()
        heartbeat_task.cancel()
        await asyncio.gather(heartbeat_task, return_exceptions=True)
        await pool.close()
        await redis.aclose()


if __name__ == '__main__':
    asyncio.run(main())
