import os,time,threading
from functools import lru_cache
from fastapi import FastAPI,Query,HTTPException
from fastapi.responses import FileResponse
from redis import Redis
from api.db import query
from api.analytics import trends, entity_leaderboard
from shared.entities import clean_entities
from shared.feeds import FEEDS
from api.narrative import format_article, plain_text
app=FastAPI(title='Market Pulse',version='1.0')
embedding_lock=threading.Lock()
@lru_cache
def redis(): return Redis.from_url(os.environ['REDIS_URL'],decode_responses=True)
@lru_cache
def model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(os.environ['EMBEDDING_MODEL'],device='cpu')
@app.get('/')
def index(): return FileResponse(os.path.join(os.path.dirname(__file__),'static/index.html'))
@app.get('/health')
def health():
    counts={k:int(float(v)) for k,v in redis().hgetall('telemetry:queue').items() if k != 'timestamp'}
    metrics={k:{field:(value if field=='last_refreshed_at' else float(value)) for field,value in redis().hgetall('telemetry:'+k).items()} for k in ('gpu_worker','scraper')}
    return {'queue':{k:counts.get(k,0) for k in ('pending','processing','done','failed')},**metrics,'stale':{k:time.time()-float(v.get('timestamp',0))>(max(600,int(os.getenv('SCRAPE_INTERVAL_SECONDS','300'))+120) if k=='scraper' else 180) for k,v in metrics.items()},'last_refreshed_at':metrics['scraper'].get('last_refreshed_at'),'timestamp':time.time()}
@app.get('/trends')
def get_trends(hours:int=Query(24,ge=1,le=720)): return trends(hours)
@app.get('/entities')
def entities(limit:int=Query(20,ge=1,le=100),hours:int=Query(24,ge=1,le=720)):
    rows = entity_leaderboard(query, limit, hours)
    return [{key: plain_text(value) if isinstance(value, str) else value for key, value in row.items()} for row in rows]
@app.get('/search')
def search(q:str=Query(...,min_length=1,max_length=1000),limit:int=Query(12,ge=1,le=100),sentiment:str|None=None):
    if sentiment not in (None,'positive','negative','neutral'): raise HTTPException(422,'Invalid sentiment')
    with embedding_lock:
        vec=model().encode('Represent this sentence for searching relevant passages: '+q,normalize_embeddings=True).tolist()
    results = query('SELECT a.id,a.title,left(a.body,3000) AS body,a.url,a.source,e.sentiment_label,e.entities,1-(e.embedding <=> %s::vector) AS similarity FROM enriched_insights e JOIN raw_articles a ON a.id=e.article_id WHERE (%s::text IS NULL OR e.sentiment_label=%s) ORDER BY e.embedding <=> %s::vector LIMIT %s',(str(vec),sentiment,sentiment,str(vec),limit))

    for article in results:
        article['entities'] = clean_entities(article.get('entities', []))
    return [format_article(article) for article in results]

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
    from api.suggestions import build_suggestions
    rows = query("""SELECT id,title,source,entities FROM (
        SELECT a.id,a.title,a.source,e.entities,a.scraped_at,COALESCE(a.published_at,a.scraped_at) AS event_at,
          row_number() OVER (PARTITION BY a.source ORDER BY COALESCE(a.published_at,a.scraped_at) DESC,a.id DESC) AS rank
        FROM raw_articles a JOIN enriched_insights e ON a.id=e.article_id
        WHERE e.processed_at >= NOW()-INTERVAL '7 days'
          AND COALESCE(a.published_at,a.scraped_at) >= NOW()-INTERVAL '7 days'
        ) recent WHERE rank<=12 ORDER BY event_at DESC,id DESC LIMIT 276""")
    return {'suggestions':build_suggestions(rows),'generated_at':time.time()}
