-- =====================================================
-- ISP CRM Bot — Initial Migration
-- Supabase (PostgreSQL)
-- Timezone: Europe/Kyiv
-- =====================================================

-- Включаем часовой пояс
SET timezone = 'Europe/Kyiv';


-- ─────────────────────────────────────────────────────
-- Таблица операторов (пользователи бота)
-- ─────────────────────────────────────────────────────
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

CREATE INDEX idx_operators_telegram_id ON operators(telegram_id);
CREATE INDEX idx_operators_role ON operators(role);


-- ─────────────────────────────────────────────────────
-- Таблица абонентов (карточки)
-- ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS subscribers (
    id SERIAL PRIMARY KEY,
    phone TEXT NOT NULL,
    name TEXT,
    address TEXT,
    description TEXT,                      -- свободное описание (что хотел, проблема и т.д.)
    operator_id INTEGER NOT NULL REFERENCES operators(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    close_reason TEXT,                    -- 'dozvon_zayavka', 'dozvon_otkaz', 'nedozvon_3'
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at TIMESTAMPTZ
);

CREATE INDEX idx_subscribers_operator_id ON subscribers(operator_id);
CREATE INDEX idx_subscribers_status ON subscribers(status);
CREATE INDEX idx_subscribers_created_at ON subscribers(created_at);
CREATE INDEX idx_subscribers_phone ON subscribers(phone);


-- ─────────────────────────────────────────────────────
-- Таблица попыток дозвона (история)
-- ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS call_attempts (
    id SERIAL PRIMARY KEY,
    subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
    operator_id INTEGER NOT NULL REFERENCES operators(id) ON DELETE RESTRICT,
    result TEXT NOT NULL,
    comment TEXT,
    next_reminder_at TIMESTAMPTZ,          -- nullable, заполняется если нужен повтор
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_call_attempts_subscriber_id ON call_attempts(subscriber_id);
CREATE INDEX idx_call_attempts_operator_id ON call_attempts(operator_id);
CREATE INDEX idx_call_attempts_result ON call_attempts(result);
CREATE INDEX idx_call_attempts_created_at ON call_attempts(created_at);


-- ─────────────────────────────────────────────────────
-- Таблица для APScheduler jobs (напоминания)
-- Хранит metadata о запланированных напоминаниях
-- ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS scheduler_jobs (
    id TEXT PRIMARY KEY,                   -- job_id из APScheduler
    subscriber_id INTEGER REFERENCES subscribers(id) ON DELETE CASCADE,
    operator_id INTEGER NOT NULL REFERENCES operators(id) ON DELETE RESTRICT,
    next_run_time TIMESTAMPTZ NOT NULL,
    job_state BYTEA,                        -- сериализованное состояние job
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_scheduler_jobs_next_run ON scheduler_jobs(next_run_time);
CREATE INDEX idx_scheduler_jobs_operator_id ON scheduler_jobs(operator_id);


-- ─────────────────────────────────────────────────────
-- Триггеры для updated_at
-- ─────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_operators_updated_at
    BEFORE UPDATE ON operators
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_subscribers_updated_at
    BEFORE UPDATE ON subscribers
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_scheduler_jobs_updated_at
    BEFORE UPDATE ON scheduler_jobs
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();


-- =====================================================
-- Начальные данные
-- =====================================================

-- Добавить своего Telegram ID как админа (замените на свой)
-- INSERT INTO operators (telegram_id, username, role)
-- VALUES (YOUR_TELEGRAM_ID, 'your_username', 'admin');
