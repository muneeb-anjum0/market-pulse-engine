# Operations and API

[Project overview](../README.md) · [Setup](../SETUP.md) · [Architecture](architecture-and-rag.md)

## Run and upgrade

Use [SETUP.md](../SETUP.md) to create the environment and external volumes.
`make up` launches the default stack and `make up-gpu` adds NVIDIA passthrough.
On an existing GPU deployment, rebuild the API alone without restarting inference.

```sh
docker compose up -d --build --no-deps api
docker compose ps
curl -fsS http://localhost:8000/api/status
```

The API image builds the React SPA with Node and Vite, then serves the static
bundle from FastAPI. The runtime image does not need Node. External volume
names match the original installation. API startup runs idempotent migrations
without replacing PostgreSQL data. Keep a `pg_dump` backup if moving hosts.

## Frontend development

Use Node 22 and run `npm ci` in `frontend/`. Start `npm run dev` for Vite hot reload,
with API calls proxied to the local stack on port 8000. Run `npm run build` before
using the local FastAPI server or running Python tests from a bind mount.
The generated HTML entry is in the ignored build directory.

```sh
cd frontend
npm ci
npm run build
cd ..
make test
```

## Endpoints

| Endpoint | Use |
| --- | --- |
| `GET /api/search` or `GET /search` | Ask with `q`, `domain=news\|research`, and `mode=instant\|summary`. Use `thread_id` for follow-ups. Optional `sentiment` and `limit` refine up to five results. Empty results can include `suggested_domain` and `suggested_count`. |
| `GET /summary?ticket=...` | Follow the single use `stream_url` from search for structured server-sent events. |
| `POST /api/refresh?domain=news\|research\|all` | Queue an immediate ingestion cycle. HTTP 202 includes `job_id`. |
| `GET /api/status` or `GET /api/telemetry` | Stored counts, searchable counts, worker metrics, and the last completed scrape. Add `job_id` for refresh progress. |
| `GET /sources?domain=news\|research` | Directory with per-source ingestion and enrichment counts. |
| `GET /suggestions`, `/trends`, and `/entities` | News story prompts, hourly volume and tone, and the entity leaderboard. |
| `GET /health` | Lightweight service status and queue counts. |
| `/api/threads` | List or save threads. Read, rename, pin, or delete a thread by ID. |

```sh
curl -fsS -G http://localhost:8000/api/search \
  --data-urlencode 'q=overhead triceps extension hypertrophy' \
  --data-urlencode 'domain=research' \
  --data-urlencode 'mode=instant'

curl -fsS -X POST 'http://localhost:8000/api/refresh?domain=news'
```

Search JSON includes `articles`, `briefing`, `out_of_scope`, `message`, and
`stream_url`. An out-of-scope or empty result uses an empty article array
and a displayable message. Follow `stream_url` once when present. On completion
the stream supplies the verified source list. A fallback frame means the client
should display the Instant Brief supplied with the original response.

Refresh job state moves through `queued`, `ingesting`, `embedding`, and
`completed`. The status can include upstream fetch failures and embedding
failures. The browser polls status every 30 seconds, and more frequently while
a manual refresh is running. Source polling is independent of the browser timer.

## Configuration and backups

See [.env.example](../.env.example) for model, queue, search, and cache settings.
Keep the private worker token shared between the API and worker. The app is
designed for a trusted LAN or Tailscale network.

```sh
docker compose logs -f --tail=100
docker compose exec -T postgres sh -c \
  'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > vantage-backup.dump
```

The optional browser regression script runs against the live stack with
Playwright. It checks both themes, local preferences, the History shortcut,
out-of-scope behavior, mobile layout, and a real refresh request.

```sh
npm install --prefix /tmp/vantage-browser playwright
NODE_PATH=/tmp/vantage-browser/node_modules /tmp/vantage-browser/node_modules/.bin/playwright install chromium
NODE_PATH=/tmp/vantage-browser/node_modules node tests/browser_spa.cjs
```

## Feed cleanup and live verification

Run `docker compose exec -T api python -m services.api.cleanup` once after
upgrading. It updates changed News rows in place, queues them for fresh
embeddings and advances the News cache version. It skips processing rows.
Run it again after the queue drains to verify that no work remains.

For a deployment with the corresponding articles and studies indexed, set
`LIVE_API_URL` and run `pytest -s tests/live_semantic.py`. These checks use
real model calls, including the summary stream. Research queries can index
new studies. Search the API and worker logs for `summary_fallback` to find
the failure category and details.
