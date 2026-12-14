import os,time,threading
from functools import lru_cache
from fastapi import FastAPI,Query,HTTPException
from fastapi.responses import FileResponse
from redis import Redis
from api.db import query
from api.analytics import trends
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
    metrics={k:{field:float(value) for field,value in redis().hgetall('telemetry:'+k).items()} for k in ('gpu_worker','scraper')}
    return {'queue':{k:counts.get(k,0) for k in ('pending','processing','done','failed')},**metrics,'stale':{k:time.time()-float(v.get('timestamp',0))>180 for k,v in metrics.items()},'timestamp':time.time()}
@app.get('/trends')
def get_trends(hours:int=Query(24,ge=1,le=720)): return trends(hours)
@app.get('/entities')
def entities(limit:int=Query(20,ge=1,le=100),hours:int=Query(24,ge=1,le=720)):
    return query("""SELECT ent->>'text' AS entity,count(*) AS mentions,avg(e.sentiment_score) AS sentiment_score,mode() WITHIN GROUP(ORDER BY e.sentiment_label) AS dominant_sentiment,(array_agg(a.title ORDER BY a.scraped_at DESC))[1] AS latest_headline FROM enriched_insights e JOIN raw_articles a ON a.id=e.article_id CROSS JOIN LATERAL jsonb_array_elements(e.entities) ent WHERE ent->>'label' IN ('ORG','MISC') AND a.scraped_at >= NOW() - %s * INTERVAL '1 hour' GROUP BY 1 ORDER BY mentions DESC LIMIT %s""",(hours,limit))
@app.get('/search')
def search(q:str=Query(...,min_length=1,max_length=1000),limit:int=Query(12,ge=1,le=100),sentiment:str|None=None):
    if sentiment not in (None,'positive','negative','neutral'): raise HTTPException(422,'Invalid sentiment')
    with embedding_lock:
        vec=model().encode('Represent this sentence for searching relevant passages: '+q,normalize_embeddings=True).tolist()
    return query('SELECT a.id,a.title,a.url,a.source,e.sentiment_label,e.entities,1-(e.embedding <=> %s::vector) AS similarity FROM enriched_insights e JOIN raw_articles a ON a.id=e.article_id WHERE (%s::text IS NULL OR e.sentiment_label=%s) ORDER BY e.embedding <=> %s::vector LIMIT %s',(str(vec),sentiment,sentiment,str(vec),limit))
