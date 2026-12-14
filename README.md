# Market Pulse Engine

Always-on feed ingestion, financial sentiment, named entities and semantic retrieval for a single Pascal GPU server. Python services coordinate through PostgreSQL; Redis accelerates URL deduplication and carries live telemetry.

```mermaid
flowchart LR
  Feeds[Tech, AI and financial RSS] --> Scraper[Async scraper]
  Scraper --> Redis[Redis TTL and telemetry]
  Scraper --> PG[(PostgreSQL 17 + pgvector)]
  PG --> Worker[GTX 1060: BGE + FinBERT + NER]
  Worker --> PG
  Worker --> Redis
  PG --> API[FastAPI + CPU BGE + DuckDB]
  Redis --> API
  API --> Dashboard[Live dashboard :8000]
```

## Setup

Requires Docker Compose v2, NVIDIA Container Toolkit and GNU Make (`sudo apt-get install make`). If Make is unavailable, run `docker compose up -d --build` directly. `.env` contains generated credentials and is excluded from Git. For another installation copy `.env.example` to `.env`, change the password and update DATABASE_URL to match. Never change credentials on an initialized database without also changing the PostgreSQL role password.

```
make up
make logs
make health
make gpu
make test
```

Dashboard: http://192.168.100.10:8000 or http://100.126.159.102:8000. Only port 8000 is published. Use a trusted LAN/Tailscale firewall policy; authentication and TLS termination belong at your reverse proxy before public exposure. Dashboard dependencies are fetched from Tailwind/Chart.js CDNs.

The first boot downloads several GB of images and models. Persistent volumes retain database, Redis and models. `make down` preserves data. SQL initialization runs only on a fresh PostgreSQL volume. Back up with `docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql` and periodically test restoration.

## Resource envelope

| Service | RAM limit |
|---|---:|
| PostgreSQL | 3 GiB |
| Redis | 512 MiB |
| Scraper | 1.5 GiB |
| GPU worker | 5.5 GiB |
| API | 2 GiB |
| Total | 12.5 GiB |

Swap limits equal RAM limits. This bounds containers, but does not guarantee the host cannot run out of memory due to other processes. Redis is capped internally at 384 MiB with TTL cache eviction; PostgreSQL remains the authoritative deduplication layer.

Estimated GPU budget (measure with nvidia-smi): three FP16 BERT models ~0.65 GiB weights, CUDA context/workspaces ~0.5–1 GiB, activations and allocator reserve ~1–3 GiB. PyTorch's allocator is limited to 4.8/6 of GPU capacity (reserving additional context headroom under the 5.2 GiB target), with batch halving on OOM. Non-PyTorch CUDA allocations are outside that cap; telemetry measures total GPU memory. Start at batch 64 and tune for sequence lengths and temperature. 80–90% utilization and sub-50ms CPU searches are performance goals, not guarantees. FP16 is supported on Pascal but lacks Tensor Core acceleration. Keep the CUDA 12.4/PyTorch 2.5.1 base for this GPU.

Worker transactions atomically claim rows using SKIP LOCKED. Claims older than ten minutes recover automatically. Failed batches retry up to five times, then become failed; after correcting a cause, manually reset failed rows to pending and retry_count to zero. Models share one GPU and execute forwards sequentially to constrain peak VRAM. A background thread claims and tokenizes the next sentiment batch while the current GPU batch executes. BGE and NER retain their own tokenizer paths. Telemetry updates every five seconds even while models load. Health includes Redis timestamps so consumers can detect stale metrics, and reads queue counts sampled by the worker every five seconds. No full-text article downloads are performed; supplied RSS/Atom summaries and content are analyzed. Source errors are logged and retried independently.

DuckDB installs its PostgreSQL extension on the first trends request and requires outbound network then. Trends include per-source distribution, enriched ingestion buckets and sentiment momentum (recent half-window minus preceding half-window). Entity sentiment is a signed positive-minus-negative probability. Semantic search uses the BGE retrieval query instruction and normalized 768-dimensional vectors.

## API

```
curl -fsS http://localhost:8000/health
curl -fsS 'http://localhost:8000/trends?hours=24'
curl -fsS 'http://localhost:8000/entities?limit=20&hours=24'
curl -fsS 'http://localhost:8000/search?q=NVIDIA+GPU+inference&limit=12&sentiment=positive'
```

Interactive API docs: `/docs`. Parameter limits protect expensive queries. UI text is rendered through DOM textContent; source links are restricted to HTTP(S).

## Validation

Tests isolate parser normalization and API validation/health rendering from external models and databases. Live acceptance additionally requires all services up, fresh scraper/worker telemetry, a nonzero enriched queue, successful search and nvidia-smi measurements during an active inference batch. Unit tests alone do not establish hardware throughput or 24/7 reliability.

### Server acceptance run (2026-12-14)

The initial scrape stored 146 articles across five reachable RSS sources; all 146 were enriched with zero failed rows. Eleven unit tests passed. A 64-article replay preserved existing insight records and measured about 80.4% mean utilization across active 200ms samples (100% peak), 1007 MiB maximum sampled GPU memory and 54°C maximum temperature. Rolling worker throughput reached about 32 documents/second. These are short-batch observations, not a sustained thermal certification. Redis telemetry may report slightly different memory accounting from nvidia-smi.

Scraper telemetry includes successful/failed feed request counts. GPU utilization falls to zero when the queue is empty by design. The test command was executed directly through Docker because GNU Make was absent on the host.

Final acceptance confirmed all five services healthy, 12.5 GiB total configured memory, and successful health/search/entities/trends requests. Search returned 12 ranked results and entities returned 20 aggregated entries. Five warm end-to-end search requests measured 74.9, 33.1, 33.4, 33.3 and 33.0 ms; cold model loading takes longer. Running application files were hash-checked against repository source.

### Feed sources

Reddit has been replaced with Lobsters (`lobsters`), Hugging Face Blog (`huggingface_blog`), NVIDIA Developer Blog (`nvidia_developer`), MarketWatch Top Stories (`marketwatch`) and Dev.to AI (`devto_ai`). The existing Hacker News, TechCrunch, Ars Technica, Verge and CNBC feeds remain enabled. All feeds use the descriptive User-Agent `linux:market-pulse-engine:v1.0`. RSS and Atom entries share URL deduplication, HTML cleanup, author extraction and UTC timestamp normalization; full content is used when a summary is absent.

All five replacement endpoints returned HTTP 200 during deployment. The complete test suite passed 16 tests. Public feed availability and rate-limit policies can change; failures retain bounded retries and appear in scraper telemetry.
