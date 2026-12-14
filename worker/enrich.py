import os,time,logging,threading
from concurrent.futures import ThreadPoolExecutor
from collections import deque
import numpy as np
import torch,psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pgvector.psycopg import register_vector
from redis import Redis
from transformers import AutoTokenizer,AutoModelForSequenceClassification,pipeline
from sentence_transformers import SentenceTransformer
from worker.telemetry import snapshot
from worker.runtime import GPU_LOCK, MODELS_READY
from worker.synthesis import serve
from shared.entities import clean_entities
logging.basicConfig(level=logging.INFO)
torch.set_num_threads(4)
torch.cuda.set_per_process_memory_fraction(4.8/6)
r=Redis.from_url(os.environ['REDIS_URL'])
inference_active=False
serve()
def heartbeat():
    while True:
        try:
            stats=snapshot()
            if not inference_active and time.time()-float(r.hget('telemetry:gpu_worker','last_batch_at') or 0)>10:
                stats['docs_per_sec']=0
            r.hset('telemetry:gpu_worker',mapping=stats)
            with psycopg.connect(os.environ['DATABASE_URL']) as health_conn:
                counts=dict(health_conn.execute('SELECT status,count(*) FROM raw_articles GROUP BY status').fetchall())
            r.hset('telemetry:queue',mapping={**{k:counts.get(k,0) for k in ('pending','processing','done','failed')},'timestamp':time.time()})
        except Exception: logging.exception('Telemetry failed')
        time.sleep(5)
threading.Thread(target=heartbeat,daemon=True).start()
with GPU_LOCK:
    embed=SentenceTransformer(os.environ['EMBEDDING_MODEL'],device='cuda',model_kwargs={'torch_dtype':torch.float16})
    tok=AutoTokenizer.from_pretrained(os.environ['SENTIMENT_MODEL'])
    sent=AutoModelForSequenceClassification.from_pretrained(os.environ['SENTIMENT_MODEL'],torch_dtype=torch.float16).cuda().eval()
    ner=pipeline('token-classification',model=os.environ['NER_MODEL'],aggregation_strategy='simple',device=0,torch_dtype=torch.float16)
MODELS_READY.set()
def prepare(rows):
    texts=[(x['title']+' '+(x['body'] or ''))[:8000] for x in rows]
    return texts,tok(texts,padding=True,truncation=True,max_length=256,return_tensors='pt')
size=int(os.getenv('GPU_BATCH_SIZE','64'))
window=deque(maxlen=20)
def claim_prepare(batch_size):
    with psycopg.connect(os.environ['DATABASE_URL'],row_factory=dict_row) as claim_conn:
        claim_conn.execute("UPDATE raw_articles SET status='pending',claimed_at=NULL WHERE status='processing' AND claimed_at < NOW()-INTERVAL '10 minutes'")
        rows=claim_conn.execute("UPDATE raw_articles SET status='processing',claimed_at=NOW() WHERE id IN (SELECT id FROM raw_articles WHERE status='pending' ORDER BY scraped_at LIMIT %s FOR UPDATE SKIP LOCKED) RETURNING *",(batch_size,)).fetchall()
        claim_conn.commit()
    return rows, prepare(rows) if rows else None
with psycopg.connect(os.environ['DATABASE_URL'],row_factory=dict_row) as conn, ThreadPoolExecutor(1) as pool:
    register_vector(conn)
    pending=pool.submit(claim_prepare,size)
    while True:
        rows,prepared=pending.result()
        if not rows:
            time.sleep(3)
            pending=pool.submit(claim_prepare,size)
            continue
        pending=pool.submit(claim_prepare,size)
        while snapshot()['temp_c'] >= 83:
            time.sleep(10)
        inference_active=True
        start=time.perf_counter()
        try:
            texts,inputs=prepared
            with GPU_LOCK, torch.inference_mode(),torch.autocast('cuda',dtype=torch.float16):
                vectors=embed.encode(texts,batch_size=size,normalize_embeddings=True,convert_to_numpy=True)
                probs=sent(**{k:v.cuda() for k,v in inputs.items()}).logits.softmax(-1).float().cpu().numpy()
                entities=ner([t[:2000] for t in texts],batch_size=min(size,16),num_workers=0)
            elapsed=(time.perf_counter()-start)*1000
            for row,vector,p,ents,text in zip(rows,vectors,probs,entities,texts):
                scores={sent.config.id2label[i].lower():float(v) for i,v in enumerate(p)}
                clean=clean_entities(ents, text[:2000])
                conn.execute('INSERT INTO enriched_insights(article_id,sentiment_label,sentiment_score,sentiment_probs,entities,keywords,embedding,inference_ms) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(article_id) DO NOTHING',(row['id'],max(scores,key=scores.get),scores['positive']-scores['negative'],Jsonb(scores),Jsonb(clean),list({e['text'] for e in clean}),np.asarray(vector,dtype=np.float32),elapsed/len(rows)))
                conn.execute("UPDATE raw_articles SET status='done',error_message=NULL WHERE id=%s",(row['id'],))
            conn.commit();window.append((len(rows),elapsed));r.hset('telemetry:gpu_worker',mapping={'last_batch_at':time.time(),'docs_per_sec':sum(n for n,_ in window)*1000/sum(ms for _,ms in window),'batch_latency_ms':elapsed,'batch_size':size})
        except Exception as exc:
            conn.rollback();logging.exception('Batch failed')
            if isinstance(exc,torch.cuda.OutOfMemoryError): size=max(1,size//2);torch.cuda.empty_cache()
            for row in rows: conn.execute("UPDATE raw_articles SET retry_count=retry_count+1,status=CASE WHEN retry_count>=4 THEN 'failed' ELSE 'pending' END,error_message=%s WHERE id=%s",(str(exc)[:2000],row['id']))
            conn.commit();time.sleep(5)

        finally:
            inference_active=False
