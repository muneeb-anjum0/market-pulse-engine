# Market Pulse Engine

A self-hosted market and technology intelligence system that turns public feeds into searchable, structured signals. Asynchronous scrapers ingest RSS/Atom articles; three local Transformer models produce embeddings, financial sentiment and named entities on a GTX 1060. PostgreSQL stores the durable queue and vector index, Redis publishes live telemetry, and DuckDB computes analytical views.

The white conversational interface starts with “Ask us anything.” and transitions into a scrolling research thread. Each answer summarizes retrieved articles with sentiment counts, relevance badges, entity tags and original source links. A separate analytics drawer keeps source charts and entity rankings available without crowding the conversation.

Conversation answers use retrieval and deterministic statistical summarization. Follow-up messages search independently; conversation history stays in the browser tab and resets with New chat. Financial sentiment describes article language.

![White conversational interface](docs/interface.png)

## Capabilities

- Concurrent ingestion from Hacker News, TechCrunch, Ars Technica, The Verge, CNBC Tech/Markets, Lobsters, Hugging Face Blog, NVIDIA Developer Blog, MarketWatch and Dev.to AI.
- URL normalization, 14-day Redis deduplication and PostgreSQL uniqueness as the durable safeguard.
- Distributed, atomic worker claims with retries, stale-claim recovery and CPU preparation overlapping GPU inference.
- Normalized 768-dimensional semantic retrieval through pgvector HNSW; optional sentiment filtering.
- Three-class FinBERT sentiment probabilities and a signed positive-minus-negative score.
- Named entities cleaned using original character spans, WordPiece merging, confidence thresholds and fragment filtering.
- Live GPU utilization, temperature, power, VRAM, throughput and queue telemetry; ingestion and sentiment charts through DuckDB.

Public feeds can change availability or rate-limit requests. All replacement feeds returned HTTP 200 during acceptance testing; availability is not guaranteed. Reddit is no longer polled. Scrapers analyze feed-provided text, not full pages, and do not execute publisher JavaScript.

## Architecture

```mermaid
flowchart LR
    Sources[Public RSS / Atom feeds] --> Scraper[Async HTTP/2 scraper]
    Scraper -->|URL TTL cache| Redis[(Redis 7)]
    Scraper -->|ON CONFLICT deduplication| PG[(PostgreSQL 17 + pgvector)]
    PG -->|SKIP LOCKED claims| Worker[CUDA worker: BGE / FinBERT / NER]
    Worker -->|Entities, sentiment, vectors| PG
    Worker -->|Hardware and queue snapshots| Redis
    PG --> DuckDB[DuckDB PostgreSQL scanner]
    DuckDB --> API[FastAPI]
    PG -->|Cosine retrieval| API
    CPU[BGE query encoder on CPU] --> API
    Redis -->|Cached health metrics| API
    API --> UI[White conversational UI + analytics drawer]
```

PostgreSQL is authoritative. Redis holds disposable deduplication keys and telemetry; cache eviction cannot create duplicate database rows. `/health` reads cached queue counts and GPU/scraper metrics without querying PostgreSQL per request. Queue counts are sampled by the worker every five seconds; health marks telemetry stale after three minutes. Container checks verify process responsiveness/heartbeats, not external feed availability or complete model readiness.

## Hardware and thermal engineering

Reference host: Ubuntu 24.04.5 LTS, Intel i7-8750H (6 cores / 12 threads), 16 GB DDR4, GTX 1060 6 GB, driver 580, NVIDIA Container Toolkit. The driver advertises CUDA 13 compatibility; the worker deliberately uses the CUDA **12.4** runtime with PyTorch **2.5.1** for this Pascal GPU. API and scraper use Python 3.12; the requested PyTorch worker base supplies Python 3.11.

| Model | Purpose | Runtime |
|---|---|---|
| `BAAI/bge-base-en-v1.5` | Normalized 768-dimensional embeddings | GPU FP16; separate CPU copy for queries |
| `ProsusAI/finbert` | Positive / negative / neutral probabilities | GPU FP16 |
| `dslim/bert-base-NER` | ORG, MISC, PER and LOC entities | GPU FP16, simple aggregation, score ≥ 0.75 |

All three models are concurrently resident on `cuda:0`. Forward passes execute sequentially under `torch.inference_mode()` and FP16 autocast to constrain peak memory; they are not launched simultaneously on separate CUDA streams. A background thread claims and pre-tokenizes the next sentiment batch while the current batch runs. BGE and NER manage their own tokenizer paths. Pascal has no Tensor Cores, so FP16 reduces storage but does not imply modern-GPU throughput.

| GPU budget | Approximate allocation |
|---|---:|
| Three FP16 BERT-family weight sets | 0.6–0.7 GiB |
| Context, workspaces and allocator reserve | workload-dependent |
| Activations | depend on batch size and sequence lengths |
| PyTorch allocator cap | 4.8 GiB (80% of 6 GiB) |
| Total VRAM acceptance ceiling | 5.2 GiB target, including non-PyTorch overhead |

The allocator cap leaves additional room for CUDA overhead, but is not a hard device-wide VRAM limit. NVML reports actual memory. Default batch size is 64; OOM halves future batch size and clears unused cache. Text is bounded to 8,000 characters for embedding/sentiment and 2,000 characters for NER; sentiment tokenization truncates at 256 tokens. GPU inference pauses at **83°C** until temperature falls. NVIDIA reports a **1670 MHz maximum graphics/SM clock** and **4004 MHz maximum memory clock** on this host. The application does not change GPU clocks, power limits or fan policy; these are hardware-reported ceilings, not software-enforced thermal settings.

A short 64-article replay measured ~80.4% mean utilization across active 200 ms samples (100% peak), ~1007 MiB maximum sampled VRAM and 54°C maximum temperature. Rolling active-batch throughput reached ~32 documents/sec. Idle utilization and throughput return to zero. These observations are not a sustained thermal certification or a guarantee of 80–90% utilization for every feed mix. Warm end-to-end searches measured ~33 ms after a ~75 ms first sample; cold model loading takes longer.

### Host memory envelope

| Service | RAM and combined RAM/swap limit |
|---|---:|
| PostgreSQL | 3 GiB |
| Redis | 512 MiB |
| Scraper | 1.5 GiB |
| GPU worker | 5.5 GiB |
| API | 2 GiB |
| **Total** | **12.5 GiB** |

`memswap_limit` equals `mem_limit`, preventing container swap use. Other host processes can still exhaust host memory. Redis is capped internally at 384 MiB with allkeys-LRU eviction. Docker logs rotate at 10 MiB × 3 files per service.

## Repository layout

```text
market-pulse-engine/
├── docker-compose.yml         # Five services, health checks, limits and volumes
├── Makefile                   # Operator commands
├── .env.example               # Configuration template; .env stays untracked
├── .gitignore
├── .dockerignore
├── README.md
├── sql/
│   ├── init.sql               # Tables, pgvector extension, HNSW and JSONB indexes
│   └── clean_entities.py      # Transactional, idempotent cleanup of stored entities
├── docs/interface.png         # Screenshot from the deployed interface
├── shared/
│   └── entities.py            # Entity normalization used by API, worker and cleanup
├── scrapers/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── config.py              # Source registry and scrape interval
│   ├── parsers.py             # RSS/Atom normalization and HTML cleanup
│   └── ingest.py              # Async polling, retries, deduplication and inserts
├── worker/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── telemetry.py           # NVML hardware snapshots
│   └── enrich.py              # Model loading, prefetching and transactional enrichment
├── api/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── db.py                  # Bounded PostgreSQL connection pool
│   ├── analytics.py           # DuckDB trends and filtered entity aggregation
│   ├── main.py                # FastAPI routes and CPU semantic encoder
│   └── static/index.html      # Responsive interface; no Node build step
└── tests/
    ├── requirements.txt
    ├── test_parsers.py
    ├── test_entities.py
    └── test_api.py
```

## Installation

Install Docker Engine with Compose v2 and NVIDIA Container Toolkit for Ubuntu, then verify GPU passthrough. GNU Make is optional (`sudo apt-get install make`); tests run in Docker and do not need a host Python virtual environment.

```bash
nvidia-smi
docker run --rm --gpus all pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime nvidia-smi
cp .env.example .env
chmod 600 .env
# Set a strong POSTGRES_PASSWORD and the same password in DATABASE_URL.
docker compose up -d --build
docker compose ps
curl -fsS http://localhost:8000/health
```

Do not overwrite an existing `.env` on an installed server. URL-encode reserved characters in the DATABASE_URL password. The existing deployment uses generated credentials. First boot downloads several GB of images and model weights; internet access is also required for DuckDB's PostgreSQL extension. Persistent model volumes avoid repeating large downloads. Xet transfer is disabled in favor of standard HTTP downloads.

The API binds to `0.0.0.0:8000`. On the reference host: [LAN dashboard](http://192.168.100.10:8000) and [Tailscale dashboard](http://100.126.159.102:8000). Both addresses returned HTTP 200 during validation. PostgreSQL and Redis are not published to the host. Keep access on a trusted LAN/Tailscale network; deploy authentication, TLS and request limits at a reverse proxy before public exposure. No application login is implemented.

### Environment reference

| Variable | Default in `.env.example` | Meaning |
|---|---|---|
| `POSTGRES_USER` | `pulse` | Database role, used at first initialization |
| `POSTGRES_PASSWORD` | `change-me` | Replace before deploying |
| `POSTGRES_DB` | `pulse` | Database name |
| `DATABASE_URL` | `postgresql://pulse:change-me@postgres:5432/pulse` | Internal PostgreSQL connection URI |
| `REDIS_URL` | `redis://redis:6379/0` | Internal cache and telemetry URI |
| `GPU_BATCH_SIZE` | `64` | Worker claim/inference batch size |
| `SCRAPE_INTERVAL_SECONDS` | `90` | Target polling interval; long sweeps finish before the next starts |
| `EMBEDDING_MODEL` | `BAAI/bge-base-en-v1.5` | Must retain 768 dimensions unless schema/index changes |
| `SENTIMENT_MODEL` | `ProsusAI/finbert` | Expected positive/negative/neutral label mapping |
| `NER_MODEL` | `dslim/bert-base-NER` | Expected BERT-style entity labels |

Compose supplies `OMP_NUM_THREADS=4`, `HF_HOME=/cache/huggingface`, `HF_HUB_DISABLE_XET=1` to API/worker and `TOKENIZERS_PARALLELISM=false` to the worker. The API encoder is explicitly CPU-only and serialized by a lock to prevent duplicate model loads and concurrent inference memory spikes. Feed URLs and User-Agent live in `scrapers/config.py`.

### Operator commands

| Command | Action |
|---|---|
| `make up` | Build and start detached services |
| `make down` | Stop services; preserve volumes |
| `make restart` | Restart without rebuilding |
| `make logs` | Follow the last 100 log lines and new output |
| `make gpu` | Watch `nvidia-smi` every second |
| `make health` | Pretty-print `/health` |
| `make test` | Run pytest in a disposable Python 3.12 container |

Without Make, use `docker compose` directly. Rebuild after source changes. `/docs` provides interactive OpenAPI documentation.

## Data and inference lifecycle

`raw_articles` records feed metadata and `pending → processing → done/failed` state. URL hashes are unique external IDs. Workers use an atomic `UPDATE ... WHERE id IN (SELECT ... FOR UPDATE SKIP LOCKED) RETURNING ...` transaction, allowing multiple workers to claim disjoint batches. `claimed_at` tracks leases separately from scrape time. Claims older than ten minutes return to pending; failed batches retry up to five attempts, then remain failed for inspection.

`enriched_insights` references each article and stores probabilities, signed sentiment, entities, keywords, inference time and `vector(768)`. The cosine HNSW index uses `m=16` and `ef_construction=64`; entities have a JSONB GIN index. The cleanup merges interior WordPiece continuations, rejects leading/broken `##` fragments, spans inside words, tokens shorter than three characters, `Rev`/`Grad` fragments and scores below 0.75. Short legitimate names such as “AI” are intentionally excluded by that rule. Entities are deduplicated per article/label. Stored keywords are derived from cleaned entity names.

To normalize existing rows without changing vectors, sentiments or articles:

```bash
docker compose exec -T api python < sql/clean_entities.py
```

The script takes a table-level lock against concurrent insight writes, updates entities/keywords in one transaction and rolls back on failure. Schedule it during a quiet period for large databases. It is idempotent. The API also filters entity leaderboard noise before aggregation and sanitizes search entity tags.

## API reference

All time windows use scrape/ingestion time rather than original publication time. An initial archive feed can therefore contribute historical posts to today's ingestion charts. Examples below are abbreviated illustrative payloads; counts and metrics change continuously.

### Dashboard and health

```bash
curl -fsS http://localhost:8000/       # HTML interface
curl -fsS http://localhost:8000/health
```

```json
{
  "queue": {"pending": 0, "processing": 0, "done": 1228, "failed": 0},
  "gpu_worker": {"gpu_util_pct": 0, "vram_used_mb": 806.4, "vram_total_mb": 6144, "temp_c": 47, "docs_per_sec": 0},
  "scraper": {"inserted": 0, "sources_ok": 12, "sources_failed": 0},
  "stale": {"gpu_worker": false, "scraper": false},
  "timestamp": 1797254894.8
}
```

Telemetry hashes also include timestamps, batch latency and GPU power. Hardware status refreshes every five seconds. A stale heartbeat can coexist with an HTTP 200 response: inspect `stale` rather than treating health as a complete readiness guarantee.

### Semantic search

```bash
curl -fsS --get http://localhost:8000/search \
  --data-urlencode 'q=NVIDIA GPU inference' --data 'limit=12' --data 'sentiment=positive'
```

`q`: 1–1000 characters. `limit`: 1–100 (default 12). Optional `sentiment`: positive, negative or neutral. The CPU encoder prefixes queries with BGE's retrieval instruction. Results rank by cosine distance; similarity is a relevance score, not a probability.

```json
[{"id": 42, "title": "Example GPU infrastructure headline", "url": "https://example.com/article", "source": "nvidia_developer", "sentiment_label": "positive", "similarity": 0.81, "entities": [{"text": "NVIDIA", "label": "ORG", "score": 0.99}]}]
```

### Trends

```bash
curl -fsS 'http://localhost:8000/trends?hours=24'
```

`hours`: 1–720 (default 24). DuckDB attaches PostgreSQL read-only through its HTTPS-installed scanner extension. Source distributions use enriched rows; hourly ingestion counts include pending rows, with average sentiment over available insights. Momentum is mean sentiment in the recent half-window minus the preceding half-window; it is null when one half has no data.

```json
{"sources":[{"source":"lobsters","sentiment_label":"neutral","count":23}],"hourly":[{"hour":"2026-12-14 13:00:00+00","count":23,"sentiment":0.04}],"momentum":[{"source":"lobsters","shift":null}]}
```

### Entities

```bash
curl -fsS 'http://localhost:8000/entities?limit=20&hours=168'
```

`limit`: 1–100 (default 20); `hours`: 1–720 (default 24). Aggregates cleaned ORG/MISC names with article mention counts, signed mean sentiment, dominant label and latest headline. Leaderboard order is mention count, then name.

```json
[{"entity":"NVIDIA","mentions":31,"sentiment_score":0.12,"dominant_sentiment":"neutral","latest_headline":"Example infrastructure headline"}]
```

Invalid bounds and sentiment values return HTTP 422. External services and model loading can cause server errors; the UI displays retryable errors without losing the conversation. It aborts pending work on New chat. Conversation rendering uses DOM text nodes and restricts source links to HTTP(S). Chart.js is the only frontend CDN dependency; core conversation UI still works if charts cannot load. Keyboard Enter submits, Shift+Enter adds a line, Escape dismisses the drawer, and reduced-motion preferences disable animation.

## Verification

```bash
make test
docker compose ps
nvidia-smi
curl -fsS http://localhost:8000/health
curl -fsS 'http://localhost:8000/search?q=NVIDIA+GPU+inference'
curl -fsS 'http://localhost:8000/trends?hours=24'
curl -fsS 'http://localhost:8000/entities?limit=20'
```

Tests cover RSS/Atom normalization for replacement feeds, entity subwords/confidence/spans, API validation and endpoint rendering with isolated dependencies. Live acceptance additionally checks database rows, worker output, measured GPU behavior, all five container health checks and browser interactions. Mocked unit tests alone do not establish throughput or long-term reliability.

The replacement-feed acceptance run ingested and enriched **1,082 articles**: Hugging Face 937, NVIDIA Developer 100, Lobsters 23, Dev.to AI 12 and MarketWatch 10, with no failed/queued rows from those sources at that point. These are historical observations, not fixed dashboard counters.

## Operations and troubleshooting

- **GPU unavailable:** verify host `nvidia-smi`, NVIDIA Container Toolkit and the container passthrough command above. Keep the CUDA 12.4 / PyTorch 2.5.1 combination for this GPU; arbitrary newer binaries may omit Pascal support.
- **Slow first request or startup:** image/model downloads take time; follow `docker compose logs -f api gpu-worker`. Persistent caches are separate for CPU and GPU. Health heartbeats can be fresh while models are still loading.
- **OOM or high temperature:** lower GPU_BATCH_SIZE in `.env`, recreate the worker, inspect actual NVML VRAM and host memory, and check physical cooling. OOM retry halves batch size; temperature ≥83°C pauses inference. GPU utilization naturally drops when the queue empties.
- **Feed errors:** inspect scraper logs and `sources_failed`. HTTP errors receive bounded exponential retries with jitter and per-domain concurrency of one. Redis TTL entries are written after database commit. Do not assume every public endpoint is always reachable.
- **DuckDB extension/network errors:** allow HTTPS access to `extensions.duckdb.org` and database connectivity. The extension is installed at first trends use. Models require access to Hugging Face and its download hosts.
- **Failed or stuck articles:** inspect `error_message` and `retry_count` before resetting anything. Ten-minute stale claims recover automatically. After correcting a failure, reset only reviewed failed rows to pending with retry_count zero.
- **Database password changed only in .env:** initial role creation happens once. Update the PostgreSQL role password and connection URI together; changing an environment file does not alter an existing role.
- **Schema updates:** `sql/init.sql` runs only on a fresh volume. Apply reviewed migrations explicitly for existing databases; do not delete production volumes to reinitialize.
- **Disk growth:** articles, vectors, volumes and model caches persist. There is no automatic retention policy. Monitor disk usage and define a retention/archive policy before long-term operation.
- **No Make:** install GNU Make or run the Docker commands directly. No host Node.js build is needed for the interface.

### Backup and restore

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
# Restore into a prepared, empty database with pgvector installed:
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < backup.sql
```

Protect backups as you would the database. Test restoration in an isolated environment; a backup file alone is not evidence of recoverability. `docker compose down` preserves volumes. `docker compose down -v` permanently deletes database, Redis and model volumes and should not be used for routine upgrades.

UI/entity redesign validation: **19 pytest tests passed**, all five services were healthy, and the live queue contained 1,307 enriched articles with zero failures at verification. Automated Chromium checks passed for desktop and mobile landing states, white background, prompt submission, follow-up searches, sentiment filtering, both chart instances, entities, New chat and error rendering. The cleanup initially updated 485 insight rows; a repeat run after ingestion settled updated zero, and database checks found no remaining short/WordPiece/Rev/Grad fragments.
