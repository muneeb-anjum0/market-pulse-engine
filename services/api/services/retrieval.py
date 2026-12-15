"""Hybrid BM25/vector retrieval, reciprocal rank fusion and neural reranking."""
import re
import os
import math
import time
import threading
from functools import lru_cache
from collections import OrderedDict
from services.shared.entities import clean_entities
from services.api.services.narrative import format_article, summary_snippet

STATE = {'ready': True, 'error': None}
SCORE_LOCK = threading.Lock()
SCORE_CACHE = OrderedDict()
SCORING_CONTEXT = threading.local()


@lru_cache(maxsize=1)
def worker_client():
    import httpx
    return httpx.Client(timeout=httpx.Timeout(8.0, connect=2.0))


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


FIELDS = "a.id,a.title,a.published_at::text AS published_at,e.sentiment_score,left(a.body,3000) AS body,a.url,a.source,e.sentiment_label,e.entities,1-(e.embedding <=> %s::vector) AS similarity"


def candidates(query, text, vector, *, lexical=None, limit=12):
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
      (text, str(vector), lexical or text))
    return fuse(vector_rows, lexical_rows)[:limit]


def scores(text, pairs):
    SCORING_CONTEXT.backend = 'worker'
    SCORING_CONTEXT.inference_ms = None
    key = (text, pairs)
    with SCORE_LOCK:
        cached = SCORE_CACHE.get(key)
        if cached is not None:
            SCORE_CACHE.move_to_end(key)
            SCORING_CONTEXT.backend = 'cache'
            return cached, True
    response = worker_client().post(
        os.getenv('WORKER_URL', 'http://gpu-worker:8001') + '/rerank',
        headers={'x-worker-token': os.getenv('SYNTHESIS_TOKEN', '')},
        json={'query': text, 'passages': [passage for _, passage in pairs]},
    )
    response.raise_for_status()
    result = response.json()
    values = tuple(float(score) for score in result['scores'])
    SCORING_CONTEXT.backend = result.get('backend', 'worker')
    SCORING_CONTEXT.inference_ms = result.get('inference_ms')
    with SCORE_LOCK:
        SCORE_CACHE[key] = values
        if len(SCORE_CACHE) > 64:
            SCORE_CACHE.popitem(last=False)
    return values, False


def event_matches(question, row):
    words = re.findall(r"[^\W_]+", question)
    ignored = {'bisp', 'payments', 'government', 'govt', 'january', 'jan', 'rs', 'pkr', 'what', 'when', 'where', 'which', 'who', 'how', 'latest', 'any', 'tell', 'show', 'news', 'police', 'update', 'updates', 'station'}
    anchors = {word.casefold() for word in words
               if len(word) > 2 and word[0].isupper() and not word.isupper()
               and word.casefold() not in ignored}
    place = re.search(r"\b([a-z]+) police station\b", question, re.I)
    if place and place[1].casefold() not in ignored | {'the', 'a', 'local', 'at'}:
        anchors.add(place[1].casefold())
    corpus = set(re.findall(r"[^\W_]+", (row['title'] + ' ' + (row.get('body') or '')).casefold()))
    return not anchors or anchors <= corpus


def suggested_headline(question):
    match = re.fullmatch(r"How are outlets covering\s+[\"“‘'](.+)[\"”’']\s*\??", question.strip(), re.I)
    return match[1].strip() if match else None


def headline_anchors(headline):
    acronyms = {word.casefold() for word in re.findall(r'\b[A-Z]{3,}\b', headline)}
    amounts = {amount.replace(',', '') for amount in
               re.findall(r'\b(?:Rs\.?\s*|PKR\s*)(\d[\d,]*)', headline, re.I)}
    return acronyms, amounts


def matches_headline(row, anchors):
    acronyms, amounts = anchors
    text = (row['title'] + ' ' + (row.get('body') or '')).casefold()
    words = set(re.findall(r'[a-z]+', text))
    values = {value.replace(',', '') for value in re.findall(r'\d[\d,]*', text)}
    return acronyms <= words and (not amounts or bool(amounts & values))


def retrieve(query, encoder, text, sentiment=None, limit=10):
    start = time.perf_counter()
    headline = suggested_headline(text)
    topic = headline or text
    anchors = headline_anchors(topic)
    entity_query = ' '.join(sorted(anchors[0]))
    vector = encoder(topic)
    if headline or anchors[0]:
        rows = candidates(query, topic, vector, lexical=entity_query or None, limit=60)
        rows = [row for row in rows if matches_headline(row, anchors)][:12]
    else:
        rows = candidates(query, topic, vector)
    candidate_count=len(rows)
    retrieved = time.perf_counter()
    if rows:
        pairs = tuple((row['id'], row['title']+' '+summary_snippet(row.get('body'),row['title'])) for row in rows)
        values,cached = scores(topic,pairs)
        for row,score in zip(rows,values):
            row['rerank_score'] = score
        rows.sort(key=lambda row: (-row['rerank_score'], -row['rrf_score']))
    else:
        cached = False
    score_floor=float(os.getenv('SEARCH_MIN_RERANK_SCORE','0.0'))
    semantic_floor=float(os.getenv('SEARCH_MIN_SIMILARITY','0.35'))
    if headline and all(anchors):
        score_floor = min(score_floor, -1.5)
    rows=[row for row in rows if math.isfinite(row['rerank_score'])
          and row['rerank_score']>=score_floor and float(row.get('similarity') or 0)>=semantic_floor]
    rows = [row for row in rows if event_matches(topic, row)]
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
