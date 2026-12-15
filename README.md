# Vantage

I had an older Razer gaming laptop sitting around gathering dust. It still had a
Core i7-8750H, 16 GB of memory and a GTX 1060 with 6 GB of VRAM. It seemed a
shame to leave a useful little machine in a drawer, so I gave it a second job.

Vantage runs it as a quiet, always-on news and market intelligence server on
headless Ubuntu Server. I reach it from my Fedora laptop over the home network
or Tailscale. Stories, models and the database stay on hardware I already own,
so there is no cloud bill to keep an eye on.

Open the page, ask what is happening, and follow the reporting back to its
source. Vantage gathers new stories every five minutes from technology,
markets, Pakistan, world news, the Middle East and sports. Local models help
organize the reading, and a clean Daylight Emerald chat makes it easy to explore.

![Vantage Daylight Emerald interface](docs/interface.png)

## The shape of it

~~~mermaid
flowchart LR
    Fedora["Fedora laptop<br/>Browser and SSH"]
    Bridge["LAN and Tailscale"]
    Fedora <--> Bridge

    subgraph Sources["25 feed groups, 27 RSS endpoints"]
        Tech["Tech and AI"]
        Markets["Markets"]
        Pakistan["Pakistan"]
        World["World and Middle East"]
        Sports["Sports"]
    end

    subgraph Vantage["Vantage on the Razer laptop<br/>Ubuntu Server, i7-8750H, GTX 1060 6 GB"]
        subgraph Services["Five Docker services"]
            Scraper["scraper<br/>Async feeds"]
            PostgreSQL[("postgres<br/>PostgreSQL 17 and pgvector")]
            Redis[("redis<br/>Deduplication and coordination")]
            Worker["gpu-worker<br/>Enrichment and local inference"]
            API["api<br/>FastAPI, chat and DuckDB"]
        end
        subgraph Models["Five local Transformer models"]
            BGE["BGE base<br/>query and article embeddings"]
            FinBERT["FinBERT<br/>sentiment"]
            NER["BERT NER<br/>entities"]
            Reranker["BGE reranker<br/>relevance"]
            Qwen["Qwen 2.5 3B<br/>optional synthesis"]
        end
        subgraph Infra["infra/"]
            FeedFile["feeds.yaml<br/>hot reload"]
            Schema["SQL and migrations"]
        end
        Scraper --> PostgreSQL
        Scraper <--> Redis
        PostgreSQL -->|"SKIP LOCKED queue"| Worker
        Worker --> PostgreSQL
        Worker <--> Redis
        API <--> PostgreSQL
        API <--> Redis
        API -->|"embed and rerank requests"| Worker
        BGE --> Worker
        FinBERT --> Worker
        NER --> Worker
        Reranker --> Worker
        Qwen --> Worker
        FeedFile --> Scraper
        Schema --> PostgreSQL
    end

    Bridge <-->|"Vantage on port 8000"| API
    Tech --> Scraper
    Markets --> Scraper
    Pakistan --> Scraper
    World --> Scraper
    Sports --> Scraper
~~~

The worker can use up to 10 GiB of host memory for offloading. GPU inference has a 5.2 GiB
VRAM ceiling and a 95 C thermal guard. Search embedding and reranking happen in
the worker, alongside article enrichment, so the API does not keep extra copies
of those models in RAM. On a machine without CUDA, the same pipeline runs on CPU.

The code is grouped by job: `services/` holds the API, scraper, worker and their
shared helpers; `infra/` holds SQL, feed settings and host service units; `docs/`
holds the longer guides; and `tests/` holds the checks.

## Find your way around

| Guide | What it covers |
|---|---|
| [Quick setup](SETUP.md) | Start the stack on a GPU host or an ordinary CPU laptop |
| [AI and RAG](docs/ai-and-rag.md) | Models, hybrid retrieval, reranking and cited synthesis |
| [Data and architecture](docs/data-and-architecture.md) | Feed ingestion, Redis, Postgres queues and DuckDB |
| [The Razer server](docs/razer-server-setup.md) | Headless Ubuntu, cooling, GPU setup and Tailscale |
| [Feeds and interface](docs/feeds-and-ui.md) | The live source directory and Daylight Emerald interface |
| [Operations and API](docs/operations-and-api.md) | Environment settings, commands, endpoints and tests |

Vantage is a personal reading tool, not an oracle. Article links point to the
original publisher. Model sentiment and generated summaries can be wrong, so
follow the source when a detail matters.

The response offers Instant Brief and AI Summary, verified article links and a
compact Coverage Tone capsule. Qwen stays warm with automatic GPU and RAM
placement, a 95 C thermal ceiling and a 5.2 GiB VRAM guard. The measured
uncached GPU reranker median is about 81 ms. Original external volumes preserve
the live database. Fresh installations create them once using SETUP.md.
