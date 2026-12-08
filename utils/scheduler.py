"""
Планировщик напоминаний на базе APScheduler.
Jobs хранятся в Supabase (через同步ный asyncpg connection).
Используется timezone активного бизнес-сценария для всех дат.
"""
import html
import logging
import pickle
import uuid
from datetime import datetime, timedelta
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR, EVENT_JOB_MISSED
from aiogram import Bot

from database.database import Database
from config.business import ACTIVE_SCENARIO

logger = logging.getLogger(__name__)

BUSINESS_TZ = ACTIVE_SCENARIO.timezone_obj

_scheduler: Optional[AsyncIOScheduler] = None
_bot: Optional[Bot] = None


def get_business_now() -> datetime:
    """Текущее время в timezone активного сценария."""
    return datetime.now(BUSINESS_TZ)


def to_business_tz(dt: datetime) -> datetime:
    """Конвертировать naive datetime в timezone активного сценария."""
    if dt.tzinfo is None:
        return BUSINESS_TZ.localize(dt)
    return dt.astimezone(BUSINESS_TZ)


class SupabaseJobStore(SQLAlchemyJobStore):
    """
    Кастомный JobStore на базе SQLAlchemy.
    Использует синхронный asyncpg connection для хранения jobs в Supabase.
    """

    def __init__(self, **kwargs):
        import os
        from dotenv import load_dotenv
        load_dotenv()

        db_url = os.getenv("DATABASE_URL", "")

        if db_url:
            db_url = db_url.split("?")[0]

        if not db_url:
            supabase_key = os.getenv("SUPABASE_KEY", "")
            host = os.getenv("DB_HOST", "")
            port = os.getenv("DB_PORT", "5432")
            database = os.getenv("DB_NAME", "postgres")
            user = os.getenv("DB_USER", "postgres")
            db_url = f"postgresql://{user}:{supabase_key}@{host}:{port}/{database}"

        super().__init__(
            url=db_url,
            **kwargs
        )
        logger.info("✅ SupabaseJobStore initialized")


def init_scheduler(bot: Bot) -> None:
    """Инициализировать APScheduler с Supabase job store."""
    global _scheduler, _bot
    _bot = bot

    jobstores = {
        "default": SupabaseJobStore(
            tablename="apscheduler_jobs"
        )
    }

    job_defaults = {
        "coalesce": True,
        "max_instances": 1,
        "misfire_grace_time": 3600
    }

    _scheduler = AsyncIOScheduler(
        jobstores=jobstores,
        job_defaults=job_defaults,
        timezone=str(BUSINESS_TZ)
    )

    _scheduler.add_listener(
        _on_job_executed,
        EVENT_JOB_EXECUTED | EVENT_JOB_ERROR | EVENT_JOB_MISSED
    )

    _scheduler.start()
    logger.info("✅ APScheduler started with Supabase job store")


def _on_job_executed(event):
    """Callback после выполнения job. Логируем результат."""
    if event.exception:
        logger.error(f"Job {event.job_id} failed: {event.exception}")
    elif event.code == EVENT_JOB_MISSED:
        logger.warning(f"Job {event.job_id} was missed")
    else:
        logger.info(f"Job {event.job_id} executed successfully")


async def send_reminder_job(job_id: str, chat_id: int, subscriber_id: int,
                            original_text: str):
    """
    Job-функция: отправить напоминание оператору.
    После отправки job удаляется из scheduler.
    original_text — свободный текст, введённый оператором.
    """
    from keyboards.inline import get_result_keyboard
    from database.database import get_subscriber_detail
    from app.shared.formatting import format_status_line

    status_line = ""
    try:
        detail = await get_subscriber_detail(subscriber_id)
        if detail:
            status_line = format_status_line(detail) + "\n"
    except Exception as e:
        logger.warning(f"Could not fetch subscriber detail for reminder: {e}")

    safe_text = html.escape(str(original_text)) if original_text else "—"
    text = (
        f"{ACTIVE_SCENARIO.text('reminder.title')}\n\n"
        f"{status_line}"
        f"{ACTIVE_SCENARIO.text('reminder.info')}\n{safe_text}\n\n"
        f"{ACTIVE_SCENARIO.text('reminder.pick_result')}"
    )

    if _bot is None:
        logger.error("Bot not initialized in scheduler")
        return

    try:
        await _bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode="HTML",
            reply_markup=get_result_keyboard(str(subscriber_id))
        )
        logger.info(f"Reminder sent to {chat_id} for subscriber {subscriber_id}")
    except Exception as e:
        logger.error(f"Failed to send reminder: {e}")


def schedule_reminder(chat_id: int, subscriber_id: int,
                      original_text: str, run_date: datetime) -> str:
    """
    Запланировать напоминание.
    run_date должен быть в timezone активного сценария.

    Returns:
        job_id если успешно, иначе None
    """
    if _scheduler is None:
        logger.error("Scheduler not initialized")
        return None

    run_date_business = to_business_tz(run_date)
    now = get_business_now()

    if run_date_business <= now:
        run_date_business = now + timedelta(seconds=10)
        logger.warning(f"Run date in past, rescheduled to {run_date_business}")

    job_id = f"reminder_{subscriber_id}_{uuid.uuid4().hex[:8]}"

    try:
        _scheduler.add_job(
            send_reminder_job,
            trigger="date",
            run_date=run_date_business,
            kwargs={
                "job_id": job_id,
                "chat_id": chat_id,
                "subscriber_id": subscriber_id,
                "original_text": original_text
            },
            id=job_id,
            replace_existing=False,
            misfire_grace_time=3600
        )
        logger.info(f"Scheduled reminder {job_id} for {run_date_business}")
        return job_id
    except Exception as e:
        logger.error(f"Failed to schedule reminder: {e}")
        return None


def cancel_reminder(job_id: str) -> bool:
    """Отменить запланированное напоминание."""
    if _scheduler is None:
        return False
    try:
        _scheduler.remove_job(job_id)
        logger.info(f"Cancelled reminder {job_id}")
        return True
    except Exception as e:
        logger.warning(f"Failed to cancel job {job_id}: {e}")
        return False


def cancel_existing_reminder(subscriber_id: int) -> int:
    """Отменить все запланированные напоминания для абонента. Возвращает количество отменённых."""
    if _scheduler is None:
        return 0
    prefix = f"reminder_{subscriber_id}_"
    cancelled = 0
    for job in _scheduler.get_jobs():
        if job.id.startswith(prefix):
            try:
                _scheduler.remove_job(job.id)
                logger.info(f"Cancelled existing reminder {job.id} for subscriber {subscriber_id}")
                cancelled += 1
            except Exception as e:
                logger.warning(f"Failed to cancel job {job.id}: {e}")
    return cancelled


def parse_datetime(preset_key: Optional[str] = None,
                   manual_text: Optional[str] = None) -> Optional[datetime]:
    """
    Парсинг даты/времени в timezone активного сценария.
    Поддерживаемые форматы:
      - '15.04.2026 14:30'
      - '15.04 14:30' (год текущий)
      - '14:30' (сегодня или завтра)
      - 'завтра 14:30'
    Пресеты: 'dt_1h', 'dt_1d', 'dt_3d', 'dt_1w'
    """
    now = get_business_now()

    if preset_key:
        preset_map = {
            preset.key: timedelta(**{preset.unit: preset.amount})
            for preset in ACTIVE_SCENARIO.datetime_presets
        }
        delta = preset_map.get(preset_key)
        if delta:
            return now + delta

    if manual_text:
        text = manual_text.strip().lower()

        if text.startswith("завтра"):
            time_part = text.replace("завтра", "").strip()
            try:
                t = datetime.strptime(time_part, "%H:%M").time()
                tomorrow = now.date() + timedelta(days=1)
                return BUSINESS_TZ.localize(datetime.combine(tomorrow, t))
            except ValueError:
                pass

        for fmt in ["%d.%m.%Y %H:%M", "%d/%m/%Y %H:%M", "%d.%m %H:%M"]:
            try:
                dt = datetime.strptime(manual_text.strip(), fmt)
                if "%Y" not in fmt:
                    dt = dt.replace(year=now.year)
                return BUSINESS_TZ.localize(dt)
            except ValueError:
                continue

        try:
            t = datetime.strptime(manual_text.strip(), "%H:%M").time()
            dt = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
            if dt <= now:
                dt += timedelta(days=1)
            return dt
        except ValueError:
            pass

    return None


def get_scheduler() -> Optional[AsyncIOScheduler]:
    return _scheduler
