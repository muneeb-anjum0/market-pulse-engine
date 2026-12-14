# The data's trip through the laptop

[Back to the project](../README.md) · [AI and RAG](ai-and-rag.md) · [Operations](operations-and-api.md)

The machine spends much of its time waiting for the next feed sweep. The interesting
part is making every little piece recover cleanly when a publisher is slow, a
container restarts or the GPU has a longer answer to finish.

## Gather concurrently, fail separately

The Python scraper uses `asyncio`, HTTP/2-enabled `httpx`, feedparser and
BeautifulSoup. All 27 configured endpoints start polling together, but a semaphore
allows only one request at a time per domain. A slow endpoint gets four bounded
attempts, exponential backoff and jitter. Individual HTTP requests time out after
15 seconds; the whole feed task has a 60-second deadline, including semaphore waits,
parsing and database work.

Each task commits its own results. One blocked publisher cannot hold another
publisher's articles hostage. The sweep runs immediately at startup, then aims for
starts 300 seconds apart. A sweep finishes before the next begins. `last_refreshed_at`
is the exact UTC completion timestamp published to Redis, so it can differ slightly
from the scheduled start time.

The parser accepts RSS and Atom, strips markup, normalizes whitespace and timestamps,
validates HTTP(S) URLs and removes URL fragments. Bodies are capped at 30,000
characters in ingestion. The worker later uses smaller model-specific windows.
Source definitions live in [feeds.py](../shared/feeds.py); the schedule and headers
are in [config.py](../scrapers/config.py).

## Deduplication has two seats at the table

Redis checks `seen:urls:<sha256>` before a database insert. Its TTL is 14 days.
After a successful PostgreSQL commit, the scraper refreshes seen keys for the
returned feed URLs. This keeps repeat sweeps cheap without treating an uncommitted
article as safely stored.

PostgreSQL is the final authority: `external_id` is the hash of the normalized URL,
with a unique constraint and `ON CONFLICT DO NOTHING`. Redis eviction or restart
can mean another insert attempt, but not a duplicate row. This is URL deduplication,
not a promise that different URLs carrying the same syndicated story become one row.

Redis also carries disposable coordination and telemetry:

| Key | What it tells the rest of the app |
|---|---|
| `telemetry:scraper` | Last completed sweep, timing, successful/failed endpoints and inserts |
| `telemetry:gpu_worker` | GPU/host measurements, batch latency and throughput |
| `telemetry:queue` | Cached pending, processing, done and failed counts |
| `synthesis:state` | Whether the local Qwen model is cold, preparing, ready or unavailable |

The worker samples queue counts in PostgreSQL about every five seconds. `/health`
then reads Redis instead of issuing another database count for every open browser.
Fresh heartbeats do not prove that every publisher is reachable or every model has
finished loading.

## PostgreSQL is also the work queue

An article starts as `pending`. A worker claims a batch using an atomic
`UPDATE ... RETURNING` around an ordered subquery with `FOR UPDATE SKIP LOCKED`.
That transaction makes the rows `processing` and records `claimed_at` before model
inference starts. Two workers cannot claim the same locked rows.

The separate claim timestamp matters: a newly claimed old article is not immediately
mistaken for a stale job. Claims older than ten minutes return to pending during
recovery. Failed batches increase `retry_count`; after five failed attempts the row
stays `failed` with an error message for inspection.

The worker stores the insight and marks the raw row done in one transaction. The
insight references its article, and repeat inserts use the article primary key to
avoid duplicate enrichment. An inference failure rolls the transaction back.
A prefetched next batch can already be claimed while the current batch runs.

This claim pattern supports disjoint database consumers. The physical GPU setup
still expects **one gpu-worker container per GPU**, because its CUDA lock is local
to that process. It is not a cross-container GPU scheduler.

## What stays on disk

[init.sql](../sql/init.sql) defines the full schema and indexes:

| Store | Contents |
|---|---|
| `raw_articles` | Source, URL, headline, cleaned feed body, dates, queue status, claim lease and errors |
| `enriched_insights` | Three sentiment probabilities, signed score, entities, keywords, 768-dimensional vector and inference timing |
| `search_tsv` / `search_length` | Generated English full-text representation and document length |

The vector index is HNSW cosine with `m=16` and `ef_construction=64`. Entity JSON
has a GIN `jsonb_path_ops` index; full-text search has its own GIN index. Queue and
source/date indexes support the ingestion and worker paths.

Compose persists PostgreSQL, Redis and separate API/worker model caches. There is
no automatic article retention or archive policy. The database grows as the laptop
keeps reading, so disk space deserves an occasional look.

## Warm searches feel different

Search caching is held in the **API process**, rather than in Redis. Query embeddings
use an LRU cache of 128 questions. Reranker pair scores use a bounded cache of 64
query/passage sets, with locks preventing duplicate work and overlapping CPU scoring.
The internal worker HTTP client also reuses its connection.

Repeated local searches have measured below 20 ms, including samples around 17 to
19 ms. Those are warm-cache observations, not a latency guarantee. A new query,
changed candidate set, restart or busy GPU takes a different path. Each request
still retrieves candidates from PostgreSQL; the whole response is not frozen in a
cache, and newly ingested reporting can change the ranking.

Both response modes share the same retrieval code. The relevance gate runs before
perspective filtering and the final limit, so a sparse sentiment stays sparse.
See the [retrieval walkthrough](ai-and-rag.md#3-hybrid-rag-find-meaning-keep-exact-words-useful)
for the actual ranking steps and scoring bounds.

## Analytics without a second warehouse

DuckDB loads its PostgreSQL extension and attaches the live database read-only.
There is no nightly CSV export, copied analytics table or second persistent
warehouse to keep in sync. This is the useful sense of "zero-copy OLAP" here:
the app queries the existing store directly. Rows still travel through the
PostgreSQL scanner and use memory in the DuckDB process.

The API keeps one DuckDB connection behind a lock, with a 256 MB limit and two
threads. `/trends` produces sentiment distribution by source, hourly ingestion and
average sentiment, plus a momentum comparison between the two halves of the
requested window. A missing half-window produces a null shift, not a made-up zero.
The first request needs internet access to install the extension.

`/entities` uses a PostgreSQL aggregation over cleaned ORG and MISC mentions. It
returns mention counts, average signed sentiment, the dominant label and latest
headline. These two endpoints supply the tucked-away analytics drawer. There is
currently no `/analytics` route; the [API reference](operations-and-api.md#analytics-endpoints)
spells out the real paths.

## Let developing stories suggest the next question

The story radar looks at a bounded set of 1,200 enriched articles from the last
12 hours. It uses publication time when available, otherwise scrape time, and
excludes timestamps more than ten minutes in the future.

PostgreSQL compares vectors with cosine similarity **at least 0.80**, across
source groups. Clusters are centered on an anchor: each peer must match that
anchor, without claiming that every pair in the cluster has the same similarity.
Publisher aliases keep BBC World/BBC Sport and Dawn/Dawn Sport from counting as
independent publishers just because they have separate feeds.

The radar favors source breadth and recency, suppresses repeated prompt titles
and overlapping clusters, then returns up to 12 storyline suggestions. Its cache
lasts 60 seconds. The UI shows three at a time and reshuffles through the batch.
If the evidence supports fewer storylines, it returns fewer, rather than inventing
a breaking story to fill the space.

For the complete source roster and reading interface, visit
[feeds and UI](feeds-and-ui.md).
