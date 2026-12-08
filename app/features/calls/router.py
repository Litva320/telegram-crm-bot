import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config.business import ACTIVE_SCENARIO
from database.database import get_subscriber_detail
from keyboards.inline import get_datetime_keyboard
from keyboards.reply import get_admin_keyboard, get_operator_keyboard
from utils.scheduler import parse_datetime

from app.features.calls.service import apply_result, reschedule_call
from app.shared.access import can_access_card, get_operator_by_telegram_id, get_operator_from_callback, is_admin
from app.shared.formatting import (
    RESULT_TEXT,
    TIME_MAP,
    escape_text,
    subscriber_display_name,
    subscriber_info_text,
)
from app.shared.states import AddSubscriberStates, RescheduleStates

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data.startswith("res_"))
async def process_result(callback: CallbackQuery, state: FSMContext):
    await callback.answer()

    parts = callback.data.split("_")
    if len(parts) < 3:
        return

    action = parts[1]
    subscriber_id = int(parts[2])

    try:
        operator = await get_operator_from_callback(callback)
        subscriber = await get_subscriber_detail(subscriber_id)

        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found_db"))
        if subscriber.get("status") != "open":
            return await callback.answer(ACTIVE_SCENARIO.text("card.already_closed"), show_alert=True)
        if not can_access_card(operator, subscriber):
            return await callback.answer(ACTIVE_SCENARIO.text("access.card_denied"), show_alert=True)

        result_action, subscriber = await apply_result(operator, subscriber_id, action)
        if not result_action:
            return

        info_text = subscriber_info_text(subscriber)
        if result_action.asks_request_number:
            await state.set_state(AddSubscriberStates.waiting_for_request_number)
            await state.update_data(subscriber_id=subscriber_id)
            await callback.message.edit_text(
                f"{result_action.title}\n\n"
                f"{ACTIVE_SCENARIO.text('reminder.info')}\n{escape_text(info_text)}\n\n"
                f"{ACTIVE_SCENARIO.text('card.request_number_prompt')}",
                parse_mode="HTML",
            )
        elif result_action.closes_card:
            subscriber_label = subscriber_display_name(subscriber)
            await callback.message.edit_text(
                f"{result_action.title}\n\n"
                f"{ACTIVE_SCENARIO.text('card.closed_inline', subscriber_label=escape_text(subscriber_label))}",
                parse_mode="HTML",
            )
        elif result_action.needs_reminder:
            await state.set_state(RescheduleStates.waiting_for_datetime)
            await state.update_data(subscriber_id=subscriber_id, call_result=result_action.code)
            await callback.message.edit_text(
                ACTIVE_SCENARIO.text("reminder.need_callback", info=escape_text(info_text)),
                parse_mode="HTML",
                reply_markup=get_datetime_keyboard(),
            )
    except Exception as e:
        logger.error(f"Process result failed: {e}")
        await callback.message.edit_text(ACTIVE_SCENARIO.text("error.generic", error=e))


@router.callback_query(RescheduleStates.waiting_for_datetime)
async def process_reschedule_datetime(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    action = callback.data

    if action == "dt_manual":
        await state.set_state(RescheduleStates.waiting_for_manual_datetime)
        return await callback.message.edit_text(
            ACTIVE_SCENARIO.text("datetime.manual_prompt"),
            parse_mode="HTML",
        )

    run_date = parse_datetime(preset_key=action)
    time_label = TIME_MAP.get(action, action)
    data = await state.get_data()
    subscriber_id = data.get("subscriber_id")

    await _do_reschedule(callback.message, state, callback.from_user.id, subscriber_id, run_date, time_label)


@router.message(RescheduleStates.waiting_for_manual_datetime)
async def process_reschedule_manual(message: Message, state: FSMContext):
    run_date = parse_datetime(manual_text=message.text)
    if not run_date:
        return await message.answer(
            ACTIVE_SCENARIO.text("datetime.parse_failed"),
            parse_mode="HTML",
        )

    data = await state.get_data()
    subscriber_id = data.get("subscriber_id")
    await _do_reschedule(message, state, message.from_user.id, subscriber_id, run_date, message.text)


async def _do_reschedule(message: Message, state: FSMContext, chat_id: int, subscriber_id: int, run_date, time_label: str):
    try:
        subscriber = await get_subscriber_detail(subscriber_id)
        if not subscriber:
            await message.answer(ACTIVE_SCENARIO.text("card.not_found"))
            await state.clear()
            return

        operator = await get_operator_by_telegram_id(chat_id)
        if not can_access_card(operator, subscriber):
            await message.answer(ACTIVE_SCENARIO.text("access.card_denied"))
            await state.clear()
            return

        data = await state.get_data()
        call_result = await reschedule_call(
            operator=operator,
            subscriber=subscriber,
            chat_id=chat_id,
            run_date=run_date,
            time_label=time_label,
            call_result=data.get("call_result"),
        )

        result_label = RESULT_TEXT.get(call_result, call_result)
        await message.answer(
            ACTIVE_SCENARIO.text(
                "reminder.rescheduled",
                result=escape_text(result_label),
                reminder=run_date.strftime("%d.%m.%Y в %H:%M"),
            ),
            parse_mode="HTML",
            reply_markup=get_admin_keyboard() if is_admin(operator) else get_operator_keyboard(),
        )
    except Exception as e:
        logger.error(f"Reschedule failed: {e}")
        await message.answer(ACTIVE_SCENARIO.text("error.generic", error=e))
    finally:
        await state.clear()
