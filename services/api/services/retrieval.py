"""Hybrid BM25/vector retrieval, reciprocal rank fusion and neural reranking."""
import re
import os
import math
import time
import threading
from functools import lru_cache
from collections import OrderedDict
from services.shared.entities import clean_entities
from services.shared.query_terms import lexical_query, research_context, research_groups, terms
from services.api.services.narrative import format_article, summary_snippet

STATE = {'ready': True, 'error': None}
SCORE_LOCK = threading.Lock()
SCORE_CACHE = OrderedDict()
SCORING_CONTEXT = threading.local()


@lru_cache(maxsize=1)
def worker_client():
    import httpx
    return httpx.Client(timeout=httpx.Timeout(45.0, connect=2.0))


def fuse(vector_rows, lexical_rows, k=60, direct=()):
    merged = {}
    for kind, rows in (('vector', vector_rows), ('lexical', lexical_rows), ('direct', direct)):
        for rank, row in enumerate(rows, 1):
            article = merged.setdefault(row['id'], {**row, 'rrf_score': 0.0})
            article[kind+'_rank'] = rank
            article['rrf_score'] += 1/(k+rank)
            if 'lexical_score' in row:
                article['lexical_score'] = float(row['lexical_score'] or 0)
    return sorted(merged.values(), key=lambda row: (-row['rrf_score'], row['id']))


FIELDS = "a.id,a.domain,a.authors,a.publication_year,a.study_type,a.journal,a.doi,a.title,a.published_at::text AS published_at,e.sentiment_score,left(a.body,3000) AS body,a.url,a.source,e.sentiment_label,e.entities,1-(e.embedding <=> %s::vector) AS similarity"


def candidates(query, text, vector, *, lexical=None, limit=12, domain='news', entities=(), core=''):
    vector_rows = query('SELECT '+FIELDS+""" FROM raw_articles a
        JOIN enriched_insights e ON e.article_id=a.id WHERE a.domain=%s
        ORDER BY e.embedding <=> %s::vector LIMIT 30""" , (str(vector), domain, str(vector)))
    lexical_rows = query("""WITH phrase AS (SELECT websearch_to_tsquery('english',%s) AS terms, plainto_tsquery('english',%s) AS core)
        SELECT """+FIELDS+""",2*ts_rank_cd(a.search_tsv, phrase.core)+ts_rank_cd(a.search_tsv, phrase.terms) AS lexical_score
        FROM raw_articles a JOIN enriched_insights e ON e.article_id=a.id CROSS JOIN phrase
        WHERE a.domain=%s AND a.search_tsv @@ phrase.terms
        ORDER BY lexical_score DESC,a.id LIMIT 30""", (lexical or text, core or text, str(vector), domain))
    direct = []
    if entities:
        if 'triceps brachii' in entities:
            entities = [*entities, 'triceps']
        patterns = ['%' + ''.join(c for c in name.lower() if c.isalnum()) + '%' for name in entities]
        direct = query('SELECT '+FIELDS+""" FROM raw_articles a JOIN enriched_insights e ON a.id=e.article_id
            WHERE a.domain=%s AND translate(lower(a.title || ' ' || coalesce(a.body,'')), E' .,-_/():\\n\\t','') ILIKE ANY(%s)
            ORDER BY similarity DESC, a.id DESC""", (str(vector), domain, patterns))
    ranked = fuse(vector_rows, lexical_rows, direct=direct)
    if direct:
        reserved = sorted((row for row in ranked if 'direct_rank' in row),
                          key=lambda row: row['direct_rank'])[:5]
        ranked = reserved + [row for row in ranked if row not in reserved]
    return ranked[:limit]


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
    patterns = (
        r'What happened with\s+"(.+)"\?',
        r'What are the key details behind\s+"(.+)"\?',
        r'What led to this development:\s+"(.+)"\?',
        r"How are outlets covering\s+[\"“‘'](.+)[\"”’']\s*\??",
    )
    for pattern in patterns:
        match = re.fullmatch(pattern, question.strip(), re.I)
        if match:
            return match[1].strip()
    return None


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


def retrieve(query, encoder, text, sentiment=None, limit=10, domain="news"):
    start = time.perf_counter()
    from services.shared.planning import Plan, compact
    plan = text if isinstance(text, Plan) else None
    if plan:
        text = plan.standalone_query
    headline = suggested_headline(text)
    topic = headline or re.sub(r"^(?:what happened with|latest news on|tell me about|do studies show)\s+", "", text, flags=re.I).strip(" ?") or text
    scope = {} if domain == "news" else {"domain": domain}
    anchors = headline_anchors(topic)
    entity_query = ' '.join(sorted(anchors[0]))
    groups = research_groups(topic) if domain == 'research' else [(word,) for word in terms(topic)]
    if domain == 'research':
        model_topic = research_context(topic, groups)
    elif not headline and groups == [('bisp',)]:
        model_topic = 'BISP payments'
    else:
        model_topic = topic
    if plan:
        expanded = compact(' '.join(plan.entities + plan.keywords + plan.search_queries))
        groups = research_groups(expanded) if domain == 'research' else [(w,) for w in terms(expanded)]
        model_topic = plan.standalone_query + ' ' + ' '.join(plan.search_queries)
        scope.update(core=' '.join(plan.keywords), entities=[e for e in plan.entities if compact(e)])
    vector = encoder(model_topic)
    lexical = lexical_query(groups)
    if not plan and domain == 'news' and (headline or anchors[0]):
        rows = candidates(query, topic, vector, lexical=lexical or entity_query or None, limit=60)
        rows = [row for row in rows if matches_headline(row, anchors)][:12]
    else:
        rows = candidates(query, topic, vector, lexical=lexical or None, **scope)
    candidate_count=len(rows)
    retrieved = time.perf_counter()
    if rows:
        pairs = tuple((row['id'], row['title']+' '+summary_snippet(row.get('body'),row['title'])) for row in rows)
        values,cached = scores(model_topic,pairs)
        for row,score in zip(rows,values):
            row['rerank_score'] = score
        rows.sort(key=lambda row: (-row['rerank_score'], -row['rrf_score']))
    else:
        cached = False
    score_floor=float(os.getenv('SEARCH_MIN_RERANK_SCORE','0.0'))
    semantic_floor=float(os.getenv('SEARCH_MIN_SIMILARITY','0.35'))
    if headline and all(anchors):
        score_floor = min(score_floor, -1.5)
    short_research = domain == 'research' and 2 <= len(terms(topic)) <= 4
    def relevant(row):
        if domain == 'research' and any('triceps brachii' in group for group in groups):
            if re.search(r'\btriceps surae\b', row['title'], re.I) and not re.search(
                r'\btriceps brachii\b', row['title'], re.I
            ):
                return False
            if 'TRICEPS' in row['title'] and not re.search(r'brachii|muscle|elbow', row['title'], re.I):
                return False
        if 'direct_rank' in row:
            return True
        floor = score_floor
        if short_research and len(groups) >= 2:
            evidence = row['title'] + ' ' + (row.get('body') or '')
            if all(any(re.search(r'(?<!\w)' + re.escape(term) + r's?(?!\w)', evidence, re.I)
                       for term in group) for group in groups):
                floor = min(floor, -2.0)
        return (math.isfinite(row['rerank_score']) and row['rerank_score'] >= floor
                and float(row.get('similarity') or 0) >= semantic_floor
                and (domain == 'research' or plan is not None or event_matches(topic, row)))
    rows = [row for row in rows if relevant(row)]
    eligible_count=len(rows)
    if sentiment is not None:
        rows=[row for row in rows if row['sentiment_label']==sentiment]
    finished = time.perf_counter()
    for row in rows:
        if domain == 'research':
            journal = row.get('journal') or row['source']
            row['source_name'] = journal + (f" ({row['publication_year']})" if row.get('publication_year') else '')
        row['entities'] = clean_entities(row.get('entities', []))
    return [format_article(row) for row in rows[:limit]], {
        'retrieval_ms':round((retrieved-start)*1000,2),
        'rerank_ms':round((finished-retrieved)*1000,2),
        'total_ms':round((finished-start)*1000,2), 'rerank_cached':cached,
        'candidate_count':candidate_count,'eligible_count':eligible_count,'perspective_count':len(rows),
        'min_rerank_score':score_floor,'min_similarity':semantic_floor,
        'rerank_backend':getattr(SCORING_CONTEXT,'backend','unknown') if candidate_count else 'none',
        'rerank_inference_ms':getattr(SCORING_CONTEXT,'inference_ms',None) if candidate_count else None}
