from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
import httpx

from services.api import db
from services.api.services.briefing import instant_brief
from services.api.services.inference import embed_query
from services.api.services.retrieval import retrieve
from services.api.services import search_cache
from services.api.services.synthesis import admission, consume, proxy
from services.shared.evidence import consensus_evidence, unique_articles

router = APIRouter()


@lru_cache(maxsize=128)
def encode_query(text):
    return embed_query(text)


@router.get('/search')
def search(
    q: str = Query(..., min_length=1, max_length=1000),
    limit: int = Query(10, ge=1, le=10),
    sentiment: str | None = None,
    mode: str = 'instant',
):
    if sentiment not in (None, 'positive', 'negative', 'neutral') or mode not in ('instant', 'summary', 'synthesis', 'ai_brief'):
        raise HTTPException(422, 'Invalid perspective or response mode')
    if not q.strip():
        raise HTTPException(422, 'A question is required')
    cached = search_cache.get(q, sentiment, limit)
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
    else:
        try:
            articles, timings = retrieve(db.query, encode_query, q.strip(), sentiment, limit)
        except (OSError, ValueError, httpx.HTTPError) as exc:
            raise HTTPException(503, 'The local inference worker is not ready') from exc
        articles = unique_articles(articles)
        timings['search_cache_hit'] = False
        search_cache.put(q, sentiment, limit, {'articles': articles, 'timings': timings})
    response = {
        'evidence': {'consensus': consensus_evidence(articles)},
        'articles': articles,
        'briefing': instant_brief(articles),
        'mode_requested': mode,
        'mode_used': 'instant',
        'status_note': None,
        'timings': timings,
        'stream_url': None,
    }
    if mode in ('summary', 'synthesis', 'ai_brief') and articles:
        stream, note = admission(q, articles)
        response.update(stream_url=stream, status_note=note, mode_used=('ai_brief' if mode == 'ai_brief' else 'summary') if stream else 'instant')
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
