# Market Pulse Engine

An older spare Razer gaming laptop was too capable to spend its retirement in a drawer gathering dust. This project gives it a second life as a dedicated 24/7 local intelligence and GPU compute server: an Intel Core i7-8750H, 16 GB DDR4 RAM and NVIDIA GeForce GTX 1060 with 6 GB VRAM, running Ubuntu 24.04 headless.

My primary Fedora workstation is the client. It reaches the Razer over the home LAN or Tailscale, while the laptop gathers 25 public feed sources, maintains a durable data pipeline, and runs three FP16 enrichment models and optional NF4 Qwen locally. This is a zero-cloud-cost data engineering and inference node: no rented GPU, hosted database or paid inference endpoint. Electricity, hardware maintenance and internet access still have real costs.

The web experience tells that same story. A Razer Daylight Emerald landing page, with an alabaster canvas and subtle emerald mist, invites you to “Ask us anything.” Beneath it, live feed counts show what the retired laptop has gathered. Questions become a conversational thread with progressively revealed prose, descriptive links to original reporting, and subtle source and sentiment labels. There are no article grids or result tiles. The Live Sources & Trends drawer exposes the local hardware context, source directory, charts and entity rankings.

Instant Brief combines hybrid retrieval, cross-encoder relevance scores and deterministic perspective summaries. AI Synthesis optionally runs local Qwen on the GTX 1060 and streams citation-checked sentences through the API. Instant text uses a browser reveal animation; AI text is delivered over server-sent events after each sentence passes checks. Follow-up queries search independently. The conversation stays in the current browser tab and resets with New chat. Financial sentiment describes the retrieved article language.

![Local intelligence interface on the retired Razer server](docs/interface.png)

[View an actual streamed AI Synthesis response](docs/ai-synthesis.png)

## Capabilities

- Concurrent ingestion from 25 source groups covering Tech/AI, Markets, Pakistan, World/Middle East and international Sports.
- URL normalization, 14-day Redis deduplication and PostgreSQL uniqueness as the durable safeguard.
- Distributed, atomic worker claims with retries, stale-claim recovery and CPU preparation overlapping GPU inference.
- Hybrid retrieval from 30 pgvector cosine candidates and 30 full-text BM25 candidates, RRF fusion, then cross-encoder reranking of the top 12 to return at most 10 results. A common minimum relevance gate runs before sentiment selection and the final result limit.
- Two modes: Instant Brief with framing contrast, or source-grounded local Qwen synthesis with a clear Instant Brief fallback.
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
      F13["The News International"]
      F14["Business Recorder"]
      F15["Al Jazeera English"]
      F16["BBC World"]
      F17["NPR World"]
      F18["New York Times World"]
      F19["The Jerusalem Post"]
      F20["Middle East Monitor"]
      F21["Middle East Eye"]
      F22["ESPN Top Headlines"]
      F23["BBC Sport"]
      F24["Dawn Sport"]
    end
    subgraph Razer["Razer Laptop Server: Ubuntu 24.04 Headless Node - Core i7-8750H / GTX 1060 6GB"]
      Scraper["Docker 1: scraper, async RSS/Atom"]
      PG[("Docker 2: postgres, pgvector + FTS GIN")]
      Redis[("Docker 3: redis, deduplication + telemetry")]
      Worker["Docker 4: gpu-worker, BGE / FinBERT / NER FP16"]
      Qwen["Private synthesis service: Qwen 2.5 3B NF4"]
      API["Docker 5: api, CPU BGE + DuckDB"]
      RRF["30 vector + 30 BM25: RRF k=60"]
      Rerank["GPU FP16 BGE reranker: top 12 to top 10"]
      Radar["12-hour story clusters: cosine at least 0.80"]
      Scraper -->|"Articles"| PG
      Scraper <-->|"URL TTL cache"| Redis
      PG -->|"SKIP LOCKED batches"| Worker
      Worker -->|"Sentiment, entities and vectors"| PG
      Worker -->|"GPU, CPU, RAM and queue"| Redis
      PG --> RRF --> Rerank --> API
      PG --> Radar --> API
      PG <-->|"Read-only DuckDB analytics"| API
      Redis -->|"Health"| API
      API -->|"Relevance-filtered passages and agreement evidence"| Qwen
      Worker <-->|"Shared CUDA admission lock"| Qwen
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
    F23 -->|"300 seconds"| Scraper
    F24 -->|"300 seconds"| Scraper
    Bridge <-->|"Instant Brief or AI Synthesis"| API
```

### Live feed directory

All 25 source groups are polled immediately at scraper startup and then on the shared `SCRAPE_INTERVAL_SECONDS=300` schedule. Hacker News and CNBC each contribute two endpoints, giving 27 HTTP endpoints in total. Per-domain concurrency is one. Each feed has a 60-second wall-clock deadline covering semaphore waits, HTTP retries, parsing and database work. Tasks fail independently, so blocked endpoints cannot prevent other feeds from committing or the cycle from completing. Polling runs immediately at startup and every 300 seconds from the cycle start thereafter. The default user agent is `linux:market-pulse-engine:v1.0`. Al Jazeera uses browser-standard User-Agent, Accept and Accept-Language headers; intermittent network failures still receive bounded retries.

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
| Pakistan | The News International | [RSS 1](https://www.thenews.com.pk/rss/1/1) | 300 seconds |
| Pakistan | Business Recorder | [RSS 1](https://www.brecorder.com/feeds/latest-news) | 300 seconds |
| World/Middle East | Al Jazeera English | [RSS 1](https://www.aljazeera.com/xml/rss/all.xml) | 300 seconds |
| World/Middle East | BBC World | [RSS 1](https://feeds.bbci.co.uk/news/world/rss.xml) | 300 seconds |
| World/Middle East | NPR World | [RSS 1](https://feeds.npr.org/1004/rss.xml) | 300 seconds |
| World/Middle East | New York Times World | [RSS 1](https://rss.nytimes.com/services/xml/rss/nyt/World.xml) | 300 seconds |
| World/Middle East | The Jerusalem Post | [RSS 1](https://www.jpost.com/rss/rssfeedsfrontpage.aspx) | 300 seconds |
| World/Middle East | Middle East Monitor | [RSS 1](https://www.middleeastmonitor.com/feed/) | 300 seconds |
| World/Middle East | Middle East Eye | [RSS 1](https://www.middleeasteye.net/rss) | 300 seconds |
| Sports | ESPN Top Headlines | [RSS 1](https://www.espn.com/espn/rss/news) | 300 seconds |
| Sports | BBC Sport | [RSS 1](https://feeds.bbci.co.uk/sport/rss.xml) | 300 seconds |
| Sports | Dawn Sport | [RSS 1](https://www.dawn.com/feeds/sport) | 300 seconds |

The shared registry is `shared/feeds.py`. `GET /sources` returns configured feed URLs, polling interval, total gathered articles, enriched articles and last ingestion timestamp for each group. The landing directory and drawer refresh counts when a completed scrape timestamp changes or when the source refresh button is clicked. Source badges are non-clickable spans, not navigation links. Counts are cumulative, not a promise that each endpoint responded on the last sweep; scraper telemetry separately reports successful and failed endpoint requests.


PostgreSQL is authoritative. Redis holds disposable deduplication keys and telemetry; cache eviction cannot create duplicate database rows. `/health` reads cached queue counts and GPU/scraper metrics without querying PostgreSQL per request. Queue counts are sampled by the worker every five seconds; health marks worker telemetry stale after three minutes and scraper telemetry stale after at least ten minutes. Container checks verify process responsiveness/heartbeats, not external feed availability or complete model readiness.

## Hardware and thermal engineering

Reference host: Ubuntu 24.04.5 LTS, Intel i7-8750H (6 cores / 12 threads), 16 GB DDR4, GTX 1060 6 GB, driver 580, NVIDIA Container Toolkit. The driver advertises CUDA 13 compatibility; the worker deliberately uses the CUDA **12.4** runtime with PyTorch **2.5.1** for this Pascal GPU. API and scraper use Python 3.12; the requested PyTorch worker base supplies Python 3.11.

| Model | Purpose | Runtime |
|---|---|---|
| `BAAI/bge-base-en-v1.5` | Normalized 768-dimensional embeddings | GPU FP16; separate CPU copy for queries |
| `ProsusAI/finbert` | Positive / negative / neutral probabilities | GPU FP16 |
| `dslim/bert-base-NER` | ORG, MISC, PER and LOC entities | GPU FP16, simple aggregation, score ≥ 0.75 |
| `BAAI/bge-reranker-base` | Cross-attention relevance over 12 pairs | GPU FP16; CPU dynamic INT8 fallback |
| `Qwen/Qwen2.5-3B-Instruct` | Optional cited executive answer | GPU NF4, FP16 unquantized weights, FP32 quantized compute |

The three enrichment models are concurrently resident on `cuda:0`. Forward passes execute sequentially under `torch.inference_mode()` and FP16 autocast to constrain peak memory; they are not launched simultaneously on separate CUDA streams. A background thread claims and pre-tokenizes the next sentiment batch while the current batch runs. BGE and NER manage their own tokenizer paths. Pascal has no Tensor Cores, so FP16 reduces storage but does not imply modern-GPU throughput.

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
│   ├── evidence.py            # Event relevance, publisher agreement and deduplication
│   ├── feeds.py               # Single live-feed registry for scraper and API
│   └── search_schema.py       # Idempotent full-text schema migration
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
│   ├── enrich.py              # Model loading, prefetching and transactional enrichment
│   ├── runtime.py             # Shared GPU admission lock
│   ├── synthesis.py           # Private NF4 Qwen service
│   ├── prompting.py           # Consensus overview and attributed detail prompt
│   ├── answer.py              # Evidence-bound sections and unique source directory
│   ├── reranking.py           # Private FP16 CUDA cross-encoder
│   └── grounding.py           # Retrieved citation resolution and URL binding
├── api/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── inference-requirements.txt # Model-loading helpers in a separate cached layer
│   ├── db.py                  # Bounded PostgreSQL connection pool
│   ├── analytics.py           # DuckDB trends and filtered entity aggregation
│   ├── main.py                # FastAPI routes and CPU semantic encoder
│   ├── narrative.py           # Clean, bounded, source-grounded summary snippets
│   ├── retrieval.py           # BM25, RRF, GPU scoring and CPU fallback
│   ├── briefing.py            # Perspective splits and media framing contrast
│   ├── storylines.py          # Multi-source 12-hour cosine story clusters
│   ├── synthesis.py           # Single-use tickets and private SSE proxy
│   └── static/index.html      # Responsive interface; no Node build step
└── tests/
    ├── requirements.txt
    ├── test_parsers.py
    ├── test_scraper_isolation.py
    ├── test_narrative.py
    ├── test_entities.py
    ├── test_consensus.py       # Relevance, agreement, conflicting counts and source links
    ├── test_hybrid.py
    ├── test_reranker_latency.py # Optional live CUDA benchmark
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
# Set SYNTHESIS_TOKEN to a separate random secret (openssl rand -hex 32).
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
| `RERANKER_MODEL` | `BAAI/bge-reranker-base` | Cross-encoder scorer, GPU with CPU fallback |
| `SEARCH_MIN_RERANK_SCORE` | `0.0` | Minimum cross-encoder logit, shared by all perspectives |
| `SEARCH_MIN_SIMILARITY` | `0.35` | Minimum cosine similarity, shared by all perspectives |
| `LLM_MODEL` | `Qwen/Qwen2.5-3B-Instruct` | Optional NF4 model in the GPU worker |
| `WORKER_URL` | `http://gpu-worker:8001` | Private synthesis service |
| `SYNTHESIS_TOKEN` | `change-me` | Replace with a random secret shared by API and worker |

Compose supplies `OMP_NUM_THREADS=4`, `HF_HOME=/cache/huggingface`, `HF_HUB_DISABLE_XET=1` to API/worker and `TOKENIZERS_PARALLELISM=false` to the worker. The query encoder stays on CPU. Reranking normally runs FP16 in gpu-worker, sharing its CUDA lock with enrichment and Qwen. A busy or warming worker uses the serialized, dynamically quantized CPU fallback. The worker mounts the API model cache read-only for reranker weights. Feed URLs and names live in `shared/feeds.py`; polling configuration and User-Agent live in `scrapers/config.py`.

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

Trends and entity windows use scrape/ingestion time. Story radar uses publication time with scrape-time fallback. Unrestricted search spans the full retained index. An archive feed can therefore contribute older posts to today's ingestion charts, while the radar excludes publication dates outside its 12-hour window. Examples below are abbreviated illustrative payloads; counts and metrics change continuously.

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

### Hybrid search and response modes

```bash
curl -fsS --get http://localhost:8000/search \
  --data-urlencode 'q=NVIDIA GPU inference' --data 'limit=10' --data 'sentiment=positive'
```

`q`: 1 to 1000 characters. `limit`: 1 to 10 (default 10). `sentiment`: positive, negative or neutral. `mode`: `instant` (default) or `ai_brief`.

The v2 response is an object rather than the earlier bare result array:

```json
{"articles":[{"id":42,"title":"GPU infrastructure reporting","url":"https://example.com/story","source":"nvidia_developer","summary":"A source-grounded snippet.","sentiment_label":"positive","similarity":0.81,"rrf_score":0.03,"rerank_score":2.4,"entities":[]}],"briefing":{"sentiments":{"positive":1,"neutral":0,"negative":0},"source_count":1,"framing_contrast":null},"mode_requested":"instant","mode_used":"instant","status_note":null,"timings":{"retrieval_ms":61.2,"rerank_ms":144.12,"total_ms":205.32,"rerank_cached":false,"candidate_count":12,"rerank_backend":"gpu","rerank_inference_ms":140.0},"stream_url":null}
```

Similarity, RRF score and reranker logits are distinct signals, not interchangeable probabilities. The shared worker scores the top 12 fused pairs using `BAAI/bge-reranker-base`, FP16 weights, `torch.inference_mode()` and an 80-token bound. GPU jobs never overlap with enrichment or synthesis. When CUDA is busy, warming or lacks headroom, the API uses its CPU fallback with dynamic INT8 embeddings/linear layers, FP32 operations elsewhere, four threads and a 192-token bound. CPU fallback uses the same 12 candidates but different truncation/precision, so exact logits can differ. Pair-score caching and a persistent internal HTTP connection reduce repeat work. No ranking stage is skipped. First model loading is outside the warm inference budget. `/health.retrieval.ready` reports CPU fallback readiness.

The lexical path uses `websearch_to_tsquery('english', q)` for query matching and an actual BM25 formula with k1=1.2, b=0.75. Term frequency is counted from `tsvector` positions, document frequency uses GIN-backed term matches, and length normalization uses stored `search_length`. PostgreSQL's built-in `ts_rank` is not mislabeled as BM25. Both candidate paths return at most 30 rows. RRF adds `1/(60+rank)` for each list, and the top 12 fused candidates go through cross-attention reranking before the final 10 are selected (the same requested limit in both modes).

The older CPU-only 25-pair implementation measured about 919 to 994 ms for uncached reranking. GPU scoring now avoids that CPU bottleneck. Actual hardware measurements for this revision are recorded in the verification section below. The 150 ms goal applies to warm-model, uncached GPU scoring, not cold loading, busy-GPU CPU fallback or the entire retrieval and generation request. Inspect response timings and cache state rather than treating a cached result as an uncached benchmark.

Media Framing Contrast is an animated SVG ring with exact positive, neutral and negative proportions over the retrieved articles. Hover an arc for its count and percentage. Its center shows the dominant tone percentage, while adjacent outlet labels show each outlet's article counts by sentiment. Repeated articles from one outlet count separately, so this is not equal outlet weighting. The widget describes FinBERT language scores, not editorial bias, factual accuracy or proof that all results describe the same event. An outlet can appear under multiple tones.

### Local AI Synthesis

```bash
curl -fsS --get http://localhost:8000/search \
  --data-urlencode 'q=What is developing around GPU infrastructure?' --data 'mode=ai_brief'
# When mode_used is ai_brief, fetch the returned stream_url once:
curl -N 'http://localhost:8000/synthesize?ticket=THE_RETURNED_TICKET'
```

`Qwen/Qwen2.5-3B-Instruct` is lazily downloaded and quantized to NF4 using bitsandbytes 0.45.4 and Accelerate. It uses FP16 non-quantized weights and FP32 4-bit compute for Pascal compatibility. The bitsandbytes [0.45.4 compatibility documentation](https://huggingface.co/docs/bitsandbytes/v0.45.4/installation) covers the older GPU support used here. Canonical model downloads are several GB and persist in the worker model volume. `/health.synthesis` exposes cold, downloading, loading, ready, deferred or error state.

The private worker service listens only inside the Compose network on port 8001. API calls require `SYNTHESIS_TOKEN`; no worker port is published. A successful AI search creates an unguessable, single-use 90-second ticket for all returned snippets, up to ten in either mode. At most 16 tickets exist at once. The public SSE proxy does not accept arbitrary client-supplied article context.

Enrichment, GPU model placement and generation share an in-process CUDA lock. Keep one gpu-worker replica per physical GPU; this lock does not coordinate separate containers. Downloads occur outside that lock. An active batch, cold model, unavailable worker, changed admission state or inadequate VRAM yields Instant Brief with an explicit status note. Loading checks estimated headroom and measured device use; generation reserves additional headroom. The existing 4.8 GiB PyTorch allocator cap stays in place beneath the 5.2 GiB total VRAM target. Both CPU and GPU memory remain inside the original service limits.

Both response modes call the same Hybrid RRF and cross-encoder pipeline with the same query, sentiment and requested limit (ten by default). Canonical URL/article deduplication applies equally. Candidate SQL is independent of sentiment. After reranking, both modes require the configured minimum cosine similarity and rerank score, then apply the selected sentiment, then the requested limit. A perspective with no relevant articles returns an empty list rather than filling with lower-ranked off-topic stories. Timings expose candidate, eligible and perspective counts plus the effective cutoffs. These thresholds are tunable retrieval heuristics, not calibrated probabilities. Search filtering does not edit or seed article rows. There is no AI-only score cutoff, event-word filter or eight-article cap. The response and synthesis ticket retain the same ordered article IDs and URLs. Passage identifiers run from `[S1]` through `[S10]`.

AI Synthesis now has three ordered sections:

1. **Overview:** A direct narrative of corroborated excerpt claims, rather than an outlet-by-outlet comparison.
2. **Additional reported details:** Up to three relevant distinct details, explicitly attributed to their reporting source. Conflicting numbers stay attributed rather than being merged into a fabricated consensus.
3. **Sources:** Every unique retained article appears once, as its exact headline link plus one outlet/sentiment pill. Inline source references resolve to clickable outlet-name links without repeated sentiment badges. Raw passage markers are never displayed.

Before prompting Qwen, the worker compares individual titles and excerpt sentences across distinct publishers. An agreement packet requires at least 75 percent content-word coverage and matching numeric sets. Named locations extracted by the existing NER pipeline must also be supported by each matching passage when available. Dawn/Dawn Sport and BBC World/BBC Sport count as their respective parent publisher. This is conservative agreement between retrieved excerpts, not independent verification of the underlying event or a formal entailment test. Different location names, paraphrases and incomplete snippets can still limit reliability; consult the original reporting.

The prompt asks Qwen for a substantive, unified Overview across all retained reporting, covering the event, participants, location, timeline, supported figures and significance. Agreement packets are optional hints, not an exhaustive fact whitelist. Empty lexical hints cannot veto a valid multi-source narrative or produce a canned no-consensus disclaimer. Conflicting numbers stay attributed, and the model must not claim universal confirmation merely because outlets cover the same topic. Generated prose is not independently fact-checked.

Post-processing resolves numeric, named and paraphrased citations to retrieved database URLs. An outlet name immediately before its citation becomes the clickable caption once, avoiding repeated names. Sentence-level checks use the complete retrieved text to omit unsupported numeric values and substantial invented additions; they do not require a lexical consensus packet and are not a formal entailment guarantee. If a paragraph omits citations, its best matching retrieved passages supply the links. If an otherwise nonempty answer omits a usable Overview, a source-excerpt paragraph preserves actual retrieved facts. Additional details are included only when the model proposes a source with genuinely novel headline terms; their wording remains extractive to preserve numeric roles. The Sources directory retains all retrieved articles, even when several articles support the same fact.

Qwen uses non-thinking deterministic decoding, repetition penalty 1.08, at most 420 new tokens, a 4,096-token input budget and a 120-second runtime guard. The service preserves CUDA admission, VRAM and thermal checks. Model output is formatted before prose is released. Unknown source IDs, refusals, empty answers and runtime failures retain an explicit Instant Brief fallback.

SSE events are `status`, `section`, `sentence`, `done` or `fallback`. The final event includes the verified deduplicated `sources` directory and the agreement evidence. Paragraphs contain structured citation segments that the browser renders as verified HTTP(S) outlet links; the browser displays the Sources directory once at the end, with DOM-created HTTP(S) links and exactly one colored outlet/sentiment tag per article. Cancellation retains the GPU lock until bounded generation finishes.

### Live sources

```bash
curl -fsS http://localhost:8000/sources
```

```json
{"poll_interval_seconds":300,"sources":[{"id":"lobsters","name":"Lobsters","short_name":"Lobsters","urls":["https://lobste.rs/rss"],"articles":23,"enriched":23,"last_ingested_at":"2026-12-14T13:00:00Z"}]}
```

The actual response contains all 25 configured sources, including groups with zero rows. Source counts query PostgreSQL independently of Redis health metrics. Search results include a `summary` of up to 240 characters, cleaned from feed text, with the headline as fallback. Snippets remove markup, normalize whitespace and normalize prohibited dash punctuation. They do not invent claims or fetch full article pages. Descriptive headline links open the original article in a new tab with `noopener noreferrer`.

### Breaking story radar

```bash
curl -fsS http://localhost:8000/suggestions
```

Returns up to **12 ranked multi-source storyline prompts**, not individual random headlines. Each prompt includes `text`, `source_count`, `category`, `dominant_sentiment`, supporting `article_ids`, source IDs and latest publication time. PostgreSQL compares embeddings within the last 12 hours using cosine similarity >=0.80 across distinct sources. BBC and Dawn category feeds are counted as their parent publisher when calculating outlet diversity.

A bounded recent corpus of 1,200 articles is compared in PostgreSQL. Anchor-centered clusters require every peer to match its anchor; this does not assert that every peer pair exceeds the threshold. Ranked clusters favor more sources and recency, then suppress near-duplicate prompts. Prompt titles and overlapping memberships are deduplicated before selection, so two anchors cannot surface the same headline twice. The 60-second cache keeps reshuffles inexpensive. Fewer than 12 qualifying clusters produces fewer prompts with an explicit note rather than invented breaking stories. Publication timestamps are used when available; future timestamps beyond ten minutes are excluded.

The UI displays three crisp prompts at a time and Reshuffle advances through the pool before fetching again. Suggestions are topical search entry points, not assertions that multiple outlets independently verified a claim.

### Compact local telemetry and analytics

The header reads `Razer GTX 1060` without a status dot. Hover or keyboard focus reveals a minimal telemetry popover: GPU temperature/utilization/VRAM/power, Core i7-8750H CPU utilization, host RAM use, enriched/pending counts and inference throughput. The worker reads host `/proc/stat` and `/proc/meminfo` through a read-only `/proc:/host/proc` mount; CPU utilization is calculated from successive counter deltas. The first CPU sample is zero until a second reading exists. GPU readings use NVML. No privileged clock or power changes are made.

The landing source strip splits non-clickable telemetry spans across two opposing infinite marquee rows with horizontal edge fades. Equal duplicated groups loop seamlessly, hover pauses both tracks, and count updates preserve their nodes and animation phase. Reduced-motion mode uses static, horizontally scrollable rows. Open Live Sources & Trends from the Razer GTX 1060 telemetry popover or press Shift + T outside text fields. The header shows only the last refresh time and hardware pill. The drawer has compact Gathered/Enriched badges, a scrollable source grid with All, Tech/AI, Pakistan, World and Sports filters, two 180px charts, and the top eight cleaned entities. Tech/AI includes market sources; World includes Middle East coverage. Charts sit side by side on desktop and stack on narrow screens. Charts use a 24-hour window, while source totals remain cumulative.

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

Unit coverage includes RRF ordering, GPU dispatch and CPU fallback, real cache hits, timing accounting, ten-passage limits shared by both modes, named and numbered citation resolution, invented-URL replacement, exact ring proportions, source parsers and host telemetry. The opt-in latency test uses the actual service, requires seven uncached GPU-scored requests and asserts a median below 150 ms. CPU fallback and cold initialization are explicitly outside that benchmark. The startup migration was rerun without changing article counts, and every article has a generated full-text vector and document length.

This revision is verified with the parser/API unit suite, real multi-outlet Qwen streams, uncached reranking measurements, browser checks for inline links, proportional ring arcs and bounded source scrolling, and sampled NVIDIA telemetry. See the measurements below for the exact hardware observations. They are samples, not latency or thermal guarantees.


Run the optional real-service latency check after the stack has started:

```bash
RUN_LIVE_RERANK_BENCHMARK=1 python -m pytest -q -s tests/test_reranker_latency.py
```

`LIVE_API_URL` defaults to `http://127.0.0.1:8000`. This test requires idle CUDA admission and will fail when it cannot collect seven actual GPU results. Response timings include `rerank_backend` (`gpu`, `cpu`, `cache` or `none`) and `rerank_inference_ms` for private GPU model scoring. The broader `rerank_ms` includes internal transport and dispatch. The 80-token GPU limit is a speed and context tradeoff: long questions or passages lose later text during pair tokenization; full source snippets remain available to synthesis. No cloud inference service is used.


GPU tuning measurements from the preceding revision, with the same model configuration:

| Check | Observation |
|---|---|
| Full pytest suite, including opt-in live GPU latency test | 59 passed |
| Seven uncached GPU reranks with Qwen resident | 156.03, 144.51, 143.54, 143.64, 142.92, 143.75, 144.42 ms |
| Median uncached reranking, including internal dispatch | 143.75 ms |
| Comparative AI stream | Previous revision: eight passages, six outlets, no content fallback |
| Complete richer AI answer, excluding cached retrieval | 25.91 seconds |
| Long-article enrichment replay with Qwen and reranker resident | 64 articles returned to done, zero failures |
| Sampled peak VRAM during replay | 4,463 MiB (4.36 GiB), below the 5.2 GiB ceiling |
| Sampled GPU temperature during replay | At most 62 degrees C |
| Browser validation | Inline AI links, exact ring arcs, non-clickable bounded source scrolling, charts, mobile, no JavaScript errors |

The first measured rerank exceeded 150 ms even with models resident. The median met the target; this is not a promise that every uncached request stays below it. CPU fallback remains slower, and cold model loading is separate. Verified citation URLs do not establish that every generated factual interpretation is correct.


### Earlier consensus-only briefing validation

That earlier revision passed 68 tests, with the optional live reranking benchmark skipped in the default run. New coverage exercises off-topic tail filtering, publisher independence, conflicting casualty counts, named-location support, faithful numeric roles, section ordering, marker-only prose and canonical-URL source deduplication.

A real browser search for `China earthquake` retained seven relevant articles, excluded one tail result and identified the shared earthquake/location claim across four publishers. The answer showed Overview, Additional reported details and Sources in that order. Disputed death counts stayed outside the consensus overview. Each of the seven original headlines appeared as one source link with exactly one outlet/sentiment tag. No duplicate prose badges or JavaScript errors were observed. These checks establish formatting and excerpt handling, not independent verification of the event.

During the final live SSE check, both Qwen and the GPU reranker were resident. Sampled VRAM peaked at 3,789 MiB (3.70 GiB), below the 5.2 GiB ceiling. All five services were healthy and the enrichment queue had no failed rows.


### Unified retrieval and inline citation validation

The retrieval-parity revision passed 77 tests, with the optional live latency benchmark skipped. Regression coverage checks identical ordered article lists for both modes, unchanged ten-article ticket context, the worker's ten-passage request schema, tenth-source citation resolution, empty agreement hints, caption deduplication and omission of unsupported additions.

The exact query `How are outlets covering 'Israel's new cabinet approves inquiry into 7 October 2023 attack'?` was exercised in both modes in a live browser. Both returned the same ten article IDs and URLs, spanning six distinct outlets. AI Synthesis produced a substantive Overview with verified inline outlet links and all ten original headline links in Sources. There were no raw passage markers, canned consensus messages, repeated source badges or browser errors. All five rebuilt services were healthy. Matching source URLs is not independent verification of every generated claim.


### Razer Daylight Emerald interface

The interface uses a `#FAFAFA` canvas, white elevated surfaces, obsidian text and focused emerald accents. The landing mist fades into conversation, while a frosted bottom dock softens messages passing beneath the composer. AI Overview paragraphs sit in an emerald-accented callout. The response-mode control slides between Instant Brief and local AI Synthesis.

The compact coverage bar combines sentiment counts, a radial framing gauge and keyboard-accessible outlet chips. When source navigation becomes available, a chip scrolls to matching outlet/sentiment articles in that reply and briefly pulses their outline. Both reply modes have deduplicated source directories with deterministic publisher monograms and brand tints. The header popover, three live suggestions, Reshuffle and opposing source marquees retain their existing behavior. Reduced-motion preferences disable blur-in and sliding animation.

The optional live regression `tests/browser_daylight.cjs` requires Playwright for Node and its Chromium browser. Run `node tests/browser_daylight.cjs` with the stack running, or set `LIVE_API_URL` to the intended server. It exercises actual read-only searches and local synthesis, source highlighting, mode parity, branding, analytics access and mobile layout without seeding production tables. Node is only needed for this optional browser check, not for the frontend build or runtime.

This visual revision passes 83 pytest tests, with the optional GPU latency benchmark skipped, plus the live Chromium regression for both response modes. The screenshot above reflects the deployed Daylight Emerald landing page. No backend retrieval, inference or database-row changes are part of this redesign.
