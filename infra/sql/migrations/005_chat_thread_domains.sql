ALTER TABLE chat_threads
    ADD COLUMN IF NOT EXISTS domain TEXT NOT NULL DEFAULT 'news';

UPDATE chat_threads SET domain = 'news' WHERE domain IS NULL OR domain NOT IN ('news', 'research');

ALTER TABLE chat_threads
    ALTER COLUMN domain SET DEFAULT 'news',
    ALTER COLUMN domain SET NOT NULL;

DO $$ BEGIN
    ALTER TABLE chat_threads ADD CONSTRAINT chat_threads_domain_check CHECK (domain IN ('news', 'research'));
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

CREATE INDEX IF NOT EXISTS idx_chat_threads_domain_recent
    ON chat_threads(domain, pinned DESC, updated_at DESC);
