import os,time,threading
from functools import lru_cache
from fastapi import FastAPI,Query,HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from contextlib import asynccontextmanager
import asyncio,json
from api.db import migrate
from api import retrieval
from api.briefing import instant_brief
from shared.evidence import filter_relevant, consensus_evidence
from api import synthesis
from redis import Redis
from api.db import query
from api.analytics import trends, entity_leaderboard
from shared.entities import clean_entities
from shared.feeds import FEEDS
from api.narrative import format_article, plain_text
@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(migrate)
    threading.Thread(target=retrieval.warm,daemon=True).start()
    yield

app=FastAPI(title='Market Pulse',version='2.0',lifespan=lifespan)
embedding_lock=threading.Lock()
@lru_cache
def redis(): return Redis.from_url(os.environ['REDIS_URL'],decode_responses=True)
@lru_cache
def model():
    from sentence_transformers import SentenceTransformer
    try:
        return SentenceTransformer(os.environ['EMBEDDING_MODEL'],device='cpu',local_files_only=True)
    except OSError:
        return SentenceTransformer(os.environ['EMBEDDING_MODEL'],device='cpu')
@app.get('/')
def index(): return FileResponse(os.path.join(os.path.dirname(__file__),'static/index.html'))
@app.get('/health')
def health():
    counts={k:int(float(v)) for k,v in redis().hgetall('telemetry:queue').items() if k != 'timestamp'}
    metrics={k:{field:(value if field=='last_refreshed_at' else float(value)) for field,value in redis().hgetall('telemetry:'+k).items()} for k in ('gpu_worker','scraper')}
    return {'queue':{k:counts.get(k,0) for k in ('pending','processing','done','failed')},**metrics,'stale':{k:time.time()-float(v.get('timestamp',0))>(max(600,int(os.getenv('SCRAPE_INTERVAL_SECONDS','300'))+120) if k=='scraper' else 180) for k,v in metrics.items()},'retrieval':retrieval.STATE,'synthesis':json.loads(redis().get('synthesis:state') or '{}'),'last_refreshed_at':metrics['scraper'].get('last_refreshed_at'),'timestamp':time.time()}
@app.get('/trends')
def get_trends(hours:int=Query(24,ge=1,le=720)): return trends(hours)
@app.get('/entities')
def entities(limit:int=Query(20,ge=1,le=100),hours:int=Query(24,ge=1,le=720)):
    rows = entity_leaderboard(query, limit, hours)
    return [{key: plain_text(value) if isinstance(value, str) else value for key, value in row.items()} for row in rows]
@lru_cache(maxsize=128)
def encode_query(text):
    with embedding_lock:
        return model().encode('Represent this sentence for searching relevant passages: '+text,normalize_embeddings=True).tolist()


@app.get('/search')
def search(q:str=Query(...,min_length=1,max_length=1000),limit:int=Query(10,ge=1,le=10),sentiment:str|None=None,mode:str='instant'):
    if sentiment not in (None,'positive','negative','neutral') or mode not in ('instant','ai_brief'):
        raise HTTPException(422,'Invalid perspective or response mode')
    if not q.strip(): raise HTTPException(422,'A question is required')
    if not retrieval.STATE['ready']: raise HTTPException(503,'The neural reranker is warming up. Please try again shortly.')
    articles,timings=retrieval.retrieve(query,encode_query,q.strip(),sentiment,min(limit,8) if mode=='ai_brief' else limit)
    evidence={}
    if mode=='ai_brief':
        articles,filtering=filter_relevant(q,articles)
        evidence={'filtering':filtering,'consensus':consensus_evidence(articles)}
    response={'evidence':evidence,'articles':articles,'briefing':instant_brief(articles),'mode_requested':mode,'mode_used':'instant',
              'status_note':None,'timings':timings,'stream_url':None}
    if mode=='ai_brief' and articles:
        stream,note=synthesis.admission(q,articles)
        response.update(stream_url=stream,status_note=note,mode_used='ai_brief' if stream else 'instant')
    return response


@app.get('/synthesize')
def synthesize(ticket:str=Query(...,min_length=20,max_length=100)):
    item=synthesis.consume(ticket)
    if not item:raise HTTPException(410,'Synthesis ticket expired or already used')
    return StreamingResponse(synthesis.proxy(item),media_type='text/event-stream',
                             headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})

@app.get('/sources')
def sources():
    counts = {row['source']: row for row in query(
        "SELECT a.source,count(*) AS articles,count(e.article_id) AS enriched,max(a.scraped_at) AS last_ingested_at FROM raw_articles a LEFT JOIN enriched_insights e ON a.id=e.article_id GROUP BY a.source")}
    return {'poll_interval_seconds': int(os.getenv('SCRAPE_INTERVAL_SECONDS', '300')),
            'sources': [{**feed, 'articles': counts.get(feed['id'], {}).get('articles', 0),
                         'enriched': counts.get(feed['id'], {}).get('enriched', 0),
                         'last_ingested_at': counts.get(feed['id'], {}).get('last_ingested_at')}
                        for feed in FEEDS]}

@app.get('/suggestions')
def suggestions():
    from api.storylines import suggestions as radar
    return radar(query)
