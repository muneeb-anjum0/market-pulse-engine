import asyncio
import hashlib
import logging
import random
import time
from urllib.parse import urlsplit

from services.scraper.parsers import parse
from services.scraper.registry import BROWSER_HEADERS, USER_AGENT

from services.shared.corpus import revisions

log = logging.getLogger(__name__)


async def isolated_poll(poll, source, url, timeout=60):
    try:
        return await asyncio.wait_for(poll(source, url), timeout=timeout)
    except Exception:
        log.exception('Feed poll timed out or failed: %s', url)
        return None


async def fetch_feed(client, pool, redis, feed, url, semaphores, next_request):
    domain = urlsplit(url).netloc.lower()
    semaphore = semaphores.setdefault(domain, asyncio.Semaphore(1))
    async with semaphore:
        wait = next_request.get(domain, 0) - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        next_request[domain] = time.monotonic() + max(0, float(feed.get('rate_limit_seconds', 1)))
        for attempt in range(4):
            try:
                headers = BROWSER_HEADERS if feed.get('headers_profile') == 'browser' else {'User-Agent': USER_AGENT}
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                rows = parse(feed['id'], response.content)
                corpus = feed.get('domain', 'news')
                inserted = 0
                async with pool.connection() as conn:
                    for row in rows:
                        row.update(domain=corpus, authors=row['author'] if corpus == 'research' else None,
                                   publication_year=row['published_at'].year if row['published_at'] and corpus == 'research' else None,
                                   study_type='Preprint' if corpus == 'research' else None,
                                   journal='arXiv' if corpus == 'research' else None)
                        if corpus == 'research':
                            row['external_id'] = 'research:' + row['external_id']
                        key = 'seen:urls:' + corpus + ':' + hashlib.sha256(row['url'].encode()).hexdigest()
                        if await redis.exists(key):
                            continue
                        cursor = await conn.execute(
                            'INSERT INTO raw_articles(source,external_id,url,title,body,author,published_at,domain,authors,publication_year,study_type,journal) '
                            'VALUES (%(source)s,%(external_id)s,%(url)s,%(title)s,%(body)s,%(author)s,%(published_at)s,%(domain)s,%(authors)s,%(publication_year)s,%(study_type)s,%(journal)s) '
                            'ON CONFLICT(external_id) DO NOTHING',
                            row,
                        )
                        inserted += cursor.rowcount
                    await conn.commit()
                if inserted:
                    await redis.mset(revisions((corpus,)))
                for row in rows:
                    key = 'seen:urls:' + corpus + ':' + hashlib.sha256(row['url'].encode()).hexdigest()
                    await redis.set(key, '1', ex=1209600)
                return inserted
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning('Feed failed, attempt %s: %s', attempt + 1, url, exc_info=True)
                if attempt < 3:
                    await asyncio.sleep(2**attempt + random.random())
        return None
