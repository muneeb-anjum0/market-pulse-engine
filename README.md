# Market Pulse Engine

An older spare Razer gaming laptop was too capable to spend its retirement in a drawer gathering dust. This project gives it a second life as a dedicated 24/7 local intelligence and GPU compute server: an Intel Core i7-8750H, 16 GB DDR4 RAM and NVIDIA GeForce GTX 1060 with 6 GB VRAM, running Ubuntu 24.04 headless.

My primary Fedora workstation is the client. It reaches the Razer over the home LAN or Tailscale, while the laptop gathers 23 public feed sources, maintains a durable data pipeline, and runs three FP16 Transformer models locally. This is a zero-cloud-cost data engineering and inference node: no rented GPU, hosted database or paid inference endpoint. Electricity, hardware maintenance and internet access still have real costs.

The web experience tells that same story. A pure white landing page invites you to “Ask us anything.” Beneath it, live feed counts show what the retired laptop has gathered. Questions become a conversational thread with progressively revealed prose, descriptive links to original reporting, and subtle source and sentiment labels. There are no article grids or result tiles. The Live Sources & Trends drawer exposes the local hardware context, source directory, charts and entity rankings.

Conversation replies use retrieved summaries and deterministic statistics. Text is revealed word by word in the browser after the JSON search response arrives; this is presentation streaming, not model-generated token streaming. Follow-up queries search independently. The conversation stays in the current browser tab and resets with New chat. Financial sentiment describes the retrieved article language.

![Local intelligence interface on the retired Razer server](docs/interface.png)

## Capabilities

- Concurrent ingestion from 23 source groups covering Tech/AI, Markets, Pakistan, World/Middle East and international Sports.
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
    Fedora["Primary Fedora Workstation: browser client"]
    Bridge["Tailscale / LAN bridge"]
    Fedora <-->|"Port 8000"| Bridge
    subgraph Feeds["Public ingestion feeds"]
      F0["Hacker News"]
      F1["Hugging Face Blog"]
      F2["NVIDIA Developer Blog"]
      F3["TechCrunch"]
      F4["Ars Technica"]
      F5["The Verge"]
      F6["CNBC Tech & Markets"]
      F7["MarketWatch Top Stories"]
      F8["Lobsters"]
      F9["Dev.to AI"]
      F10["Dawn"]
      F11["Geo News"]
      F12["The Express Tribune"]
      F13["Pakistan Today"]
      F14["Al Jazeera English"]
      F15["BBC World"]
      F16["NPR World"]
      F17["New York Times World"]
      F18["Times of Israel"]
      F19["Middle East Eye"]
      F20["ESPN Top Headlines"]
      F21["BBC Sport"]
      F22["Dawn Sport"]
    end
    subgraph Razer["Razer Laptop Server: Ubuntu 24.04 Headless Node - Core i7-8750H / GTX 1060 6GB"]
      Scraper["Docker 1: scraper, async RSS/Atom"]
      PG[("Docker 2: postgres, PostgreSQL 17 + pgvector")]
      Redis[("Docker 3: redis, cache + telemetry")]
      Worker["Docker 4: gpu-worker, BGE / FinBERT / NER FP16"]
      API["Docker 5: api, FastAPI + CPU BGE + DuckDB"]
      Scraper -->|"Deduplicated articles"| PG
      Scraper <-->|"URL TTL cache"| Redis
      PG -->|"FOR UPDATE SKIP LOCKED"| Worker
      Worker -->|"Entities, sentiment, vectors"| PG
      Worker -->|"GPU, CPU, RAM and queue telemetry"| Redis
      PG <-->|"Vector search and read-only DuckDB scanner"| API
      Redis -->|"Cached health snapshots"| API
    end
    F0 -->|"300 seconds"| Scraper
    F1 -->|"300 seconds"| Scraper
    F2 -->|"300 seconds"| Scraper
    F3 -->|"300 seconds"| Scraper
    F4 -->|"300 seconds"| Scraper
    F5 -->|"300 seconds"| Scraper
    F6 -->|"300 seconds"| Scraper
    F7 -->|"300 seconds"| Scraper
    F8 -->|"300 seconds"| Scraper
    F9 -->|"300 seconds"| Scraper
    F10 -->|"300 seconds"| Scraper
    F11 -->|"300 seconds"| Scraper
    F12 -->|"300 seconds"| Scraper
    F13 -->|"300 seconds"| Scraper
    F14 -->|"300 seconds"| Scraper
    F15 -->|"300 seconds"| Scraper
    F16 -->|"300 seconds"| Scraper
    F17 -->|"300 seconds"| Scraper
    F18 -->|"300 seconds"| Scraper
    F19 -->|"300 seconds"| Scraper
    F20 -->|"300 seconds"| Scraper
    F21 -->|"300 seconds"| Scraper
    F22 -->|"300 seconds"| Scraper
    Bridge <-->|"Conversational UI and JSON API"| API
```

### Live feed directory

All 23 source groups are polled immediately at scraper startup and then on the shared `SCRAPE_INTERVAL_SECONDS=300` schedule. Hacker News and CNBC each contribute two endpoints, giving 25 HTTP endpoints in total. Per-domain concurrency is one. Each feed has a 60-second wall-clock deadline covering semaphore waits, HTTP retries, parsing and database work. Tasks fail independently, so blocked endpoints cannot prevent other feeds from committing or the cycle from completing. Polling runs immediately at startup and every 300 seconds from the cycle start thereafter. The user agent is `linux:market-pulse-engine:v1.0`.

| Category | Live source | Feed endpoints | Poll interval |
|---|---|---|---|
| Tech | Hacker News | [RSS 1](https://hnrss.org/newest?points=15), [RSS 2](https://hnrss.org/frontpage) | 300 seconds |
| Tech | Hugging Face Blog | [RSS 1](https://huggingface.co/blog/feed.xml) | 300 seconds |
| Tech | NVIDIA Developer Blog | [RSS 1](https://developer.nvidia.com/blog/feed/) | 300 seconds |
| Tech | TechCrunch | [RSS 1](https://techcrunch.com/feed/) | 300 seconds |
| Tech | Ars Technica | [RSS 1](https://feeds.arstechnica.com/arstechnica/technology-lab) | 300 seconds |
| Tech | The Verge | [RSS 1](https://www.theverge.com/rss/index.xml) | 300 seconds |
| Markets | CNBC Tech & Markets | [RSS 1](https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910), [RSS 2](https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664) | 300 seconds |
| Markets | MarketWatch Top Stories | [RSS 1](https://feeds.content.dowjones.io/public/rss/mw_topstories) | 300 seconds |
| Tech | Lobsters | [RSS 1](https://lobste.rs/rss) | 300 seconds |
| Tech | Dev.to AI | [RSS 1](https://dev.to/feed/tag/ai) | 300 seconds |
| Pakistan | Dawn | [RSS 1](https://www.dawn.com/feeds/home) | 300 seconds |
| Pakistan | Geo News | [RSS 1](https://www.geo.tv/rss/1/1) | 300 seconds |
| Pakistan | The Express Tribune | [RSS 1](https://tribune.com.pk/feed/home) | 300 seconds |
| Pakistan | Pakistan Today | [RSS 1](https://www.pakistantoday.com.pk/feed/) | 300 seconds |
| World/Middle East | Al Jazeera English | [RSS 1](https://www.aljazeera.com/xml/rss/all.xml) | 300 seconds |
| World/Middle East | BBC World | [RSS 1](https://feeds.bbci.co.uk/news/world/rss.xml) | 300 seconds |
| World/Middle East | NPR World | [RSS 1](https://feeds.npr.org/1004/rss.xml) | 300 seconds |
| World/Middle East | New York Times World | [RSS 1](https://rss.nytimes.com/services/xml/rss/nyt/World.xml) | 300 seconds |
| World/Middle East | Times of Israel | [RSS 1](https://www.timesofisrael.com/feed/) | 300 seconds |
| World/Middle East | Middle East Eye | [RSS 1](https://www.middleeasteye.net/rss) | 300 seconds |
| Sports | ESPN Top Headlines | [RSS 1](https://www.espn.com/espn/rss/news) | 300 seconds |
| Sports | BBC Sport | [RSS 1](https://feeds.bbci.co.uk/sport/rss.xml) | 300 seconds |
| Sports | Dawn Sport | [RSS 1](https://www.dawn.com/feeds/sport) | 300 seconds |

The shared registry is `shared/feeds.py`. `GET /sources` returns configured feed URLs, polling interval, total gathered articles, enriched articles and last ingestion timestamp for each group. The landing directory and drawer refresh these counts every 30 seconds. Counts are cumulative, not a promise that each endpoint responded on the last sweep; scraper telemetry separately reports successful and failed endpoint requests.


PostgreSQL is authoritative. Redis holds disposable deduplication keys and telemetry; cache eviction cannot create duplicate database rows. `/health` reads cached queue counts and GPU/scraper metrics without querying PostgreSQL per request. Queue counts are sampled by the worker every five seconds; health marks worker telemetry stale after three minutes and scraper telemetry stale after at least ten minutes. Container checks verify process responsiveness/heartbeats, not external feed availability or complete model readiness.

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
| Three FP16 BERT-family weight sets | 0.6 to 0.7 GiB |
| Context, workspaces and allocator reserve | workload-dependent |
| Activations | depend on batch size and sequence lengths |
| PyTorch allocator cap | 4.8 GiB (80% of 6 GiB) |
| Total VRAM acceptance ceiling | 5.2 GiB target, including non-PyTorch overhead |

The allocator cap leaves additional room for CUDA overhead, but is not a hard device-wide VRAM limit. NVML reports actual memory. Default batch size is 64; OOM halves future batch size and clears unused cache. Text is bounded to 8,000 characters for embedding/sentiment and 2,000 characters for NER; sentiment tokenization truncates at 256 tokens. GPU inference pauses at **83°C** until temperature falls. NVIDIA reports a **1670 MHz maximum graphics/SM clock** and **4004 MHz maximum memory clock** on this host. The application does not change GPU clocks, power limits or fan policy; these are hardware-reported ceilings, not software-enforced thermal settings.

A short 64-article replay measured ~80.4% mean utilization across active 200 ms samples (100% peak), ~1007 MiB maximum sampled VRAM and 54°C maximum temperature. Rolling active-batch throughput reached ~32 documents/sec. Idle utilization and throughput return to zero. These observations are not a sustained thermal certification or a guarantee of 80 to 90% utilization for every feed mix. Warm end-to-end searches measured ~33 ms after a ~75 ms first sample; cold model loading takes longer.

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
│   ├── entities.py            # Entity normalization used by API, worker and cleanup
│   └── feeds.py               # Single live-feed registry for scraper and API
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
│   ├── narrative.py           # Clean, bounded, source-grounded summary snippets
│   ├── suggestions.py         # Current headline and trending-entity prompts
│   └── static/index.html      # Responsive interface; no Node build step
└── tests/
    ├── requirements.txt
    ├── test_parsers.py
    ├── test_scraper_isolation.py
    ├── test_narrative.py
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
| `SCRAPE_INTERVAL_SECONDS` | `300` | Target polling interval; long sweeps finish before the next starts |
| `EMBEDDING_MODEL` | `BAAI/bge-base-en-v1.5` | Must retain 768 dimensions unless schema/index changes |
| `SENTIMENT_MODEL` | `ProsusAI/finbert` | Expected positive/negative/neutral label mapping |
| `NER_MODEL` | `dslim/bert-base-NER` | Expected BERT-style entity labels |

Compose supplies `OMP_NUM_THREADS=4`, `HF_HOME=/cache/huggingface`, `HF_HUB_DISABLE_XET=1` to API/worker and `TOKENIZERS_PARALLELISM=false` to the worker. The API encoder is explicitly CPU-only and serialized by a lock to prevent duplicate model loads and concurrent inference memory spikes. Feed URLs and names live in `shared/feeds.py`; polling configuration and User-Agent live in `scrapers/config.py`.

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

`enriched_insights` references each article and stores probabilities, signed sentiment, entities, keywords, inference time and `vector(768)`. The cosine HNSW index uses `m=16` and `ef_construction=64`; entities have a JSONB GIN index. The cleanup merges interior WordPiece continuations, rejects leading/broken `##` fragments, spans inside words, tokens shorter than three characters, `Rev`/`Grad` fragments and generic names such as Face, Windows, English, API, GPU and DIA and scores below 0.75. Short legitimate names such as “AI” are intentionally excluded by that rule. Entities are deduplicated per article/label. Stored keywords are derived from cleaned entity names.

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

Telemetry hashes include numeric epoch timestamps, batch latency, GPU power, host CPU utilization and host RAM use. The scraper additionally records `last_refreshed_at`, an ISO 8601 UTC timestamp with microseconds and a `Z` suffix, immediately after all feed tasks have finished or timed out. `/health` exposes it both at the top level and in `scraper`; the UI displays its HH:MM:SS portion in UTC. A completed cycle can include failed feeds, reported by `sources_failed`. Hardware status refreshes every five seconds. A stale heartbeat can coexist with an HTTP 200 response: inspect `stale` rather than treating health as a complete readiness guarantee.

### Semantic search

```bash
curl -fsS --get http://localhost:8000/search \
  --data-urlencode 'q=NVIDIA GPU inference' --data 'limit=12' --data 'sentiment=positive'
```

`q`: 1 to 1000 characters. `limit`: 1 to 100 (default 12). Optional `sentiment`: positive, negative or neutral. The CPU encoder prefixes queries with BGE's retrieval instruction. Results rank by cosine distance; similarity is a relevance score, not a probability.

```json
[{"id": 42, "title": "Example GPU infrastructure headline", "url": "https://example.com/article", "source": "nvidia_developer", "sentiment_label": "positive", "similarity": 0.81, "summary": "Source reporting on local GPU infrastructure and inference.", "entities": [{"text": "NVIDIA", "label": "ORG", "score": 0.99}]}]
```

### Live sources

```bash
curl -fsS http://localhost:8000/sources
```

```json
{"poll_interval_seconds":300,"sources":[{"id":"lobsters","name":"Lobsters","short_name":"Lobsters","urls":["https://lobste.rs/rss"],"articles":23,"enriched":23,"last_ingested_at":"2026-12-14T13:00:00Z"}]}
```

The actual response contains all 23 configured sources, including groups with zero rows. Source counts query PostgreSQL independently of Redis health metrics. Search results include a `summary` of up to 240 characters, cleaned from feed text, with the headline as fallback. Snippets remove markup, normalize whitespace and normalize prohibited dash punctuation. They do not invent claims or fetch full article pages. Descriptive headline links open the original article in a new tab with `noopener noreferrer`.

### Current prompt suggestions

```bash
curl -fsS http://localhost:8000/suggestions
```

Returns `suggestions` (up to nine objects) and `generated_at` (epoch seconds). Prompt objects contain `text`, `category` and either an `article_id`/`source` or an `entity`. Candidates come from enriched headlines published in the last seven days and cleaned ORG/MISC entities in those articles. Selection balances active Tech, Markets, Pakistan, World/Middle East and Sports categories before filling the remaining slots. A recent row budget per source prevents a large archive feed from dominating.

The landing page shows up to three prompts at once. Reshuffle fades them out, advances through the current nine-prompt pool, then fetches a fresh randomized batch when exhausted. No hardcoded news prompts are used. A new or quiet database may return fewer than nine prompts; the UI explains when fresh prompts are not yet available.

### Compact local telemetry and analytics

The header reads `Razer GTX 1060` without a status dot. Hover or keyboard focus reveals a minimal telemetry popover: GPU temperature/utilization/VRAM/power, Core i7-8750H CPU utilization, host RAM use, enriched/pending counts and inference throughput. The worker reads host `/proc/stat` and `/proc/meminfo` through a read-only `/proc:/host/proc` mount; CPU utilization is calculated from successive counter deltas. The first CPU sample is zero until a second reading exists. GPU readings use NVML. No privileged clock or power changes are made.

The drawer has compact Gathered/Enriched badges, a scrollable source grid with All, Tech/AI, Pakistan, World and Sports filters, two 180px charts, and the top eight cleaned entities. Tech/AI includes market sources; World includes Middle East coverage. Charts sit side by side on desktop and stack on narrow screens. Charts use a 24-hour window, while source totals remain cumulative.

### Trends

```bash
curl -fsS 'http://localhost:8000/trends?hours=24'
```

`hours`: 1 to 720 (default 24). DuckDB attaches PostgreSQL read-only through its HTTPS-installed scanner extension. Source distributions use enriched rows; hourly ingestion counts include pending rows, with average sentiment over available insights. Momentum is mean sentiment in the recent half-window minus the preceding half-window; it is null when one half has no data.

```json
{"sources":[{"source":"lobsters","sentiment_label":"neutral","count":23}],"hourly":[{"hour":"2026-12-14 13:00:00+00","count":23,"sentiment":0.04}],"momentum":[{"source":"lobsters","shift":null}]}
```

### Entities

```bash
curl -fsS 'http://localhost:8000/entities?limit=20&hours=168'
```

`limit`: 1 to 100 (default 20); `hours`: 1 to 720 (default 24). Aggregates cleaned ORG/MISC names with article mention counts, signed mean sentiment, dominant label and latest headline. Leaderboard order is mention count, then name.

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

Latest validation: **44 pytest tests passed**. Automated Chromium checks verified three live suggestion chips, Reshuffle pagination/refetch, UTC refresh labels, all nine telemetry fields, 23 source pills, category filtering, both compact charts, top-eight entities, conversational search, New chat and mobile layout. The drawer source directory remains visible during a conversation. The README diagram also parsed successfully with Mermaid 10.9.3.

Entity cleanup removed the newly excluded generic names from existing data. The worker, search responses and entity leaderboard apply the same noise exclusions. Container health checks passed for all five services.

### Regional rollout verification

The first completed regional cycle ingested and enriched 341 new articles: Pakistan 104 (Dawn, Geo News and Express Tribune), World/Middle East 108 (BBC World, NPR World, New York Times World and Middle East Eye), and Sports 129 (ESPN, BBC Sport and Dawn Sport). Live semantic searches returned original articles from each of these categories and from the existing Tech sources. No inference rows failed during that pass.

Three supplied endpoints were unavailable from this host: Pakistan Today redirected to a 404, Al Jazeera returned 403, and Times of Israel returned 403. Their configured URLs remain in the directory and are retried on later cycles. The cycle completed with 22 successful HTTP endpoints and three failures; public-feed availability is independent of container health.

FinBERT remains a finance-trained sentiment model. Political and sports labels are model outputs rather than editorial judgments or verified facts. Source links and topic context remain visible in each conversational reply.

Two consecutive completed cycles were observed at `2026-12-14T16:21:17.744909Z` and `2026-12-14T16:26:17.522165Z`, a completion gap of **299.777256 seconds**. Cycle starts are scheduled 300 seconds apart; completion gaps can vary slightly with fetch duration. These UTC values were read from Redis, not generated by the browser clock.
