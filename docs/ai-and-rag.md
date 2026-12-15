# How the local AI fits together

[Back to the project](../README.md) · [Data flow](data-and-architecture.md) · [API guide](operations-and-api.md)

A useful news tool needs more than a fluent paragraph. It needs to find the right
stories, keep their sources attached and avoid occupying the whole GPU just to
answer a small question. That is why this project has several small jobs rather
than one model trying to do everything.

## 1. Neural networks: five models, one older GPU

These are five Transformer models, arranged into four layers of work. Their
weights stay on this machine. There is no hosted inference endpoint in the path.

| Model | Its job | Where and how it runs |
|---|---|---|
| `BAAI/bge-base-en-v1.5` | Turns articles and questions into 768-dimensional vectors | One worker-owned encoder serves articles and queries, FP16 on GPU or FP32 on CPU |
| `ProsusAI/finbert` | Scores positive, neutral and negative language | GPU FP16 |
| `dslim/bert-base-NER` | Extracts people, organizations, locations and miscellaneous named entities | GPU FP16 |
| `BAAI/bge-reranker-base` | Reads question/article pairs and scores their relevance | GPU FP16 or CPU FP32 in the worker |
| `Qwen/Qwen2.5-3B-Instruct` | Writes the optional multi-source Overview | GPU NF4 4-bit weights preloaded at startup |

The three enrichment models are resident together. Reranking and Qwen load during startup. GPU placement, enrichment, scoring and generation share an in-process
CUDA lock. They take turns executing instead of overlapping forward passes. A
Redis host lease lets one worker use CUDA per host; extra local replicas fall back to CPU.

Qwen uses bitsandbytes 0.45.4 and Accelerate. Its unquantized weights are FP16,
while 4-bit computation uses FP32 for this Pascal GPU. The GTX 1060 has no Tensor
Cores, so smaller weight storage does not imply the speed of a newer RTX card.

The device-wide acceptance ceiling is **5.2 GiB**. The worker samples free VRAM
and GPU temperature before a batch and chooses a batch size from 16 to 64. NVML
measures total device use because the PyTorch allocator cannot see every driver allocation. Loading
and generation check headroom, and synthesis stops at the temperature or VRAM
limit. The [hardware guide](razer-server-setup.md#keep-the-laptop-comfortable) covers
what this looks like in practice.

## 2. NLP: give messy feed text a useful shape

Feed content arrives with markup, uneven whitespace and sometimes incomplete
summaries. BeautifulSoup removes HTML and script/style/navigation boilerplate;
parsers normalize URLs and timestamps before storage. The engine works from feed
titles and summaries, not a guaranteed full-text copy of each linked article.

FinBERT returns three probabilities and a winning label. The signed sentiment
score is `P(positive) - P(negative)`, between -1 and +1. That is a language-model
signal. It is not a verdict on a publisher, a political position or factual accuracy.
FinBERT was trained for financial text, so keep that limitation in mind with sport
and politics.

BERT-NER uses simple entity aggregation and a confidence floor of 0.75. Shared
cleanup merges WordPiece continuations such as `##`, uses source spans when
available and removes broken fragments. Very short names and recurring noise such
as `Rev`, `Grad`, `Face`, `Windows`, `API`, `GPU` and `DIA` do not reach the
leaderboard. This also excludes some legitimate short names, including `AI`.
Keywords currently come from the cleaned entity names, not a separate topic model.

PostgreSQL's generated `search_tsv` holds the English full-text representation of
title and body. Its stemming makes word forms easier to match. A GIN index keeps
lexical queries practical, while `search_length` supports BM25 length normalization.
The schema is in [init.sql](../infra/sql/init.sql); the existing-data migration is in
[search_schema.py](../services/shared/search_schema.py).

## 3. Hybrid RAG: find meaning, keep exact words useful

A question takes the same retrieval path in both response modes:

1. Ask the worker to encode the query with the same resident BGE model used for articles. Fetch the top 30 pgvector cosine matches.
2. Fetch the top 30 lexical matches with `websearch_to_tsquery`. Rank them with
   BM25 using term frequencies, document frequencies and document length. The
   implementation uses `k1=1.2` and `b=0.75`, not a renamed `ts_rank` score.
3. Fuse the lists with Reciprocal Rank Fusion, adding `1 / (60 + rank)` from each
   list. The shared constant is **RRF k=60**. Rerank the top 12 fused candidates
   with the cross-encoder before building the final result list.

BGE compares vector representations. The cross-encoder reads both texts together,
which gives it a better chance to notice that a plausible nearest neighbor is
actually about a different story.

The GPU scorer uses an 80-token pair bound. A busy, warming or memory-constrained
worker runs the scorer on CPU when CUDA is unavailable. The API holds neither a
second BGE model nor a local cross-encoder. The shorter GPU window is a
speed/context tradeoff; precision and truncation can also produce different logits.

After scoring, the shared relevance gate runs **before sentiment selection and
before the requested result limit**:

- Minimum reranker logit: `SEARCH_MIN_RERANK_SCORE=0.0`.
- Minimum cosine similarity: `SEARCH_MIN_SIMILARITY=0.35`.
- Then choose positive, neutral, negative or all perspectives, and return at most
  ten articles. Article IDs and canonical URLs are deduplicated equally in both modes.

A topic with two relevant negative articles and no relevant positive ones should
stay that way when you change perspective. The search does not recruit unrelated
positive stories just to fill ten slots. These cutoffs are tunable heuristics,
not calibrated probabilities.

Search timings include worker calls, cache state and database work. Moving
reranking to the worker removes the API model copy, but end-to-end latency still
depends on network, GPU contention and input length. The API reports the scorer
backend and inference time so measurements can be made on the running host.

## 4. Local LLM: choose when a longer answer is worth it

Instant Brief gives the retrieved reporting a readable structure without running
a generative model. AI Summary sends the **same ordered article set**, up to ten
passages, to Qwen inside the worker. There is no extra AI-only word filter or
smaller eight-article cap.

The prompt asks for a consensus-first **Overview**: who, what, when, where,
supported figures and significance across the retrieved reporting. It should read
like one useful account, not ten repetitions of an outlet name. Conflicting figures
stay attributed. Additional reported details appear only when a proposed source
adds something distinct; those details keep extractive headline wording to preserve
numeric roles.

Optional agreement hints compare source excerpts across publishers. They help the
model notice shared reporting, but they are not a fact whitelist. Empty lexical
agreement hints cannot suppress a valid paraphrase or replace the Overview with a
canned no-consensus message. Post-processing checks against the full retrieved
text for unsupported numbers, durations and substantial invented additions. These
checks are heuristics, not a formal proof of entailment.

Passages carry internal identifiers `[S1]` through `[S10]`. The resolver maps them
to exact retrieved database URLs and also understands named references and similar
cited titles. The UI turns those references into clickable outlet-name links,
with no raw S-markers. Its Sources directory lists every retained article once,
with the original headline and a single colored outlet/sentiment tag.

A link verifies where the reference points. It does not independently verify every
sentence Qwen writes. The original article remains the place to check a claim.

## The small boundaries that make it livable

Generation is deterministic and non-thinking, with repetition penalty 1.08, at most
420 new tokens, a 4,096-token input budget and a 120-second generation guard.
Article batching starts at 64 and scales from 16 to 64 with measured VRAM and
temperature. Enrichment tokenizes the next batch on a CPU thread while CUDA handles
the current batch. At 95 C the governor pauses GPU work.

The worker's private embedding, scoring and synthesis service listens on port
8001 inside Compose, not on a published host port. Requests use `SYNTHESIS_TOKEN`. Public
synthesis uses a single-use ticket that expires after 90 seconds, with at most
16 outstanding tickets. Empty/refused answers, unknown source IDs, interruptions
and resource limits have explicit fallbacks. The API waits up to 30 seconds if the model is still warming up. Qwen stays
resident by default.

For request examples and the SSE events, continue to the
[operations and API guide](operations-and-api.md#search-and-local-synthesis).

Qwen uses Accelerate automatic placement with a 4,200 MiB GPU placement budget
and a 10 GiB CPU budget. The offload directory is `/tmp/vantage_offload`.
The worker packs retrieved excerpts into up to 6,144 prompt tokens and uses an
offloaded KV cache above 4,096 prompt tokens. The 5.2 GiB device guard still
includes the other resident inference models.

## Summary output recovery

The worker normalizes wrapper objects, alternate field names, section lists and
structured Markdown before sanitizing prose and binding citations. Unknown
outlets and unsupported claims retain explicit validation failures.

Qwen stays warm with device_map="auto", 4200 MiB GPU and 10 GiB CPU placement
budgets, /tmp/vantage_offload, a 95 C ceiling and a 5.2 GiB VRAM guard.
The measured uncached reranker median is about 81 ms (samples 81 to 113 ms).
