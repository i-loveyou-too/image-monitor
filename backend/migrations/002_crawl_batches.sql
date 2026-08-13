CREATE TABLE IF NOT EXISTS crawl_batches (
    id VARCHAR PRIMARY KEY,
    status VARCHAR NOT NULL DEFAULT 'queued',
    total_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    pending_count INTEGER NOT NULL DEFAULT 0,
    running_count INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    created_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS crawl_batch_items (
    id VARCHAR PRIMARY KEY,
    batch_id VARCHAR NOT NULL,
    target_id VARCHAR NOT NULL,
    order_index INTEGER NOT NULL,
    status VARCHAR NOT NULL DEFAULT 'pending',
    status_reason TEXT,
    crawl_job_id VARCHAR,
    started_at TIMESTAMP,
    finished_at TIMESTAMP
);
