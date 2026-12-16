# Running it without making it a second job

[Back to the project](../README.md) · [Server setup](razer-server-setup.md) · [AI behavior](ai-and-rag.md)

Once the images and models are cached, the normal routine is pleasantly small:
check the queue, glance at temperature, read something interesting. This guide is
for the first start and the occasional day when a feed or container needs attention.

## First start

For the CPU and GPU quickstarts, start with [SETUP.md](../SETUP.md).

For the simplest start, use Docker Engine and Compose. The base stack runs on CPU.
For GPU inference, install NVIDIA Container Toolkit and use the GPU overlay described
in [SETUP.md](../SETUP.md) and the [server guide](razer-server-setup.md#give-docker-access-to-cuda).

From a fresh checkout:

```bash
git clone https://github.com/muneeb-anjum0/vantage.git
cd vantage
cp .env.example .env
chmod 600 .env
```

Edit `.env` before starting. Choose a strong `POSTGRES_PASSWORD`, put the same
URL-encoded password in `DATABASE_URL`, and give `SYNTHESIS_TOKEN` a separate random
value. `openssl rand -hex 32` is a convenient way to generate a token. Keep the file
private and out of Git. Preserve an existing installation's `.env` rather than
replacing it with the example.

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f --tail=100 api gpu-worker
```

The first start downloads images and several GB of model weights. The first
analytics request also downloads DuckDB's PostgreSQL extension. That is normal
first-run work, not a reason to delete the data volumes and start again.

```bash
curl -fsS http://localhost:8000/health | python3 -m json.tool
```

Open the [LAN dashboard](http://192.168.100.10:8000) or
[Tailscale dashboard](http://100.126.159.102:8000) on the reference installation.
On another host, use its own address. The API binds to `0.0.0.0:8000`, with no
application login; keep access on a trusted private network. Interactive API docs
are at `/docs`, with the schema at `/openapi.json`.


## Project layout

- `services/api/` contains FastAPI routes, database access, retrieval services and the static interface.
- `services/worker/` contains model loading, enrichment, GPU governance and private inference routes.
- `services/scraper/` contains the YAML-backed registry, feed fetcher and parsers.
- `services/shared/` contains entity cleanup, evidence formatting and database schema support.
- `infra/` contains PostgreSQL initialization, idempotent migrations, feed settings and optional systemd units.
- `tests/` contains API, feed, retrieval, synthesis, UI and worker checks.

## Configuration

Defaults below come from [.env.example](../.env.example). Database credentials are
used during initial volume creation. Changing the environment file later does not
rotate the password of an already initialized PostgreSQL role.

| Variable | Default | What to know |
|---|---|---|
| `POSTGRES_USER` | `pulse` | Initial database role |
| `POSTGRES_PASSWORD` | `change-me` | Replace before first deployment |
| `POSTGRES_DB` | `pulse` | Initial database name |
| `DATABASE_URL` | `postgresql://pulse:change-me@postgres:5432/pulse` | Internal DSN, matching the actual database credentials |
| `REDIS_URL` | `redis://redis:6379/0` | Internal coordination/telemetry store |
| `GPU_BATCH_SIZE` | `64` | Initial worker claim and inference batch size |
| `SCRAPE_INTERVAL_SECONDS` | `300` | Target sweep-start cadence |
| `EMBEDDING_MODEL` | `BAAI/bge-base-en-v1.5` | Must preserve the schema's 768 dimensions |
| `SENTIMENT_MODEL` | `ProsusAI/finbert` | Expected three-label sentiment model |
| `NER_MODEL` | `dslim/bert-base-NER` | Expected BERT-style entity labels |
| `RERANKER_MODEL` | `BAAI/bge-reranker-base` | Scorer runs in the worker on CUDA or CPU |
| `QWEN_WORKER_MEMORY_LIMIT` | `10g` | Worker cgroup limit for host RAM offload |
| `LLM_MODEL` | `Qwen/Qwen2.5-3B-Instruct` | NF4 synthesis preloaded on GPU startup |
| `WORKER_URL` | `http://gpu-worker:8001` | Private worker service, not a published port |
| `SYNTHESIS_TOKEN` | `change-me` | Shared private-service secret; replace it |
| `SEARCH_MIN_RERANK_SCORE` | `0.0` | Minimum relevance logit before sentiment selection |
| `SEARCH_MIN_SIMILARITY` | `0.35` | Minimum cosine similarity before sentiment selection |
| `SEARCH_CACHE_TTL_SECONDS` | `30` | Redis lifetime for matching search results |

Compose also supplies `OMP_NUM_THREADS=4`, `HF_HOME=/cache/huggingface` and
`HF_HUB_DISABLE_XET=1` to inference services. Worker tokenizer parallelism is
disabled. The worker keeps article, query and reranker models in its model cache. The API does
not load local embedding or reranking models.

## Everyday commands

| Task | Command |
|---|---|
| Build and start | `make up` or `docker compose up -d --build` |
| Stop while preserving volumes | `make down` or `docker compose down` |
| Restart existing containers | `make restart` or `docker compose restart` |
| Follow logs | `make logs` or `docker compose logs -f --tail=100` |
| Watch the GPU | `make gpu` or `watch -n 1 nvidia-smi` |
| Inspect health | `make health` |
| Rebuild only the interface/API | `docker compose up -d --build api` |
| Inspect actual usage | `docker stats --no-stream` |

Restarting alone does not rebuild changed source files. Routine upgrades preserve
`.env` and volumes. `docker compose down -v` deletes persistent data and model
caches; it is not an upgrade step.

## Public endpoints at a glance

| Endpoint | Purpose |
|---|---|
| `GET /` | Daylight Emerald chat interface |
| `GET /health` | Cached queue counts, scraper freshness, hardware and model state |
| `GET /search` | Shared hybrid retrieval, optional perspective and response mode |
| `GET /summary` | Single-use ticket stream for a prepared AI answer |
| `GET /suggestions` | Up to 12 developing-story prompts with source/category metadata |
| `GET /sources` | All configured source groups and their live counts |
| `GET /trends` | DuckDB sentiment, hourly volume and momentum |
| `GET /entities` | Cleaned ORG/MISC mention leaderboard |
| `GET /analytics` | Not implemented; use `/trends` and `/entities` |

### Search and local synthesis

```bash
curl -fsSG http://localhost:8000/search \
  --data-urlencode 'q=GPU infrastructure' \
  --data 'mode=instant' --data 'limit=10'

curl -fsSG http://localhost:8000/search \
  --data-urlencode 'q=GPU infrastructure' \
  --data 'sentiment=negative' --data 'mode=summary'
```

`q` must contain 1 to 1,000 characters and cannot be whitespace alone. `limit` is
1 to 10, default 10. Sentiment is omitted for all perspectives, or one of `positive`,
`neutral`, `negative`. Mode is `instant` or `summary`. The legacy `synthesis` and `ai_brief` values remain accepted.

The response contains `articles`, `briefing`, `evidence`, `timings`, `mode_requested`,
`mode_used`, `status_note` and `stream_url`. Each article includes a title, cleaned
summary, exact URL, source, sentiment, entities, cosine similarity, RRF score and
reranker score. These ranking scores are different signals, not interchangeable
probabilities. The result can legitimately contain fewer than ten articles or none.

Both modes retrieve the same ordered context for the same query, perspective and
limit against the same data. Relevance is checked before perspective selection and
slicing. `timings` reports the scoring backend/cache state, effective cutoffs,
candidate count, relevance-eligible count and perspective count.

If `mode_used` is `summary`, fetch the returned `stream_url` once:

```bash
curl -N 'http://localhost:8000/summary?ticket=THE_RETURNED_TICKET'
```

This is Server-Sent Events: `status`, `section`, `sentence`, `done` or `fallback`.
Sentence payloads contain text/citation segments and resolved Markdown links. The
final event includes the complete deduplicated source directory. The UI renders
Overview, optional additional details and Sources, using verified retrieved URLs.

The API waits up to 30 seconds for Qwen warmup. A busy GPU or an expired wait can return Instant Brief. Unknown source IDs,
empty/refused model output and runtime/resource interruptions also retain explicit
fallbacks. Tickets expire after 90 seconds and cannot be replayed; expired/used
tickets return 410. Invalid search parameters return 422; reranker startup returns
503 until ready. A 200 health response alone is not model readiness.

### Health, feed counts and suggestions

```bash
curl -fsS http://localhost:8000/health | python3 -m json.tool
curl -fsS http://localhost:8000/sources | python3 -m json.tool
curl -fsS http://localhost:8000/suggestions | python3 -m json.tool
```

`/health` reads Redis telemetry: queue counts, worker/scraper samples, stale flags,
retrieval readiness, synthesis state and `last_refreshed_at`. Worker samples become
stale after three minutes in the API; scraper freshness allows at least ten minutes.
Container heartbeats use their own shorter checks. None guarantees an external feed
is healthy at this moment.

`/sources` includes the polling interval, registry names/URLs/categories, article
and enriched counts and latest ingestion time. Its counts come from PostgreSQL.
`/suggestions` reports up to 12 prompts with `source_count`, `category`,
`dominant_sentiment`, membership and time metadata, plus the 12-hour window and
0.80 similarity threshold. Fewer prompts means fewer qualifying clusters.

### Analytics endpoints

```bash
curl -fsS 'http://localhost:8000/trends?hours=24' | python3 -m json.tool
curl -fsS 'http://localhost:8000/entities?hours=24&limit=8' | python3 -m json.tool
```

`/trends` accepts 1 to 720 hours, default 24. It returns `sources`, `hourly` and
`momentum` collections. Ingestion buckets include pending articles; sentiment
averages use available enrichment. `/entities` uses the same hour bounds and a
limit of 1 to 100, default 20. Results contain mention count, signed sentiment,
dominant label and latest headline.

The drawer calls these endpoints separately. `/analytics` currently returns 404;
it is not an alias or a missing setup step.

## Running the test suite

Tests use in-memory fixtures and isolated dependencies. They do not need a GPU or
a production DSN. The built API image is the convenient full-suite environment
because it includes the API dependencies:

```bash
docker compose build api
docker run --rm --user 0 -v "$PWD:/app:ro" -w /app vantage-api \
  sh -c 'pip install -q -r tests/requirements.txt && python -m pytest -q -p no:cacheprovider'
```

That image name is Compose's default for this checkout; use the actual API image
from `docker compose images` if you set a different project name. The reference
suite has **90 passing tests**, with one optional live latency test skipped.
No production environment file is passed to this disposable test container.

The Makefile also has `make test`, using the built API image and isolated test
requirements. Production credentials are not passed to that test container.

The optional real-GPU latency test requires a running, idle inference service:

```bash
RUN_LIVE_RERANK_BENCHMARK=1 python -m pytest -q -s tests/test_reranker_latency.py
```

Run that from an environment with the test dependencies and access to the API.
`LIVE_API_URL` defaults to `http://127.0.0.1:8000`. It requires seven uncached GPU
results and checks a median below 150 ms, not cold loads or CPU fallback.

For UI verification, [browser_daylight.cjs](../tests/browser_daylight.cjs) requires
Playwright for Node and installed Chromium:

```bash
node tests/browser_daylight.cjs
```

It uses real read-only searches and local synthesis, checks both modes, monograms,
source highlighting, drawer access, mobile layout and reduced motion. Node is for
this optional development check, not the frontend build/runtime. The latest live
check preserved matching article IDs across modes and introduced no database rows.

## When something feels off

- **A fresh model is slow:** follow API/worker logs and let downloads finish. CPU
  and worker caches survive restarts. Query embeddings reuse the worker model.
- **Positive or negative is empty:** check relevance cutoffs and the query. Sparse
  results can be correct; the app intentionally avoids filling with unrelated stories.
- **The worker is warm or out of memory:** reduce `GPU_BATCH_SIZE`, inspect NVML
  and host RAM, and check cooling. Batches shrink after OOM; enrichment pauses at 95 C.
- **AI falls back:** inspect `/health.synthesis`, the note and worker logs. An active
  batch or another answer can legitimately occupy the shared CUDA lock.
- **A feed fails:** inspect scraper logs and endpoint counts. Feeds commit separately;
  one blocked site should not stop the rest of the cycle.
- **Charts fail on first use:** check HTTPS access to `extensions.duckdb.org` and
  PostgreSQL connectivity. The DuckDB extension installs on demand.
- **The database rejects credentials:** compare the DSN with the actual initialized
  role. Editing `.env` does not rotate that role's password.
- **Disk usage keeps growing:** article retention is not automatic. Monitor data and
  model volumes, and plan archival deliberately rather than deleting live rows to test.

Fresh volumes use [init.sql](../infra/sql/init.sql). Existing installations receive the
idempotent full-text additions through [db.py](../services/api/db.py). The optional
[entity cleanup tool](../infra/sql/clean_entities.py) changes stored entity/keyword fields;
it is maintenance to review explicitly, not part of tests or documentation checks.

## Backups and a safe rehearsal

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

Protect that file like the database itself. Rehearse restoration into a separate,
prepared empty database with pgvector available, using its own connection URL:

```bash
psql "$PULSE_RESTORE_DATABASE_URL" -v ON_ERROR_STOP=1 < backup.sql
```

Use an isolated restore target, not the running production database. A dump is much
more reassuring once you have actually restored it somewhere safe. Ordinary
`docker compose down` preserves volumes; routine testing and upgrades should too.

## External volumes and inference

The four Compose volumes are external and keep their original
market-pulse-engine names. This preserves live data and removes project
ownership warnings. Fresh installations must create pgdata, redisdata, models
and api_models with docker volume create before starting Compose.

Use the GPU overlay for CUDA deployments. The primary generated mode is summary,
with synthesis and ai_brief retained as aliases. Worker /status reports loaded,
startup_complete and model_devices. The observed uncached reranker median is
about 81 ms. Qwen uses automatic GPU and RAM placement and stays resident.

### News and Research API

`GET /api/search` and the existing `GET /search` accept `domain=news|research`
(default `news`) and `mode=instant|summary`. Each hit includes its domain.
Research hits also carry authors, journal, year, study type, and DOI when supplied
by the provider. Preprints belong to Research and should be labeled as such.
Use `out_of_scope` and `message` for abstentions and empty results, and follow
`stream_url` once when AI Summary is available.

`POST /api/refresh?domain=all` queues work and returns HTTP 202 and a `job_id`.
Pass the ID to `GET /api/status?job_id=...` to follow ingestion and embedding.
`GET /api/status` and `GET /api/telemetry` expose stored counts, searchable counts,
and the last completed scrape time. The legacy UI continues to use News.

The scraper polls News on the normal interval and Research hourly. Research uses
Europe PMC, PubMed, OpenAlex, and arXiv. Sparse Research queries send the topic to
Europe PMC and OpenAlex, embed available abstracts locally, and rank them with
the same relevance checks as stored studies. Provider outages can limit recall.
