"""
Database module — asyncpg connection pool для Supabase.
"""
import os
import logging
from contextlib import asynccontextmanager
from typing import Optional, AsyncIterator
from dataclasses import dataclass

import asyncpg
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
load_dotenv()

BOT_TELEGRAM_ID: Optional[int] = None

LAST_CALL_ATTEMPT_JOIN = """
LEFT JOIN (
    SELECT
        subscriber_id,
        result as last_result,
        created_at as last_attempt_at,
        next_reminder_at,
        COUNT(*) OVER (PARTITION BY subscriber_id) as call_count
    FROM (
        SELECT
            subscriber_id,
            result,
            created_at,
            next_reminder_at,
            ROW_NUMBER() OVER (PARTITION BY subscriber_id ORDER BY created_at DESC) as rn
        FROM call_attempts
    ) ranked
    WHERE rn = 1
) ca ON ca.subscriber_id = s.id
"""


def set_bot_telegram_id(bot_id: int) -> None:
    """Установить Telegram ID бота для защиты от саморегистрации."""
    global BOT_TELEGRAM_ID
    BOT_TELEGRAM_ID = bot_id


@dataclass
class DatabaseConfig:
    host: str
    port: int
    database: str
    user: str
    password: str


def _parse_supabase_key(key: str) -> dict:
    """
    Парсим SUPABASE_KEY в формате:
    sb_publishable_xxxxx
    На локальном Supabase это просто пароль для postgres.
    Для прода — нужен connection string из Supabase dashboard.
    """
    return {
        "host": os.getenv("DB_HOST", ""),
        "port": int(os.getenv("DB_PORT", 5432)),
        "database": os.getenv("DB_NAME", "postgres"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": key,
    }


class Database:
    """Синглтон для управления пулом соединений asyncpg."""

    _pool: Optional[asyncpg.Pool] = None
    _config: Optional[DatabaseConfig] = None

    @classmethod
    def get_config(cls) -> DatabaseConfig:
        """Получаем конфиг из .env или SUPABASE_KEY."""
        if cls._config is None:
            supabase_key = os.getenv("SUPABASE_KEY", "")
            db_url = os.getenv("DATABASE_URL", "")

            if db_url:
                # DATABASE_URL = postgresql://user:password@host:port/db
                cls._config = cls._parse_url(db_url)
            elif supabase_key:
                cls._config = _parse_supabase_key(supabase_key)
            else:
                raise ValueError("Neither DATABASE_URL nor SUPABASE_KEY is set")

        return cls._config

    @staticmethod
    def _parse_url(url: str) -> DatabaseConfig:
        """Парсим postgresql:// URL."""
        import urllib.parse

        parsed = urllib.parse.urlparse(url)
        return DatabaseConfig(
            host=parsed.hostname or "localhost",
            port=parsed.port or 5432,
            database=parsed.path.lstrip("/") or "postgres",
            user=parsed.username or "postgres",
            password=parsed.password or "",
        )

    @classmethod
    async def connect(cls) -> asyncpg.Pool:
        """Создаём пул соединений."""
        if cls._pool is None:
            config = cls.get_config()
            logger.info(f"Connecting to database: {config.host}:{config.port}/{config.database}")

            cls._pool = await asyncpg.create_pool(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.user,
                password=config.password,
                min_size=1,
                max_size=5,
                command_timeout=60,
                statement_cache_size=0,
            )
            logger.info("✅ Database pool created")

        return cls._pool

    @classmethod
    async def disconnect(cls) -> None:
        """Закрываем пул."""
        if cls._pool is not None:
            await cls._pool.close()
            cls._pool = None
            logger.info("Database pool closed")

    @classmethod
    @asynccontextmanager
    async def acquire(cls) -> AsyncIterator[asyncpg.Connection]:
        """
        Контекстный менеджер для получения соединения из пула.

        Использование:
            async with Database.acquire() as conn:
                result = await conn.fetch("SELECT * FROM operators")
        """
        pool = await cls.connect()
        async with pool.acquire() as connection:
            yield connection

    @classmethod
    async def fetch(cls, query: str, *args) -> list[asyncpg.Record]:
        """Выполнить SELECT и вернуть список записей."""
        async with cls.acquire() as conn:
            return await conn.fetch(query, *args)

    @classmethod
    async def fetchrow(cls, query: str, *args) -> Optional[asyncpg.Record]:
        """Выполнить SELECT и вернуть одну запись или None."""
        async with cls.acquire() as conn:
            return await conn.fetchrow(query, *args)

    @classmethod
    async def execute(cls, query: str, *args) -> str:
        """Выполнить INSERT/UPDATE/DELETE и вернуть статус."""
        async with cls.acquire() as conn:
            return await conn.execute(query, *args)

    @classmethod
    async def fetchval(cls, query: str, *args):
        """Выполнить SELECT и вернуть одно значение."""
        async with cls.acquire() as conn:
            return await conn.fetchval(query, *args)


# ─────────────────────────────────────────────────────
# Repository-функции для работы с данными
# ─────────────────────────────────────────────────────

async def get_or_create_operator(telegram_id: int, username: str = None,
                                 first_name: str = None, last_name: str = None) -> asyncpg.Record:
    """Найти оператора или создать нового. Бот не может регистрироваться."""
    logger.info(f"get_or_create_operator called: telegram_id={telegram_id}, BOT_TELEGRAM_ID={BOT_TELEGRAM_ID}")
    if BOT_TELEGRAM_ID and telegram_id == BOT_TELEGRAM_ID:
        logger.error(f"Bot registration blocked: {telegram_id} == {BOT_TELEGRAM_ID}")
        raise ValueError("Bot cannot register as operator")

    operator = await Database.fetchrow(
        "SELECT * FROM operators WHERE telegram_id = $1", telegram_id
    )
    if operator:
        return operator

    operator = await Database.fetchrow(
        """
        INSERT INTO operators (telegram_id, username, first_name, last_name, role)
        VALUES ($1, $2, $3, $4, 'operator')
        ON CONFLICT (telegram_id) DO UPDATE SET
            username = EXCLUDED.username,
            first_name = EXCLUDED.first_name,
            last_name = EXCLUDED.last_name
        RETURNING *
        """,
        telegram_id, username, first_name, last_name
    )
    return operator


async def create_subscriber(operator_id: int, phone: str, name: str,
                            address: str, description: str = None,
                            original_text: str = None) -> int:
    """Создать карточку абонента. Возвращает subscriber_id."""
    row = await Database.fetchrow(
        """
        INSERT INTO subscribers (operator_id, phone, name, address, description, original_text)
        VALUES ($1, $2, $3, $4, $5, $6)
        RETURNING id
        """,
        operator_id, phone, name, address, description, original_text
    )
    return row["id"]


async def close_subscriber(subscriber_id: int, reason: str, request_number: str = None) -> None:
    """Закрыть карточку абонента."""
    await Database.execute(
        """
        UPDATE subscribers
        SET status = 'closed', close_reason = $2, closed_at = NOW(), request_number = $3
        WHERE id = $1
        """,
        subscriber_id, reason, request_number
    )


async def update_subscriber(subscriber_id: int, phone: str = None,
                            name: str = None, address: str = None,
                            description: str = None,
                            original_text: str = None) -> None:
    """Обновить данные карточки абонента."""
    fields = []
    values = []
    if phone is not None:
        fields.append("phone = $" + str(len(values) + 2))
        values.append(phone)
    if name is not None:
        fields.append("name = $" + str(len(values) + 2))
        values.append(name)
    if address is not None:
        fields.append("address = $" + str(len(values) + 2))
        values.append(address)
    if description is not None:
        fields.append("description = $" + str(len(values) + 2))
        values.append(description)
    if original_text is not None:
        fields.append("original_text = $" + str(len(values) + 2))
        values.append(original_text)
    if not fields:
        return
    sql = f"UPDATE subscribers SET {', '.join(fields)} WHERE id = $1"
    await Database.execute(sql, subscriber_id, *values)


async def delete_subscriber(subscriber_id: int) -> None:
    """Удалить карточку абонента и все связанные записи."""
    await Database.execute(
        "DELETE FROM subscribers WHERE id = $1",
        subscriber_id
    )


async def transfer_subscriber(subscriber_id: int, new_operator_id: int) -> None:
    """Передать карточку другому оператору."""
    await Database.execute(
        "UPDATE subscribers SET operator_id = $1 WHERE id = $2",
        new_operator_id, subscriber_id
    )


async def create_call_attempt(subscriber_id: int, operator_id: int,
                               result: str, comment: str = None,
                               next_reminder_at=None) -> int:
    """Создать запись о попытке дозвона."""
    row = await Database.fetchrow(
        """
        INSERT INTO call_attempts (subscriber_id, operator_id, result, comment, next_reminder_at)
        VALUES ($1, $2, $3, $4, $5)
        RETURNING id
        """,
        subscriber_id, operator_id, result, comment, next_reminder_at
    )
    return row["id"]


async def get_subscriber(subscriber_id: int) -> Optional[asyncpg.Record]:
    """Получить карточку абонента."""
    return await Database.fetchrow(
        "SELECT * FROM subscribers WHERE id = $1", subscriber_id
    )


async def get_subscriber_detail(subscriber_id: int) -> Optional[asyncpg.Record]:
    """Получить карточку абонента с последним результатом звонка и временем напоминания."""
    return await Database.fetchrow(
        f"""
        SELECT s.*, ca.last_result, ca.last_attempt_at, ca.next_reminder_at, ca.call_count
        FROM subscribers s
        {LAST_CALL_ATTEMPT_JOIN}
        WHERE s.id = $1
        """,
        subscriber_id
    )


async def get_open_subscribers_by_operator(operator_id: int) -> list[asyncpg.Record]:
    """Получить все открытые карточки оператора."""
    return await Database.fetch(
        """
        SELECT s.*, u.username as operator_username
        FROM subscribers s
        JOIN operators u ON u.id = s.operator_id
        WHERE s.operator_id = $1 AND s.status = 'open'
        ORDER BY s.created_at DESC
        """,
        operator_id
    )


async def get_all_operators() -> list[asyncpg.Record]:
    """Получить всех операторов (для админки)."""
    return await Database.fetch(
        "SELECT * FROM operators WHERE is_active = TRUE ORDER BY created_at"
    )


async def get_subscribers_with_last_result(operator_id: int, status: str = 'open') -> list[asyncpg.Record]:
    """Получить карточки оператора с информацией о последней попытке дозвона."""
    return await Database.fetch(
        f"""
        SELECT 
            s.*,
            ca.last_result,
            ca.last_attempt_at,
            ca.next_reminder_at,
            ca.call_count
        FROM subscribers s
        {LAST_CALL_ATTEMPT_JOIN}
        WHERE s.operator_id = $1 AND s.status = $2
        ORDER BY COALESCE(ca.next_reminder_at, s.created_at) DESC
        """,
        operator_id, status
    )


async def get_closed_subscribers_by_operator(operator_id: int) -> list[asyncpg.Record]:
    """Получить закрытые карточки оператора (для архива) с последней попыткой."""
    return await Database.fetch(
        f"""
        SELECT
            s.*,
            ca.last_result,
            ca.last_attempt_at,
            ca.next_reminder_at,
            ca.call_count
        FROM subscribers s
        {LAST_CALL_ATTEMPT_JOIN}
        WHERE s.operator_id = $1 AND s.status = 'closed'
        ORDER BY s.closed_at DESC
        """,
        operator_id
    )


async def get_all_closed_subscribers_with_operators() -> list[asyncpg.Record]:
    """Получить все закрытые карточки всех операторов для архива."""
    return await Database.fetch(
        f"""
        SELECT
            s.*,
            o.username as operator_username,
            o.first_name as operator_first_name,
            o.last_name as operator_last_name,
            ca.last_result,
            ca.last_attempt_at,
            ca.next_reminder_at,
            ca.call_count
        FROM subscribers s
        JOIN operators o ON o.id = s.operator_id
        {LAST_CALL_ATTEMPT_JOIN}
        WHERE s.status = 'closed'
        ORDER BY o.username, s.closed_at DESC
        """
    )


async def get_all_subscribers_with_operators() -> list[asyncpg.Record]:
    """Получить все карточки всех операторов для экспорта."""
    return await Database.fetch(
        f"""
        SELECT
            s.*,
            o.username as operator_username,
            o.first_name as operator_first_name,
            o.last_name as operator_last_name,
            ca.last_result,
            ca.last_attempt_at,
            ca.next_reminder_at,
            ca.call_count
        FROM subscribers s
        JOIN operators o ON o.id = s.operator_id
        {LAST_CALL_ATTEMPT_JOIN}
        ORDER BY o.username, s.closed_at DESC NULLS LAST, s.created_at DESC
        """
    )


async def get_call_history_for_subscriber(subscriber_id: int) -> list[asyncpg.Record]:
    """Получить всю историю звонков по карточке."""
    return await Database.fetch(
        """
        SELECT 
            ca.*,
            o.username as operator_username
        FROM call_attempts ca
        JOIN operators o ON o.id = ca.operator_id
        WHERE ca.subscriber_id = $1
        ORDER BY ca.created_at DESC
        """,
        subscriber_id
    )


async def get_stats_by_operator(operator_id: int = None) -> dict:
    """
    Статистика по оператору (или общая).
    Возвращает dict с counts по статусам и результатам.
    """
    where_clause = "WHERE s.operator_id = $1" if operator_id else ""
    args = [operator_id] if operator_id else []

    rows = await Database.fetch(
        f"""
        SELECT
            COUNT(*) FILTER (WHERE s.status = 'open') as open_count,
            COUNT(*) FILTER (WHERE s.status = 'closed' AND s.close_reason = 'dozvon_zayavka') as dozvon_zayavka_count,
            COUNT(*) FILTER (WHERE s.status = 'closed' AND s.close_reason = 'dozvon_otkaz') as dozvon_otkaz_count,
            COUNT(*) FILTER (WHERE s.status = 'closed' AND s.close_reason = 'nedozvon_3') as nedozvon_3_count,
            COUNT(*) as total_count,
            COUNT(*) FILTER (WHERE DATE(s.created_at) = CURRENT_DATE) as today_count,
            COUNT(*) FILTER (WHERE s.status = 'closed' AND DATE(s.closed_at) = CURRENT_DATE) as closed_today
        FROM subscribers s
        {where_clause}
        """,
        *args
    )
    stats = dict(rows[0]) if rows else {}

    close_reason_rows = await Database.fetch(
        f"""
        SELECT s.close_reason, COUNT(*) as count
        FROM subscribers s
        {where_clause}
        {"AND" if where_clause else "WHERE"} s.status = 'closed'
          AND s.close_reason IS NOT NULL
        GROUP BY s.close_reason
        """,
        *args
    )
    stats["close_reason_counts"] = {
        row["close_reason"]: row["count"]
        for row in close_reason_rows
    }
    return stats
