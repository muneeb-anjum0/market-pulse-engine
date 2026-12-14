"""Idempotent full-text schema shared by startup migration and tests."""
SEARCH_SCHEMA = """
CREATE OR REPLACE FUNCTION search_document_length(document tsvector)
RETURNS integer LANGUAGE SQL IMMUTABLE PARALLEL SAFE AS $$
    SELECT COALESCE(sum(cardinality(positions)),0)::integer FROM unnest(document)
$$;
ALTER TABLE raw_articles ADD COLUMN IF NOT EXISTS search_tsv tsvector
GENERATED ALWAYS AS (to_tsvector('english',coalesce(title,'') || ' ' || coalesce(body,''))) STORED;
ALTER TABLE raw_articles ADD COLUMN IF NOT EXISTS search_length integer
GENERATED ALWAYS AS (search_document_length(to_tsvector('english',coalesce(title,'') || ' ' || coalesce(body,'')))) STORED;
CREATE INDEX IF NOT EXISTS idx_raw_search_tsv ON raw_articles USING gin(search_tsv);
"""
