CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS raw_articles (
    id BIGSERIAL PRIMARY KEY,
    source VARCHAR(64) NOT NULL,
    external_id VARCHAR(255) UNIQUE NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT,
    author VARCHAR(128),
    published_at TIMESTAMPTZ,
    scraped_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    claimed_at TIMESTAMPTZ,
    status VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'done', 'failed')),
    retry_count INT NOT NULL DEFAULT 0,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_raw_status_scraped ON raw_articles(status, scraped_at);
CREATE INDEX IF NOT EXISTS idx_raw_source_published ON raw_articles(source, published_at DESC);

CREATE TABLE IF NOT EXISTS enriched_insights (
    article_id BIGINT PRIMARY KEY REFERENCES raw_articles(id) ON DELETE CASCADE,
    sentiment_label VARCHAR(16) NOT NULL CHECK (sentiment_label IN ('positive', 'negative', 'neutral')),
    sentiment_score REAL NOT NULL,
    sentiment_probs JSONB NOT NULL,
    entities JSONB NOT NULL DEFAULT '[]',
    keywords TEXT[] NOT NULL DEFAULT '{}',
    embedding vector(768) NOT NULL,
    inference_ms REAL NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_enriched_embedding_hnsw
    ON enriched_insights USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX IF NOT EXISTS idx_enriched_entities_gin
    ON enriched_insights USING gin (entities jsonb_path_ops);

CREATE OR REPLACE FUNCTION search_document_length(document tsvector)
RETURNS integer LANGUAGE SQL IMMUTABLE PARALLEL SAFE AS $$
    SELECT COALESCE(sum(cardinality(positions)), 0)::integer FROM unnest(document)
$$;

ALTER TABLE raw_articles ADD COLUMN IF NOT EXISTS search_tsv tsvector
    GENERATED ALWAYS AS (to_tsvector('english', coalesce(title, '') || ' ' || coalesce(body, ''))) STORED;
ALTER TABLE raw_articles ADD COLUMN IF NOT EXISTS search_length integer
    GENERATED ALWAYS AS (search_document_length(to_tsvector('english', coalesce(title, '') || ' ' || coalesce(body, '')))) STORED;
CREATE INDEX IF NOT EXISTS idx_raw_search_tsv ON raw_articles USING gin (search_tsv);
CREATE TABLE IF NOT EXISTS chat_threads (
    id UUID PRIMARY KEY,
    title TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT 'news' CHECK (domain IN ('news', 'research')),
    pinned BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE chat_threads ADD COLUMN IF NOT EXISTS domain TEXT NOT NULL DEFAULT 'news';
CREATE INDEX IF NOT EXISTS idx_chat_threads_domain_recent ON chat_threads(domain, pinned DESC, updated_at DESC);
CREATE TABLE IF NOT EXISTS chat_messages (
    id UUID PRIMARY KEY,
    thread_id UUID NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    payload JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_messages_thread ON chat_messages(thread_id, created_at);
CREATE INDEX IF NOT EXISTS idx_chat_threads_recent ON chat_threads(pinned DESC, updated_at DESC);
ALTER TABLE raw_articles
    ADD COLUMN IF NOT EXISTS domain TEXT NOT NULL DEFAULT 'news' CHECK (domain IN ('news', 'research')),
    ADD COLUMN IF NOT EXISTS authors TEXT,
    ADD COLUMN IF NOT EXISTS publication_year INT,
    ADD COLUMN IF NOT EXISTS study_type TEXT,
    ADD COLUMN IF NOT EXISTS journal TEXT,
    ADD COLUMN IF NOT EXISTS doi TEXT;
CREATE INDEX IF NOT EXISTS idx_raw_domain ON raw_articles(domain, id);
