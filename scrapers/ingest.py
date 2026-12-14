import asyncio, hashlib, logging, os, random, time
from urllib.parse import urlsplit
from email.utils import parsedate_to_datetime
import httpx, psycopg
from redis.asyncio import Redis
from scrapers.config import SOURCES, INTERVAL, REDDIT_USER_AGENT
from scrapers.parsers import parse
logging.basicConfig(level=logging.INFO)
async def main():
    redis=Redis.from_url(os.environ['REDIS_URL'],decode_responses=True)
    limits={}
    async with httpx.AsyncClient(http2=True,timeout=15,follow_redirects=True) as client:
        async def poll(source,url):
            async with limits.setdefault(urlsplit(url).netloc,asyncio.Semaphore(1)):
                for attempt in range(4):
                    try:
                        if source.startswith('reddit_') and await redis.exists('rate_limit:reddit'):
                            logging.warning('Reddit cooldown active; skipping %s', source)
                            return None
                        response=await client.get(url,headers={'User-Agent':REDDIT_USER_AGENT if source.startswith('reddit_') else random.choice(['MarketPulse/1.0 (RSS research)','Mozilla/5.0 (compatible; MarketPulse/1.0)'])})
                        if response.status_code == 429 and source.startswith('reddit_'):
                            retry_after = response.headers.get('Retry-After', '')
                            try:
                                delay = float(retry_after)
                            except ValueError:
                                try:
                                    delay = parsedate_to_datetime(retry_after).timestamp() - time.time()
                                except (ValueError, TypeError, OverflowError):
                                    delay = 300
                            await redis.set('rate_limit:reddit', '1', ex=max(60, int(delay)))
                            logging.warning('Reddit rate limited; pausing requests for %s seconds', max(60, int(delay)))
                            return None
                        response.raise_for_status()
                        rows=parse(source,response.content)
                        inserted=0
                        async with await psycopg.AsyncConnection.connect(os.environ['DATABASE_URL']) as conn:
                            for row in rows:
                                key='seen:urls:'+hashlib.sha256(row['url'].encode()).hexdigest()
                                if await redis.exists(key): continue
                                cur=await conn.execute('INSERT INTO raw_articles(source,external_id,url,title,body,author,published_at) VALUES (%(source)s,%(external_id)s,%(url)s,%(title)s,%(body)s,%(author)s,%(published_at)s) ON CONFLICT(external_id) DO NOTHING',row)
                                inserted+=cur.rowcount
                            await conn.commit()
                            for row in rows: await redis.set('seen:urls:'+hashlib.sha256(row['url'].encode()).hexdigest(),'1',ex=1209600)
                        return inserted
                    except Exception:
                        logging.exception('Source failed: %s',url)
                        await asyncio.sleep(2**attempt+random.random())
                return None
        while True:
            start=time.time()
            results=await asyncio.gather(*(poll(s,u) for s,urls in SOURCES.items() for u in urls))
            await redis.hset('telemetry:scraper',mapping={'timestamp':time.time(),'inserted':sum(x or 0 for x in results),'sources_ok':sum(x is not None for x in results),'sources_failed':sum(x is None for x in results),'batch_latency_ms':(time.time()-start)*1000,'docs_per_sec':sum(x or 0 for x in results)/max(time.time()-start,.001)})
            await asyncio.sleep(max(1,INTERVAL-(time.time()-start)))
if __name__=='__main__': asyncio.run(main())
