ALTER TABLE raw_articles
    ADD COLUMN IF NOT EXISTS domain TEXT NOT NULL DEFAULT 'news' CHECK (domain IN ('news', 'research')),
    ADD COLUMN IF NOT EXISTS authors TEXT,
    ADD COLUMN IF NOT EXISTS publication_year INT,
    ADD COLUMN IF NOT EXISTS study_type TEXT,
    ADD COLUMN IF NOT EXISTS journal TEXT,
    ADD COLUMN IF NOT EXISTS doi TEXT;
CREATE INDEX IF NOT EXISTS idx_raw_domain ON raw_articles(domain, id);
