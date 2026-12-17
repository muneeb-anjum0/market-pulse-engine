from services.shared.corpus import DOMAINS, REFRESH_PRIORITY, revisions
import logging
import os
import signal
import socket
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import numpy as np
import torch
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from redis import Redis
from sentence_transformers import SentenceTransformer
from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

from services.shared.entities import clean_entities
from services.worker.models import registry, reranker
from services.worker.runtime import GPU_LOCK, MODELS_READY
from services.worker.telemetry import snapshot
from services.worker.governor import MAX_TEMP_C, MAX_VRAM_MB, batch_size
from services.worker.pipeline.synthesis import STARTUP_COMPLETE, prepare_model, serve

log = logging.getLogger(__name__)
STOP = threading.Event()


def worker_id():
    return os.getenv('WORKER_ID') or f'{socket.gethostname()}-{os.getpid()}'


def choose_batch_size(cuda_active, override=None):
    metrics = snapshot()
    return batch_size(os.getenv('GPU_BATCH_SIZE', '64'), cuda_active, metrics, override)


def claim_gpu_lease(redis, identifier, lease_key, cuda_available):
    if not cuda_available:
        return False
    owner = redis.get(lease_key)
    if owner == identifier:
        redis.expire(lease_key, 15)
        return True
    return bool(redis.set(lease_key, identifier, nx=True, ex=15))


def install_signals():
    def stop(signum, frame):
        STOP.set()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)


def prepare(rows, tokenizer):
    texts = [(row['title'] + ' ' + (row['body'] or ''))[:8000] for row in rows]
    tokens = tokenizer(texts, padding=True, truncation=True, max_length=256, return_tensors='pt')
    return texts, tokens


def run():
    logging.basicConfig(level=os.getenv('LOG_LEVEL', 'INFO'))
    torch.set_num_threads(4)
    torch.set_num_interop_threads(2)
    identifier = worker_id()
    os.environ['WORKER_ID'] = identifier
    redis = Redis.from_url(os.environ['REDIS_URL'], decode_responses=True)
    cuda_available = os.getenv('CUDA_AVAILABLE', 'auto').lower() != 'false' and torch.cuda.is_available()
    lease_key = 'gpu:lease:' + str(torch.cuda.get_device_properties(0).uuid if cuda_available else socket.gethostname())
    cuda_active = claim_gpu_lease(redis, identifier, lease_key, cuda_available)
    if cuda_available and os.getenv('CUDA_AVAILABLE', '').lower() == 'true':
        deadline = time.monotonic() + 16
        while not cuda_active and time.monotonic() < deadline and not STOP.wait(0.5):
            cuda_active = claim_gpu_lease(redis, identifier, lease_key, cuda_available)
    device = 'cuda:0' if cuda_active else 'cpu'
    dtype = torch.float16 if cuda_active else torch.float32
    if cuda_active:
        total_mb = snapshot().get('vram_total_mb', 6144)
        torch.cuda.set_per_process_memory_fraction(min(0.9, MAX_VRAM_MB / total_mb))
    pool = ConnectionPool(
        os.environ['DATABASE_URL'], min_size=1, max_size=2,
        kwargs={'row_factory': dict_row}, configure=register_vector,
    )
    pool.open(wait=True)
    serve()

    def renew_gpu_lease():
        while not STOP.wait(5):
            if cuda_active and redis.get(lease_key) == identifier:
                redis.expire(lease_key, 15)

    def publish_heartbeat():
        while not STOP.is_set():
            try:
                metrics = {
                    **snapshot(),
                    'worker_id': identifier,
                    'role': 'gpu-worker',
                    'batch_ready': int(MODELS_READY.is_set()),
                }
                redis.hset('workers:' + identifier, mapping=metrics)
                redis.expire('workers:' + identifier, 30)
                redis.hset('telemetry:gpu_worker', mapping=metrics)
                with pool.connection() as conn:
                    queue = conn.execute(
                        "SELECT count(*) FILTER (WHERE status='pending') AS pending,"
                        "count(*) FILTER (WHERE status='processing') AS processing,"
                        "count(*) FILTER (WHERE status='done') AS done,"
                        "count(*) FILTER (WHERE status='failed') AS failed FROM raw_articles"
                    ).fetchone()
                redis.hset('telemetry:queue', mapping={**queue, 'timestamp': time.time()})
                STOP.wait(15)
            except Exception:
                log.exception('Worker heartbeat failed')
                STOP.wait(5)

    threading.Thread(target=renew_gpu_lease, daemon=True, name='gpu-lease').start()
    if not cuda_active:
        log.info('Using CPU inference on worker %s', identifier)

    with GPU_LOCK:
        embedder = SentenceTransformer(
            os.environ['EMBEDDING_MODEL'], device=device,
            model_kwargs={'torch_dtype': dtype} if cuda_active else {},
        )
        tokenizer = AutoTokenizer.from_pretrained(os.environ['SENTIMENT_MODEL'])
        sentiment = AutoModelForSequenceClassification.from_pretrained(
            os.environ['SENTIMENT_MODEL'], torch_dtype=dtype,
        ).to(device).eval()
        ner = pipeline(
            'token-classification', model=os.environ['NER_MODEL'], aggregation_strategy='simple',
            device=0 if cuda_active else -1, torch_dtype=dtype,
        )
    registry.configure(embedder, device, cuda_active)
    MODELS_READY.set()
    threading.Thread(target=publish_heartbeat, daemon=True, name='worker-heartbeat').start()
    reranker.prepare()
    prepare_model()
    STARTUP_COMPLETE.set()

    window = deque(maxlen=20)
    retry_batch_size = None
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='tokenize')

    def claim(batch_size):
        news_since, research_since = redis.mget([REFRESH_PRIORITY + domain for domain in DOMAINS])
        with pool.connection() as conn:
            conn.execute(
                "UPDATE raw_articles SET status='pending',claimed_at=NULL "
                "WHERE status='processing' AND (claimed_at IS NULL OR claimed_at<NOW()-INTERVAL '10 minutes')"
            )
            return conn.execute(
                "UPDATE raw_articles SET status='processing',claimed_at=NOW() WHERE id IN "
                "(SELECT id FROM raw_articles WHERE status='pending' "
                "ORDER BY CASE WHEN (domain='news' AND scraped_at >= %s::timestamptz) "
                "OR (domain='research' AND scraped_at >= %s::timestamptz) THEN 0 ELSE 1 END, scraped_at ASC "
                "LIMIT %s FOR UPDATE SKIP LOCKED) RETURNING *",
                (news_since, research_since, batch_size),
            ).fetchall()

    def acquire_next():
        while not STOP.is_set() and redis.exists('gpu:interactive_priority'):
            STOP.wait(0.2)
        if STOP.is_set():
            return [], None, 16
        if cuda_active and redis.get(lease_key) == identifier:
            redis.expire(lease_key, 15)
        size = choose_batch_size(cuda_active, retry_batch_size)
        if cuda_active:
            while snapshot().get('temp_c', 0) >= MAX_TEMP_C and not STOP.wait(2):
                pass
            if STOP.is_set():
                return [], None, size
            size = choose_batch_size(cuda_active, size)
        rows = claim(size)
        future = executor.submit(prepare, rows, tokenizer) if rows else None
        return rows, future, size

    try:
        rows, token_future, batch_size = acquire_next()
        while not STOP.is_set():
            if not rows:
                STOP.wait(2)
                rows, token_future, batch_size = acquire_next()
                continue
            texts, inputs = token_future.result()
            next_rows, next_future, next_size = acquire_next()
            start = time.perf_counter()
            try:
                while not STOP.is_set() and (redis.exists('gpu:interactive_priority') or (cuda_active and (snapshot().get('temp_c', 0) >= MAX_TEMP_C or snapshot().get('vram_used_mb', 0) >= MAX_VRAM_MB - 350))):
                    STOP.wait(0.2)
                if STOP.is_set():
                    break
                # Yield between microbatches so a planner can take the GPU during a large claim.
                vectors, probabilities, entities = [], [], []
                step = 4 if cuda_active else batch_size
                for offset in range(0, len(texts), step):
                    while not STOP.is_set() and redis.exists('gpu:interactive_priority'):
                        STOP.wait(0.1)
                    chunk = texts[offset:offset + step]
                    precision = torch.autocast('cuda', dtype=torch.float16) if cuda_active else nullcontext()
                    with GPU_LOCK, torch.inference_mode(), precision:
                        vectors.extend(embedder.encode(chunk, normalize_embeddings=True,
                                                       convert_to_numpy=True, show_progress_bar=False))
                        batch = {k: v[offset:offset + step].to(device) for k, v in inputs.items()}
                        probabilities.extend(sentiment(**batch).logits.softmax(-1).float().cpu().numpy())
                        entities.extend(ner([text[:2000] for text in chunk], batch_size=min(step, 16), num_workers=0))
                elapsed_ms = (time.perf_counter() - start) * 1000
                with pool.connection() as conn:
                    for row, vector, probs, extracted, text in zip(rows, vectors, probabilities, entities, texts):
                        scores = {sentiment.config.id2label[index].lower(): float(value) for index, value in enumerate(probs)}
                        cleaned = clean_entities(extracted, text[:2000])
                        conn.execute(
                            'INSERT INTO enriched_insights(article_id,sentiment_label,sentiment_score,sentiment_probs,entities,keywords,embedding,inference_ms) '
                            'VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(article_id) DO UPDATE SET '
                            'embedding=excluded.embedding,entities=excluded.entities,keywords=excluded.keywords,'
                            'sentiment_score=excluded.sentiment_score,sentiment_label=excluded.sentiment_label,'
                            'sentiment_probs=excluded.sentiment_probs,inference_ms=excluded.inference_ms,processed_at=now()',
                            (row['id'], max(scores, key=scores.get), scores['positive'] - scores['negative'],
                             Jsonb(scores), Jsonb(cleaned), list({entity['text'] for entity in cleaned}),
                             np.asarray(vector, dtype=np.float32), elapsed_ms / len(rows)),
                        )
                        conn.execute(
                            "UPDATE raw_articles SET status='done',error_message=NULL,claimed_at=NULL WHERE id=%s",
                            (row['id'],),
                        )
                try:
                    redis.mset(revisions({row.get('domain', 'news') for row in rows}))
                except Exception:
                    log.exception('Could not invalidate search cache')
                window.append((len(rows), elapsed_ms))
                docs_per_sec = sum(count for count, _ in window) * 1000 / sum(ms for _, ms in window)
                redis.hset('telemetry:gpu_worker', mapping={
                    'last_batch_at': time.time(), 'docs_per_sec': docs_per_sec,
                    'batch_latency_ms': elapsed_ms, 'batch_size': len(rows),
                })
                retry_batch_size = None
            except Exception as exc:
                log.exception('Enrichment batch failed')
                retry_batch_size = max(16, len(rows) // 2) if isinstance(exc, torch.cuda.OutOfMemoryError) else None
                if cuda_active and isinstance(exc, torch.cuda.OutOfMemoryError):
                    torch.cuda.empty_cache()
                with pool.connection() as conn:
                    for row in rows:
                        conn.execute(
                            "UPDATE raw_articles SET retry_count=retry_count+1,status=CASE WHEN retry_count>=4 THEN 'failed' ELSE 'pending' END,"
                            'error_message=%s,claimed_at=NULL WHERE id=%s',
                            (str(exc)[:2000], row['id']),
                        )
                STOP.wait(3)
            rows, token_future, batch_size = next_rows, next_future, next_size
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
        if cuda_active and redis.get(lease_key) == identifier:
            redis.delete(lease_key)
        pool.close()


if __name__ == '__main__':
    install_signals()
    run()
