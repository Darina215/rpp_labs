CREATE TABLE IF NOT EXISTS counters (
    name  VARCHAR(50) PRIMARY KEY,
    value INTEGER NOT NULL DEFAULT 0
);
INSERT INTO counters (name, value) VALUES ('visits', 0)
ON CONFLICT (name) DO NOTHING;

CREATE TABLE IF NOT EXISTS job_runs (
    slot        BIGINT PRIMARY KEY,
    instance_id VARCHAR(50) NOT NULL,
    started_at  TIMESTAMP NOT NULL DEFAULT NOW()
);