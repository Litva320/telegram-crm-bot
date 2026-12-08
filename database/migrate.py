"""
Миграция базы данных — выполняется один раз.
Запустить: python database/migrate.py
"""
import asyncio
import asyncpg
import os
from dotenv import load_dotenv

load_dotenv()

MIGRATION_SQL = """
-- =====================================================
-- ISP CRM Bot — Initial Migration
-- =====================================================

SET timezone = 'Europe/Kyiv';

-- Таблица операторов
CREATE TABLE IF NOT EXISTS operators (
    id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    role TEXT NOT NULL DEFAULT 'operator' CHECK (role IN ('operator', 'admin')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_operators_telegram_id ON operators(telegram_id);
CREATE INDEX IF NOT EXISTS idx_operators_role ON operators(role);

-- Таблица абонентов
CREATE TABLE IF NOT EXISTS subscribers (
    id SERIAL PRIMARY KEY,
    phone TEXT NOT NULL,
    name TEXT,
    address TEXT,
    description TEXT,
    operator_id INTEGER NOT NULL REFERENCES operators(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    close_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_subscribers_operator_id ON subscribers(operator_id);
CREATE INDEX IF NOT EXISTS idx_subscribers_status ON subscribers(status);
CREATE INDEX IF NOT EXISTS idx_subscribers_created_at ON subscribers(created_at);

-- Таблица попыток дозвона
CREATE TABLE IF NOT EXISTS call_attempts (
    id SERIAL PRIMARY KEY,
    subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
    operator_id INTEGER NOT NULL REFERENCES operators(id) ON DELETE RESTRICT,
    result TEXT NOT NULL,
    comment TEXT,
    next_reminder_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_call_attempts_subscriber_id ON call_attempts(subscriber_id);
CREATE INDEX IF NOT EXISTS idx_call_attempts_operator_id ON call_attempts(operator_id);
CREATE INDEX IF NOT EXISTS idx_call_attempts_result ON call_attempts(result);

-- Таблица для APScheduler jobs
CREATE TABLE IF NOT EXISTS apscheduler_jobs (
    id TEXT PRIMARY KEY,
    next_run_time DOUBLE PRECISION,
    job_state BYTEA,
    job_kwargs BYTEA,
    job_trigger BYTEA,
    job_name TEXT,
    job_id TEXT,
    expires TIMESTAMPTZ,
    max_instances INTEGER,
    misfire_grace_time BIGINT,
    coalesce BOOLEAN NOT NULL,
    scenario TEXT
);

CREATE INDEX IF NOT EXISTS idx_apscheduler_jobs_next_run ON apscheduler_jobs(next_run_time);

-- Триггер для updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS update_operators_updated_at ON operators;
CREATE TRIGGER update_operators_updated_at
    BEFORE UPDATE ON operators
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_subscribers_updated_at ON subscribers;
CREATE TRIGGER update_subscribers_updated_at
    BEFORE UPDATE ON subscribers
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
"""


async def run_migration():
    supabase_key = os.getenv("SUPABASE_KEY", "")
    host = os.getenv("DB_HOST", "")
    port = int(os.getenv("DB_PORT", 5432))
    database = os.getenv("DB_NAME", "postgres")
    user = os.getenv("DB_USER", "postgres")

    print(f"Connecting to {host}:{port}/{database}...")

    conn = await asyncpg.connect(
        host=host,
        port=port,
        database=database,
        user=user,
        password=supabase_key,
        ssl="require"
    )

    print("Executing migration...")
    await conn.execute(MIGRATION_SQL)

    print("✅ Migration completed successfully!")
    await conn.close()


if __name__ == "__main__":
    asyncio.run(run_migration())
