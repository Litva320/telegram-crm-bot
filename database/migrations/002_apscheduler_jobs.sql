-- =====================================================
-- ISP CRM Bot — APScheduler Jobs Table
-- Correct schema for APScheduler SQLAlchemyJobStore
-- =====================================================

DROP TABLE IF EXISTS apscheduler_jobs CASCADE;

CREATE TABLE apscheduler_jobs (
    id VARCHAR(255) PRIMARY KEY,
    next_run_time DOUBLE PRECISION,
    job_state BYTEA,
    coalesce BOOLEAN NOT NULL DEFAULT TRUE,
    expires TIMESTAMPTZ,
    max_instances INTEGER,
    misfire_grace_time BIGINT
);

CREATE INDEX idx_apscheduler_jobs_next_run ON apscheduler_jobs(next_run_time);
