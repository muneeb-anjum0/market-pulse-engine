"""Hybrid BM25/vector retrieval, reciprocal rank fusion and neural reranking."""
import os
import math
import threading
import time
from functools import lru_cache
from collections import OrderedDict
from shared.entities import clean_entities
from api.narrative import format_article, summary_snippet

STATE = {'ready': False, 'error': None}
MODEL_LOCK = threading.Lock()
SCORE_LOCK = threading.Lock()
SCORE_CACHE = OrderedDict()
SCORING_CONTEXT = threading.local()


@lru_cache(maxsize=1)
def worker_client():
    import httpx
    return httpx.Client(timeout=3)


@lru_cache(maxsize=1)
def reranker():
    import torch
    from sentence_transformers import CrossEncoder
    torch.set_num_threads(4)
    name=os.getenv('RERANKER_MODEL', 'BAAI/bge-reranker-base')
    options={'device':'cpu','max_length':192,'default_activation_function':torch.nn.Identity(),
             'automodel_args':{'low_cpu_mem_usage':True}}
    try:
        encoder=CrossEncoder(name,local_files_only=True,**options)
    except OSError:
        encoder=CrossEncoder(name,**options)
    encoder.model.eval()
    # Quantize both large multilingual embeddings and linear layers on CPU.
    encoder.model = torch.ao.quantization.quantize_dynamic(
        encoder.model, {torch.nn.Linear: torch.ao.quantization.default_dynamic_qconfig,
                        torch.nn.Embedding: torch.ao.quantization.float_qparams_weight_only_qconfig}, inplace=True)
    for module in encoder.model.modules():
        if isinstance(module, torch.ao.nn.quantized.Embedding):
            # XLM-R expands token-type IDs with zero strides; quantized
            # embedding kernels require contiguous index storage.
            module.register_forward_pre_hook(lambda layer, inputs: tuple(value.contiguous() for value in inputs))
    test = encoder.predict([('startup check','startup check'),('source check','source check')],
                           batch_size=2,show_progress_bar=False,convert_to_numpy=True)
    if not all(math.isfinite(float(value)) for value in test):
        raise RuntimeError('Reranker produced non-finite startup scores')
    STATE.update(ready=True, error=None)
    return encoder


def warm():
    delay = 2
    while not STATE['ready']:
        try:
            with MODEL_LOCK:
                reranker()
            return
        except Exception as exc:
            STATE.update(ready=False, error=type(exc).__name__)
            time.sleep(delay)
            delay = min(60, delay*2)


def fuse(vector_rows, lexical_rows, k=60):
    merged = {}
    for kind, rows in (('vector', vector_rows), ('lexical', lexical_rows)):
        for rank, row in enumerate(rows, 1):
            article = merged.setdefault(row['id'], {**row, 'rrf_score': 0.0})
            article[kind+'_rank'] = rank
            article['rrf_score'] += 1/(k+rank)
            if 'lexical_score' in row:
                article['lexical_score'] = float(row['lexical_score'] or 0)
    return sorted(merged.values(), key=lambda row: (-row['rrf_score'], row['id']))


FIELDS = "a.id,a.title,left(a.body,3000) AS body,a.url,a.source,e.sentiment_label,e.entities,1-(e.embedding <=> %s::vector) AS similarity"


def candidates(query, text, vector):
    vector_rows = query('SELECT '+FIELDS+''' FROM raw_articles a JOIN enriched_insights e ON e.article_id=a.id
        ORDER BY e.embedding <=> %s::vector LIMIT 30''',
        (str(vector), str(vector)))
    # Exact BM25 term frequency comes from tsvector positions; GIN constrains
    # web-search matches and each query-term document-frequency count.
    lexical_rows = query('''WITH corpus AS (
        SELECT count(*)::float AS n, greatest(avg(search_length),1)::float AS avgdl FROM raw_articles
      ), terms AS (
        SELECT unnest(tsvector_to_array(to_tsvector('english',%s))) AS term
      ), frequencies AS (
        SELECT term,(SELECT count(*)::float FROM raw_articles
          WHERE search_tsv @@ to_tsquery('simple',quote_literal(term))) AS df FROM terms
      ) SELECT '''+FIELDS+''',bm.score AS lexical_score
      FROM raw_articles a JOIN enriched_insights e ON e.article_id=a.id CROSS JOIN corpus
      CROSS JOIN LATERAL (
        SELECT sum(ln(1+(corpus.n-f.df+0.5)/(f.df+0.5)) *
          (cardinality(t.positions)*2.2)/(cardinality(t.positions)+1.2*(0.25+0.75*a.search_length/corpus.avgdl))) AS score
        FROM unnest(a.search_tsv) t JOIN frequencies f ON f.term=t.lexeme
      ) bm WHERE a.search_tsv @@ websearch_to_tsquery('english',%s)
      ORDER BY bm.score DESC NULLS LAST,a.id LIMIT 30''',
      (text, str(vector), text))
    return fuse(vector_rows, lexical_rows)[:12]


def scores(text, pairs):
    SCORING_CONTEXT.backend="cache"
    SCORING_CONTEXT.inference_ms=None
    key=(text,pairs)
    with SCORE_LOCK:
        if key in SCORE_CACHE:
            SCORE_CACHE.move_to_end(key)
            return SCORE_CACHE[key],True
    with MODEL_LOCK:
        with SCORE_LOCK:
            if key in SCORE_CACHE:
                SCORE_CACHE.move_to_end(key)
                return SCORE_CACHE[key],True
        import httpx
        try:
            response=worker_client().post(os.getenv('WORKER_URL','http://gpu-worker:8001')+'/rerank',
                headers={'x-worker-token':os.getenv('SYNTHESIS_TOKEN','')},
                json={'query':text,'passages':[passage for _,passage in pairs]})
            response.raise_for_status()
            result=response.json()
            prediction=result['scores']
            SCORING_CONTEXT.backend='gpu'
            SCORING_CONTEXT.inference_ms=result.get('inference_ms')
        except (httpx.HTTPError,KeyError,ValueError):
            SCORING_CONTEXT.backend='cpu'
            model=reranker()
            import torch
            with torch.inference_mode():
                prediction=model.predict([(text,passage) for _,passage in pairs],batch_size=12,
                                     show_progress_bar=False,convert_to_numpy=True)
        values=tuple(float(score) for score in prediction)
        with SCORE_LOCK:
            SCORE_CACHE[key]=values
            if len(SCORE_CACHE)>64:SCORE_CACHE.popitem(last=False)
        return values,False


def retrieve(query, encoder, text, sentiment=None, limit=10):
    start = time.perf_counter()
    vector = encoder(text)
    rows = candidates(query, text, vector)
    candidate_count=len(rows)
    retrieved = time.perf_counter()
    if rows:
        pairs = tuple((row['id'], row['title']+' '+summary_snippet(row.get('body'),row['title'])) for row in rows)
        values,cached = scores(text,pairs)
        for row,score in zip(rows,values):
            row['rerank_score'] = score
        rows.sort(key=lambda row: (-row['rerank_score'], -row['rrf_score']))
    else:
        cached = False
    score_floor=float(os.getenv('SEARCH_MIN_RERANK_SCORE','0.0'))
    semantic_floor=float(os.getenv('SEARCH_MIN_SIMILARITY','0.35'))
    rows=[row for row in rows if math.isfinite(row['rerank_score'])
          and row['rerank_score']>=score_floor and float(row.get('similarity') or 0)>=semantic_floor]
    eligible_count=len(rows)
    if sentiment is not None:
        rows=[row for row in rows if row['sentiment_label']==sentiment]
    finished = time.perf_counter()
    for row in rows:
        row['entities'] = clean_entities(row.get('entities', []))
    return [format_article(row) for row in rows[:limit]], {
        'retrieval_ms':round((retrieved-start)*1000,2),
        'rerank_ms':round((finished-retrieved)*1000,2),
        'total_ms':round((finished-start)*1000,2), 'rerank_cached':cached,
        'candidate_count':candidate_count,'eligible_count':eligible_count,'perspective_count':len(rows),
        'min_rerank_score':score_floor,'min_similarity':semantic_floor,
        'rerank_backend':getattr(SCORING_CONTEXT,'backend','unknown') if candidate_count else 'none',
        'rerank_inference_ms':getattr(SCORING_CONTEXT,'inference_ms',None) if candidate_count else None}
