import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from config.business import ACTIVE_SCENARIO
from database.database import get_stats_by_operator

from app.shared.access import check_access
from app.shared.formatting import format_stats_block

logger = logging.getLogger(__name__)
router = Router()


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    allowed, operator = await check_access(message)
    if not allowed:
        return

    try:
        stats = await get_stats_by_operator()

        text = f"{ACTIVE_SCENARIO.text('stats.title')}\n\n"
        text += f"{ACTIVE_SCENARIO.text('stats.total', count=stats.get('total_count', 0))}\n"
        text += format_stats_block(stats)
        text += "\n"
        text += f"{ACTIVE_SCENARIO.text('stats.created_today', count=stats.get('today_count', 0))}\n"
        text += f"{ACTIVE_SCENARIO.text('stats.closed_today', count=stats.get('closed_today', 0))}\n"

        await message.answer(text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Stats failed: {e}")
        await message.answer(ACTIVE_SCENARIO.text("error.generic", error=e))


@router.message(F.text == ACTIVE_SCENARIO.menu("stats"))
async def cmd_stats_button(message: Message):
    await cmd_stats(message)
