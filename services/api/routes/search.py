import logging
import os
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
import httpx

from services.api import db
from services.api.services.research import augment
from services.api.services.briefing import instant_brief
from services.api.services.inference import embed_query
from services.api.services.retrieval import retrieve
from services.api.services import search_cache
from services.api.services.synthesis import admission, consume, proxy
from services.shared.evidence import consensus_evidence, unique_articles
from services.shared.query_terms import provider_queries, terms

router = APIRouter()
log = logging.getLogger(__name__)


def encode_query(text):
    key = 'embed:' + search_cache.digest(os.getenv('EMBEDDING_MODEL', 'BAAI/bge-base-en-v1.5'), text)
    vector = search_cache.read(key)
    if vector is None:
        vector = embed_query(text)
        search_cache.write(key, vector, 86400)
    return vector


def outside_scope(question):
    text = question.strip().casefold().rstrip('?! .')
    return bool(re.fullmatch(r'(?:what is |calculate |solve )?[\d\s.+*/%()-]+(?: of [\d.]+)?', text)
                or re.fullmatch(r'hi|hello|hey|good (?:morning|evening)|how are you|thanks|thank you', text)
                or re.match(r'(?:please )?(?:write|generate|show me|give me|create) (?:me )?(?:a |some )?(?:python|javascript|code|script|sql|recipe)\b', text)
                or re.match(r'(?:how (?:do i|to) (?:cook|bake|make)|recipe for|what is the capital of|who invented|how many planets)\b', text))


@router.get('/api/search')


@router.get('/search')
def search(
    q: str = Query(..., min_length=1, max_length=1000),
    limit: int = Query(10, ge=1, le=10),
    sentiment: str | None = None,
    mode: str = 'instant',
    domain: Literal['news', 'research'] = 'news',
):
    if sentiment not in (None, 'positive', 'negative', 'neutral') or mode not in ('instant', 'summary', 'synthesis', 'ai_brief'):
        raise HTTPException(422, 'Invalid perspective or response mode')
    if not q.strip():
        raise HTTPException(422, 'A question is required')
    rejected = outside_scope(q)
    canonical_mode = 'instant' if mode == 'instant' else 'summary'
    args = (q, sentiment, limit, domain, canonical_mode, search_cache.version(domain)) if not rejected else ()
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
            articles, timings = retrieve(db.query, encode_query, q.strip(), sentiment, limit, domain)
            if domain == 'research' and timings.get('eligible_count', len(articles)) < 3:
                augmentation = augment(q.strip())
                if augmentation['added']:
                    articles, timings = retrieve(db.query, encode_query, q.strip(), sentiment, limit, domain)
        except (OSError, ValueError, httpx.HTTPError) as exc:
            log.warning('Search inference failed: %s', exc)
            raise HTTPException(503, 'The local inference worker is not ready') from exc
        articles = unique_articles(articles)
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
        prompt = q
        if domain == 'research' and len(terms(q)) <= 4:
            _, academic_topic = provider_queries(q)
            prompt = ('What did the studies find about ' + academic_topic +
                      '? Keep the JSON brief under 180 words with one or two distinct analysis points.')
        stream, note = admission(prompt, articles)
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
