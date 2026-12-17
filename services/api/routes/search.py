import logging
import os
from typing import Literal
from uuid import UUID
from services.shared.planning import Question
from services.api.services.planner import plan

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
import httpx

from services.api import db
from services.api.services.research import augment
from services.api.services.briefing import instant_brief
from services.api.services.inference import embed_query
from services.api.services.retrieval import retrieve, suggested_headline
from services.api.services import search_cache
from services.api.services.synthesis import admission, consume, proxy
from services.shared.evidence import consensus_evidence, unique_articles


router = APIRouter()
log = logging.getLogger(__name__)


def encode_query(text):
    key = 'embed:' + search_cache.digest(os.getenv('EMBEDDING_MODEL', 'BAAI/bge-base-en-v1.5'), text)
    vector = search_cache.read(key)
    if vector is None:
        vector = embed_query(text)
        search_cache.write(key, vector, 86400)
    return vector


@router.get('/api/search')
@router.get('/search')
def search(
    q: str = Query(..., min_length=1, max_length=1000),
    limit: int = Query(10, ge=1, le=10),
    sentiment: str | None = None,
    mode: str = 'instant',
    domain: Literal['news', 'research'] = 'news', thread_id: UUID | None = None,
):
    if sentiment not in (None, 'positive', 'negative', 'neutral') or mode not in ('instant', 'summary', 'synthesis', 'ai_brief'):
        raise HTTPException(422, 'Invalid perspective or response mode')
    if not q.strip():
        raise HTTPException(422, 'A question is required')
    history = []
    if thread_id:
        rows = db.query("""SELECT m.role,left(m.content,400) AS content FROM chat_messages m
            JOIN chat_threads t ON t.id=m.thread_id WHERE t.id=%s AND t.domain=%s
            ORDER BY m.created_at DESC,m.id DESC LIMIT 4""", (thread_id, domain))
        if not rows:
            raise HTTPException(404, 'Conversation unavailable')
        history = [dict(prompt=user['content'], answer=answer['content'])
                   for answer,user in reversed(list(zip(rows[::2],rows[1::2])))]
    planned, backend, elapsed = plan(Question(query=q, active_domain=domain, history=history))
    headline = suggested_headline(q) if domain == 'news' else None
    if headline:
        planned = planned.model_copy(update={'standalone_query': headline,
                                             'entities': [headline, *planned.entities]})
    rejected = planned.intent == 'out_of_scope'
    limit = min(limit, 5)
    canonical_mode = 'instant' if mode == 'instant' else 'summary'
    args = (planned.model_dump_json(), sentiment, limit, domain, canonical_mode, search_cache.version(domain)) if not rejected else ()
    cached = search_cache.get(*args) if args else None
    augmentation = None
    if cached is None and args and canonical_mode == 'summary':
        cached = search_cache.get(*args[:4], 'instant', args[-1])
    if cached is not None:
        articles = cached['articles']
        timings = {
            **cached['timings'],
            'retrieval_ms': 0.0,
            'rerank_ms': 0.0,
            'total_ms': 0.0,
            'rerank_cached': True,
            'search_cache_hit': True,
        }
    elif rejected:
        articles, timings = [], {}
    else:
        try:
            articles, timings = retrieve(db.query, encode_query, planned, sentiment, 10, domain)
            if domain == 'research' and timings.get('eligible_count', len(articles)) < 3:
                augmentation = augment(planned.search_queries)
                if augmentation['added']:
                    articles, timings = retrieve(db.query, encode_query, planned, sentiment, 10, domain)
        except (OSError, ValueError, httpx.HTTPError) as exc:
            log.warning('Search inference failed: %s', exc)
            raise HTTPException(503, 'The local inference worker is not ready') from exc
        articles = unique_articles(articles)
        seen = set()
        first, others = [], []
        for row in articles:
            publisher = row.get('journal') or row['source']
            (others if publisher in seen else first).append(row)
            seen.add(publisher)
        articles = (first + others)[:limit]
        timings['search_cache_hit'] = False
        if augmentation is None or augmentation['providers_available'] == 2:
            search_cache.put(*args, {'articles': articles, 'timings': timings})
    message = None
    if rejected:
        message = ('Vantage News covers verified news reporting.' if domain == 'news'
                   else 'Vantage Research covers published studies and clearly identified preprints.')
    elif not articles:
        message = 'No matching reporting found yet.' if domain == 'news' else 'No matching studies found yet.'
    response = {
        'domain': domain, 'out_of_scope': rejected, 'message': message,
        'research_augmentation': augmentation,
        'evidence': {'consensus': consensus_evidence(articles)},
        'articles': articles,
        'briefing': {**instant_brief(articles), **({'message': message} if message else {})},
        'mode_requested': mode,
        'mode_used': 'instant',
        'status_note': None,
        'timings': timings,
        'stream_url': None,
    }
    if mode in ('summary', 'synthesis', 'ai_brief') and articles:
        prompt = (q + " Topic: " + planned.standalone_query)[:1000]
        stream, note = admission(prompt, articles)
        response.update(stream_url=stream, status_note=note, mode_used=('ai_brief' if mode == 'ai_brief' else 'summary') if stream else 'instant')
    timings.update(planner=backend, planning_ms=elapsed)
    if not rejected and not articles and domain != planned.preferred_domain:
        alternate, stats = retrieve(db.query, encode_query, planned, None, 10, planned.preferred_domain)
        if alternate:
            response.update(suggested_domain=planned.preferred_domain, suggested_count=stats.get('eligible_count', len(alternate)))
    return response


@router.get('/synthesize', include_in_schema=False)
@router.get('/summary')
def synthesize(ticket: str = Query(..., min_length=20, max_length=100)):
    item = consume(ticket)
    if not item:
        raise HTTPException(410, 'Synthesis ticket expired or already used')
    return StreamingResponse(
        proxy(item), media_type='text/event-stream',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
    )
