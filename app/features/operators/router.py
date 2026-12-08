import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from config.business import ACTIVE_SCENARIO
from database.database import get_or_create_operator
from keyboards.reply import get_admin_keyboard, get_operator_keyboard

from app.shared.access import check_access, is_admin

logger = logging.getLogger(__name__)
router = Router()


@router.message(Command("start"))
async def cmd_start(message: Message):
    allowed, operator = await check_access(message)
    if not allowed:
        return await message.answer(ACTIVE_SCENARIO.text("access.database_error"))

    role_emoji = "👑" if is_admin(operator) else "👤"
    keyboard = get_admin_keyboard() if is_admin(operator) else get_operator_keyboard()
    await message.answer(
        ACTIVE_SCENARIO.text(
            "operator.welcome",
            role_emoji=role_emoji,
            name=operator["first_name"] or message.from_user.username,
            role=operator["role"],
        ),
        parse_mode="HTML",
        reply_markup=keyboard,
    )


@router.message(F.text == ACTIVE_SCENARIO.menu("start"))
async def cmd_start_button(message: Message):
    await cmd_start(message)


@router.message(Command("register"))
async def cmd_register(message: Message):
    try:
        operator = await get_or_create_operator(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
        )
        await message.answer(
            ACTIVE_SCENARIO.text(
                "operator.registered",
                telegram_id=operator["telegram_id"],
                username=operator["username"] or ACTIVE_SCENARIO.text("operator.username_missing"),
                role=operator["role"],
            ),
            parse_mode="HTML",
        )
    except Exception as e:
        logger.error(f"Registration failed: {e}")
        await message.answer(ACTIVE_SCENARIO.text("error.generic", error=e))
