from __future__ import annotations

from datetime import datetime

from config.business import ACTIVE_SCENARIO
from database.database import close_subscriber, create_call_attempt, get_subscriber_detail
from utils.scheduler import cancel_existing_reminder, schedule_reminder

from app.shared.formatting import subscriber_info_text


async def apply_result(operator: dict, subscriber_id: int, callback_key: str):
    result_action = ACTIVE_SCENARIO.action_by_callback(callback_key)
    if not result_action:
        return None, None

    subscriber = await get_subscriber_detail(subscriber_id)
    if not subscriber:
        return result_action, None

    await create_call_attempt(
        subscriber_id=subscriber_id,
        operator_id=operator["id"],
        result=result_action.code,
        comment=None,
        next_reminder_at=None,
    )

    if result_action.closes_card or result_action.asks_request_number:
        cancel_existing_reminder(subscriber_id)

    if result_action.closes_card:
        await close_subscriber(subscriber_id, ACTIVE_SCENARIO.close_reason_for(result_action.code))

    return result_action, subscriber


async def reschedule_call(
    operator: dict,
    subscriber: dict,
    chat_id: int,
    run_date: datetime,
    time_label: str,
    call_result: str | None,
) -> str:
    saved_result = call_result or ACTIVE_SCENARIO.initial_result_code
    original_text = subscriber_info_text(subscriber)

    await create_call_attempt(
        subscriber_id=subscriber["id"],
        operator_id=operator["id"],
        result=saved_result,
        comment=ACTIVE_SCENARIO.text("call.reschedule_comment", time_label=time_label),
        next_reminder_at=run_date,
    )

    cancel_existing_reminder(subscriber["id"])
    schedule_reminder(
        chat_id=chat_id,
        subscriber_id=subscriber["id"],
        original_text=original_text,
        run_date=run_date,
    )
    return saved_result
