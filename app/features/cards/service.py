from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot

from config.business import ACTIVE_SCENARIO
from database.database import (
    Database,
    close_subscriber,
    create_call_attempt,
    create_subscriber,
    delete_subscriber,
    get_all_operators,
    get_subscriber,
    get_subscriber_detail,
    transfer_subscriber,
    update_subscriber,
)
from keyboards.inline import get_result_keyboard
from utils.scheduler import cancel_existing_reminder, get_business_now, schedule_reminder, to_business_tz

from app.shared.access import is_admin
from app.shared.formatting import escape_text, subscriber_info_text

logger = logging.getLogger(__name__)


def _operator_display_name(operator: dict | None) -> str:
    if not operator:
        return ACTIVE_SCENARIO.text("operator.fallback")
    return operator.get("first_name") or operator.get("username") or ACTIVE_SCENARIO.text("operator.fallback")


async def create_card_with_reminder(operator: dict, data: dict, chat_id: int, run_date: datetime) -> int:
    subscriber_id = await create_subscriber(
        operator_id=operator["id"],
        phone=data["phone"],
        name=data["name"],
        address=data["address"],
        description=data.get("description"),
        original_text=data.get("original_text"),
    )

    await create_call_attempt(
        subscriber_id=subscriber_id,
        operator_id=operator["id"],
        result=ACTIVE_SCENARIO.initial_result_code,
        comment=ACTIVE_SCENARIO.text("card.initial_comment"),
        next_reminder_at=run_date,
    )

    info_text = data.get("original_text") or ", ".join(filter(None, [
        data["phone"],
        data["name"],
        data["address"],
        data.get("description"),
    ]))

    schedule_reminder(
        chat_id=chat_id,
        subscriber_id=subscriber_id,
        original_text=info_text,
        run_date=run_date,
    )
    return subscriber_id


async def close_card_with_request_number(subscriber_id: int, request_number: str) -> dict | None:
    subscriber = await get_subscriber(subscriber_id)
    if not subscriber:
        return None

    request_action = next(
        (action for action in ACTIVE_SCENARIO.result_actions if action.asks_request_number),
        None,
    )
    close_reason = request_action.close_reason if request_action else "dozvon_zayavka"
    await close_subscriber(subscriber_id, close_reason, request_number)
    return subscriber


async def update_card_from_data(subscriber_id: int, card_data: dict) -> None:
    await update_subscriber(
        subscriber_id=subscriber_id,
        phone=card_data["phone"],
        name=card_data["name"],
        address=card_data["address"],
        description=card_data["description"],
        original_text=card_data["original_text"],
    )


async def set_card_reminder(operator: dict, subscriber: dict, chat_id: int, run_date: datetime, comment: str) -> None:
    original_text = subscriber_info_text(subscriber)
    await create_call_attempt(
        subscriber_id=subscriber["id"],
        operator_id=operator["id"],
        result=ACTIVE_SCENARIO.initial_result_code,
        comment=comment,
        next_reminder_at=run_date,
    )

    cancel_existing_reminder(subscriber["id"])
    schedule_reminder(
        chat_id=chat_id,
        subscriber_id=subscriber["id"],
        original_text=original_text,
        run_date=run_date,
    )


async def delete_card(subscriber_id: int) -> None:
    cancel_existing_reminder(subscriber_id)
    await delete_subscriber(subscriber_id)


async def get_transfer_targets(current_operator_id: int) -> list:
    operators = await get_all_operators()
    return [op for op in operators if op["id"] != current_operator_id]


async def transfer_card_to_operator(
    bot: Bot,
    subscriber: dict,
    current_op: dict,
    new_operator_id: int,
) -> dict | None:
    old_op = await Database.fetchrow("SELECT * FROM operators WHERE id = $1", subscriber["operator_id"])
    new_op = await Database.fetchrow("SELECT * FROM operators WHERE id = $1", new_operator_id)
    if not new_op:
        return None

    old_name = _operator_display_name(old_op or current_op)
    new_name = _operator_display_name(new_op)

    await transfer_subscriber(subscriber["id"], new_operator_id)
    await create_call_attempt(
        subscriber_id=subscriber["id"],
        operator_id=current_op["id"],
        result=ACTIVE_SCENARIO.initial_result_code,
        comment=ACTIVE_SCENARIO.text(
            "card.transfer_comment",
            from_operator=old_name,
            to_operator=new_name,
        ),
    )

    try:
        business_now = get_business_now()
        reminder_dt = subscriber.get("next_reminder_at")
        if reminder_dt is not None:
            reminder_business = to_business_tz(reminder_dt)
            if reminder_business <= business_now:
                time_info = ACTIVE_SCENARIO.text("card.transfer_call_now")
            else:
                time_info = ACTIVE_SCENARIO.text(
                    "card.transfer_call_at",
                    reminder=reminder_business.strftime("%d.%m.%Y %H:%M"),
                )
        else:
            time_info = ACTIVE_SCENARIO.text("card.transfer_call_now")

        info = subscriber.get("original_text") or ", ".join(filter(None, [
            subscriber.get("phone"),
            subscriber.get("name"),
            subscriber.get("address"),
        ]))
        sender_label = ACTIVE_SCENARIO.text("operator.sender_admin" if is_admin(current_op) else "operator.sender_operator")
        sender_name = _operator_display_name(current_op)
        await bot.send_message(
            chat_id=new_op["telegram_id"],
            text=ACTIVE_SCENARIO.text(
                "card.transfer_notification",
                time_info=time_info,
                info=escape_text(info),
                sender_label=escape_text(sender_label),
                sender_name=escape_text(sender_name),
            ),
            parse_mode="HTML",
            reply_markup=get_result_keyboard(str(subscriber["id"])),
        )
    except Exception as notify_err:
        logger.error(f"Notify new operator failed: {notify_err}")

    return new_op


async def fetch_card_detail(subscriber_id: int):
    return await get_subscriber_detail(subscriber_id)
