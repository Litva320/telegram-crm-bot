from __future__ import annotations

import logging

from aiogram.types import CallbackQuery, Message

from config.business import ACTIVE_SCENARIO
from database.database import Database, get_or_create_operator

logger = logging.getLogger(__name__)


async def get_operator_from_message(message: Message) -> dict:
    user = message.from_user
    return await get_or_create_operator(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )


async def get_operator_from_callback(callback: CallbackQuery) -> dict:
    user = callback.from_user
    return await get_or_create_operator(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )


async def get_operator_by_telegram_id(telegram_id: int) -> dict:
    operator = await Database.fetchrow(
        "SELECT * FROM operators WHERE telegram_id = $1", telegram_id
    )
    if operator:
        return operator
    return await get_or_create_operator(telegram_id=telegram_id)


def is_admin(operator: dict) -> bool:
    return operator.get("role") == "admin"


def can_access_card(operator: dict, subscriber: dict) -> bool:
    return bool(operator and subscriber) and (
        subscriber["operator_id"] == operator["id"] or is_admin(operator)
    )


async def check_access(message: Message) -> tuple[bool, dict | None]:
    try:
        operator = await get_operator_from_message(message)
        return True, operator
    except Exception as e:
        logger.error(f"Access check failed: {e}")
        return False, None


async def require_admin_callback(callback: CallbackQuery) -> dict | None:
    operator = await get_operator_from_callback(callback)
    if not is_admin(operator):
        await callback.answer(ACTIVE_SCENARIO.text("access.admin_only"), show_alert=True)
        return None
    return operator


async def require_card_access_callback(
    callback: CallbackQuery,
    subscriber: dict,
    denied_text: str | None = None,
) -> dict | None:
    operator = await get_operator_from_callback(callback)
    if not can_access_card(operator, subscriber):
        denied_text = denied_text or ACTIVE_SCENARIO.text("access.card_denied")
        await callback.answer(denied_text, show_alert=True)
        return None
    return operator
