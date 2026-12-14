CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE raw_articles (
 id BIGSERIAL PRIMARY KEY, source VARCHAR(64) NOT NULL, external_id VARCHAR(255) UNIQUE NOT NULL,
 url TEXT NOT NULL, title TEXT NOT NULL, body TEXT, author VARCHAR(128), published_at TIMESTAMPTZ,
 scraped_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), claimed_at TIMESTAMPTZ,
 status VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','processing','done','failed')),
 retry_count INT NOT NULL DEFAULT 0, error_message TEXT);
CREATE INDEX ON raw_articles(status,scraped_at);
CREATE INDEX ON raw_articles(source,published_at DESC);
CREATE TABLE enriched_insights (
 article_id BIGINT PRIMARY KEY REFERENCES raw_articles(id) ON DELETE CASCADE,
 sentiment_label VARCHAR(16) NOT NULL CHECK(sentiment_label IN ('positive','negative','neutral')),
 sentiment_score REAL NOT NULL, sentiment_probs JSONB NOT NULL, entities JSONB NOT NULL DEFAULT '[]',
 keywords TEXT[] NOT NULL DEFAULT '{}', embedding vector(768) NOT NULL,
 inference_ms REAL NOT NULL, processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX idx_enriched_embedding_hnsw ON enriched_insights USING hnsw(embedding vector_cosine_ops) WITH(m=16,ef_construction=64);
CREATE INDEX ON enriched_insights USING gin(entities jsonb_path_ops);
