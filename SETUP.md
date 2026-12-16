# Set up Vantage

This guide starts Vantage without touching an existing Postgres volume. Compose
uses named volumes for PostgreSQL, Redis and model files. Keep those volumes
when you upgrade.

## Before you start

Install Docker Engine and the Docker Compose plugin. For GPU inference, use an
Ubuntu or Debian host with an NVIDIA driver and NVIDIA Container Toolkit
configured for Docker. The base Compose file also runs on a CPU-only laptop.

Clone the repository and create your local environment file:

    git clone https://github.com/muneeb-anjum0/vantage.git
    cd vantage
    cp .env.example .env
    for volume in pgdata redisdata models api_models; do
      docker volume create "market-pulse-engine_$volume"
    done

For a private server, change POSTGRES_PASSWORD and SYNTHESIS_TOKEN in .env
before exposing the dashboard. Keep the token the same for the API and worker.

## CPU mode

The default stack detects that CUDA is unavailable and runs the full ingestion,
search, sentiment and entity pipeline on CPU. Qwen synthesis reports itself as
unavailable, and Instant Brief remains available.

    docker compose up -d --build

This is the simplest path on a standard laptop. The full Transformer set takes
some time to download on first start. Model files are retained in a Docker volume.

## GPU mode

On the Razer or another NVIDIA host, add the GPU overlay so Docker passes the
GPU into the worker:

    docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build

The worker uses FP16 for article enrichment, query embeddings and reranking. It
preloads Qwen 2.5 3B in 4-bit mode if VRAM allows. It keeps the model resident
by default. Set `QWEN_IDLE_TTL_SECONDS` to a positive value to reclaim idle VRAM.
The governor
reduces batch size as free VRAM or thermal headroom gets low. It caps model use
at 5.2 GiB and pauses GPU batches at 95 C.

Docker Compose has no host-aware GPU device auto-detection. The separate overlay
keeps the same quickstart reliable on machines without NVIDIA Container Toolkit.

## Check that it is running

    docker compose ps
    curl -fsS http://localhost:8000/health
    curl -fsS 'http://localhost:8000/search?q=GPU+inference&mode=instant'

Open http://localhost:8000. Compose builds the React SPA inside the API image.
Switch between News and Research in the header. The first run collects and
embeds new documents in the background. To see the GPU directly, run nvidia-smi on the host. To follow logs,
use docker compose logs -f --tail=100.

The browser listens on port 8000 on all host interfaces. Restrict access with
your firewall, LAN or Tailscale policy. Do not forward this port to the public
internet without adding an authenticated reverse proxy.

## Configuration

.env.example documents the database, Redis, model and scrape settings. The feed
registry lives in infra/feeds.yaml. The scraper checks its file modification
time each cycle, so source enable flags, categories, URLs and rate limits can
change without rebuilding the image.

For CPU mode, CUDA_AVAILABLE=auto lets PyTorch choose CPU when no CUDA device
is present. Set CUDA_AVAILABLE=false to force CPU. The GPU overlay sets it to
true and requests NVIDIA devices. Use the GPU overlay for every GPU rebuild or
upgrade; running the base command alone recreates the worker in CPU mode.

## Upgrade without replacing data

Back up the database before changing images. Vantage applies idempotent schema
migrations during API startup and preserves existing rows. Never use
docker compose down -v for an upgrade.

    docker compose exec -T postgres sh -c \
      'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > vantage-backup.dump
    docker compose up -d --build

The Compose file pins the original named volume IDs from the Razer installation.
If you move the stack to a different host, restore a database backup into the
new pgdata volume before directing the API and worker to it.

## Build and test locally

For development, install Node 22 and run the frontend build before the API
tests. Production builds run inside Docker.

    cd frontend
    npm ci
    npm run build
    cd ..
    make test

See [Operations and API](docs/operations-and-api.md) for Vite development mode
and the API contracts.

## Running more than one worker

Scraper replicas are safe to run together. Each gets a unique hostname-pid
identity, writes a Redis heartbeat and inserts with a database uniqueness guard.
GPU workers claim article batches with FOR UPDATE SKIP LOCKED. A Redis GPU lease
keeps one worker per host on CUDA; extra replicas use CPU. Point nodes on a
Tailscale network at the same PostgreSQL and Redis URLs to share work and
coordination.

Docker Compose schedules replicas on one host, it is not a multi-host scheduler.
For multiple machines, start the stack on each host with the shared database and
Redis addresses in .env. Keep the PostgreSQL volume on one durable node and
back it up regularly.
