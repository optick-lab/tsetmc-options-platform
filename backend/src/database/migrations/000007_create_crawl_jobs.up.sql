CREATE TABLE IF NOT EXISTS crawl_jobs (
    id BIGSERIAL PRIMARY KEY,
    kind TEXT NOT NULL,
    ins_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_crawl_jobs_kind_ins_date UNIQUE (kind, ins_code, trade_date),
    CONSTRAINT ck_crawl_jobs_status CHECK (status IN ('pending', 'done', 'skipped', 'empty', 'error'))
);

CREATE INDEX IF NOT EXISTS idx_crawl_jobs_pending
    ON crawl_jobs (trade_date DESC, id)
    WHERE kind = 'tick' AND status = 'pending';
