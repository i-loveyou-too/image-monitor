CREATE TABLE IF NOT EXISTS upload_batches (
    id VARCHAR PRIMARY KEY,
    original_filename VARCHAR NOT NULL,
    total_rows INTEGER NOT NULL DEFAULT 0,
    valid_rows INTEGER NOT NULL DEFAULT 0,
    duplicate_rows INTEGER NOT NULL DEFAULT 0,
    invalid_rows INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP
);

ALTER TABLE sellers ADD COLUMN IF NOT EXISTS upload_batch_id VARCHAR;
ALTER TABLE sellers ADD COLUMN IF NOT EXISTS source_image_url TEXT;
ALTER TABLE sellers ADD COLUMN IF NOT EXISTS source_detection VARCHAR;
ALTER TABLE sellers ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP;
