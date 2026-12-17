import re
import os
import time
import httpx
from fastapi import HTTPException
from services.api.services import search_cache
from services.api.services.inference import headers
from services.shared.planning import Question, Plan, normalize, compact
from services.shared.query_terms import terms


def outside_scope(question):
    text = question.strip().casefold().rstrip('?! .')
    return bool(re.fullmatch(r'(?:what is |calculate |solve )?[\d\s.+*/%()-]+(?: of [\d.]+)?', text)
                or re.fullmatch(r'hi|hello|hey|good (?:morning|evening)|how are you|thanks|thank you', text)
                or re.match(r'(?:please )?(?:write|generate|show me|give me|create) (?:me )?(?:a |some )?(?:python|javascript|code|script|sql|recipe)\b', text)
                or re.match(r'(?:how (?:do i|to) (?:cook|bake|make)|recipe for|what is the capital of|who invented|how many planets)\b', text))


def timeout_plan(question):
    text = question.query
    if question.history and len(compact(text).split()) < 2:
        text = question.history[-1].prompt + ' ' + text
    words = terms(text)
    preferred = ('news' if 'news' in text.lower().split() else
                 'research' if 'studies' in text.lower().split() else question.active_domain)
    return normalize(question, Plan(intent='out_of_scope' if outside_scope(question.query) else 'search',
        preferred_domain=preferred, entities=[], keywords=words, search_queries=[compact(text)],
        standalone_query=text[:1000]))


def plan(question: Question):
    key = 'plan:' + search_cache.digest('v2', ' '.join(question.query.lower().split()),
                                        question.active_domain, question.model_dump()['history'])
    cached = search_cache.read(key)
    if cached:
        return Plan.model_validate(cached), 'cache', 0
    start = time.monotonic()
    try:
        response = httpx.post(os.getenv('WORKER_URL','http://gpu-worker:8001') + '/plan',
                              json=question.model_dump(), headers=headers(), timeout=4)
        if response.status_code == 504:
            raise httpx.ReadTimeout('Planner busy')
        result = Plan.model_validate(response.raise_for_status().json())
    except httpx.TimeoutException:
        return timeout_plan(question), 'timeout', round((time.monotonic()-start)*1000)
    except (ValueError, httpx.HTTPError) as exc:
        raise HTTPException(503, 'Please retry your question in a moment.') from exc
    search_cache.write(key, result.model_dump(), 3600)
    return result, 'qwen', round((time.monotonic()-start)*1000)
