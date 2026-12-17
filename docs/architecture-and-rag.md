# Architecture and retrieval

[Project overview](../README.md) · [Setup](../SETUP.md) · [Operations](operations-and-api.md)

Vantage runs on a headless Ubuntu node called `gpu-node`. Its i7-8750H,
16 GB of DDR4, and GTX 1060 with 6 GB of VRAM serve a Fedora workstation over
LAN or Tailscale. Docker Compose keeps the five services on one host. FastAPI
serves the React build and JSON endpoints on port 8000.

## From source to searchable document

The async scraper reads RSS for News and Europe PMC, PubMed, OpenAlex, and arXiv
for Research. PostgreSQL stores documents and their enrichment in separate
tables. The `domain` column scopes both retrieval paths. Research metadata
includes authors, year, publication type, journal, and DOI where available.
Existing rows were assigned to News by the additive migration.

Redis URL keys suppress repeated feed work. PostgreSQL enforces unique IDs,
including DOI based research IDs. Results also deduplicate canonical URLs.
Cross-publisher wire copies can remain when they have distinct URLs. Keeping
publisher links is useful, but their presence does not establish independent
confirmation.

Workers atomically claim pending rows with `FOR UPDATE SKIP LOCKED`. Stale
claims return to the queue. Manual refresh requests give new documents priority
for embedding. DuckDB reads PostgreSQL for News trends without a separate
warehouse.

## Retrieval and latency

The worker runs Qwen at `/plan` with the question and up to two recent turns
from the same workspace. Redis reuses plans for an hour when the domain,
question and context match. A four second timeout switches to local keyword
planning. Out of scope requests stop here. A suggested domain switch needs
a click before the other workspace opens.

PostgreSQL combines direct entity matches, English `tsvector` lexical matching and `ts_rank_cd` ranking
with HNSW cosine search over normalized `BAAI/bge-base-en-v1.5` embeddings.
Reciprocal Rank Fusion combines the candidate lists at `k=60`.
`BAAI/bge-reranker-base` reranks candidates on the worker using raw logits.
Direct matches can bypass the score floors. Other cutoffs run before perspective filtering. The intent
gate handles common requests outside the corpus, and no qualifying results
produce an explicit empty response. Sparse Research queries can source,
embed, and rank additional abstracts in the same request.

Query embeddings and reranking share the worker's private `/embed` and
`/rerank` endpoints. Warm models avoid per-request loading. Redis stores
query embeddings and versioned results. Ingestion, enrichment, and manual
refresh change the relevant corpus version. The worker also caches recent
reranker computations in process.

## Models and trade-offs

Instant Brief organizes retrieved passages deterministically. AI Summary adds
local Qwen generation and streams structured sections with source attributions.
The worker normalizes variant output schemas and binds citations to retrieved
URLs. An abstract often omits study design details or participant demographics.
Generated claims still need checking against the papers or reporting.

BGE, FinBERT, BERT NER, and BGE reranking use FP16 on CUDA. The worker loads
`Qwen/Qwen2.5-3B-Instruct` in 4-bit mode with `device_map="auto"` and a host memory
budget for offloading. GPU memory has a 5.2 GiB guard and the worker pauses hot
batches at the 95 C ceiling. Inference shares one older GPU, so a long summary
raises latency for interactive search and batch processing. The worker pauses
batches briefly for interactive requests and can fall back to Instant Brief
when synthesis is unavailable. On CPU, ingestion and Instant Brief remain
available.

One Compose project, one PostgreSQL database, and a private Redis instance fit
the hardware and make backups straightforward. The React application ships
with the API image. There is no separate frontend runtime or search cluster.
