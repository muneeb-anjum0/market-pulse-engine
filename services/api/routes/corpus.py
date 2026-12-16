from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Query

from services.api.db import query
from services.api.routes.health import health, redis_client
from services.shared.corpus import DOMAINS, REFRESH_QUEUE, revisions

router = APIRouter(prefix='/api')


@router.post('/refresh', status_code=202)
def refresh(domain: Literal['news', 'research', 'all'] = 'all'):
    redis = redis_client()
    job_id = uuid4().hex
    job_key = 'refresh:job:' + job_id
    with redis.pipeline() as pipe:
        pipe.mset(revisions(DOMAINS if domain == 'all' else (domain,)))
        pipe.hset(job_key, mapping={'state': 'queued', 'domain': domain})
        pipe.expire(job_key, 86400)
        pipe.rpush(REFRESH_QUEUE, job_id)
        pipe.execute()
    return {'job_id': job_id, 'state': 'queued', 'domain': domain}


@router.get('/status')
@router.get('/telemetry')
def status(job_id: str | None = Query(None, pattern=r'^[a-f0-9]{32}$')):
    payload = health()
    rows = query("""SELECT domain, count(*) AS total, count(*) FILTER (WHERE status='done') AS searchable
                    FROM raw_articles GROUP BY domain""")
    counts = {row['domain']: row for row in rows}
    for domain in DOMAINS:
        payload[domain + '_count'] = counts.get(domain, {}).get('total', 0)
        payload[domain + '_searchable'] = counts.get(domain, {}).get('searchable', 0)
    if job_id:
        job = redis_client().hgetall('refresh:job:' + job_id)
        if job.get('state') == 'ingested':
            pending = query("""SELECT count(*) AS pending, count(*) FILTER (WHERE status='failed') AS failed
                         FROM raw_articles WHERE scraped_at >= %s AND id <= %s
                           AND domain=ANY(%s) AND status <> 'done'""",
                            (job['started_at'], int(job['last_id']),
                             list(DOMAINS) if job['domain'] == 'all' else [job['domain']]))[0]
            if pending['pending'] == pending['failed']:
                job['state'] = 'completed'
                job['embedding_failed'] = pending['failed']
            else:
                job['state'] = 'embedding'
        payload['refresh'] = {'job_id': job_id, **job} if job else None
    return payload
