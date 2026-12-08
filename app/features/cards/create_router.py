import logging
from datetime import datetime

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config.business import ACTIVE_SCENARIO, parse_card_input
from keyboards.inline import get_datetime_keyboard
from keyboards.reply import get_admin_keyboard, get_operator_keyboard
from utils.scheduler import parse_datetime

from app.features.cards.service import close_card_with_request_number, create_card_with_reminder
from app.shared.access import check_access, get_operator_from_callback, get_operator_from_message, is_admin
from app.shared.formatting import (
    TIME_MAP,
    build_confirm_text,
    escape_text,
    get_cancel_keyboard,
    get_confirm_keyboard,
)
from app.shared.states import AddSubscriberStates

logger = logging.getLogger(__name__)
router = Router()


@router.message(F.text == ACTIVE_SCENARIO.new_card_button)
async def start_add_subscriber(message: Message, state: FSMContext):
    allowed, operator = await check_access(message)
    if not allowed:
        return

    await state.clear()
    await state.set_state(AddSubscriberStates.waiting_for_data)
    await message.answer(
        f"{ACTIVE_SCENARIO.text('card.new_title')}\n\n"
        f"{ACTIVE_SCENARIO.text('card.enter_data', fields=ACTIVE_SCENARIO.card_fields_hint())}",
        parse_mode="HTML",
        reply_markup=get_cancel_keyboard(),
    )


@router.callback_query(F.data == "cancel_add")
async def cmd_cancel_add(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        ACTIVE_SCENARIO.text("app.cancelled", choose_action=ACTIVE_SCENARIO.text("app.choose_action")),
        parse_mode="HTML",
        reply_markup=get_cancel_keyboard(),
    )
    operator = await get_operator_from_callback(callback)
    keyboard = get_admin_keyboard() if is_admin(operator) else get_operator_keyboard()
    await callback.message.answer(ACTIVE_SCENARIO.text("app.choose_action"), reply_markup=keyboard)


@router.message(AddSubscriberStates.waiting_for_data)
async def process_subscriber_data(message: Message, state: FSMContext):
    card_data = parse_card_input(message.text)

    missing_field = ACTIVE_SCENARIO.first_missing_required_field(card_data)
    if missing_field:
        return await message.answer(
            ACTIVE_SCENARIO.text("card.required_missing", field=missing_field.label),
            parse_mode="HTML",
        )

    await state.update_data(**card_data)
    await state.set_state(AddSubscriberStates.waiting_for_datetime)

    await message.answer(
        ACTIVE_SCENARIO.text("card.data_accepted", info=escape_text(card_data["original_text"])),
        parse_mode="HTML",
        reply_markup=get_datetime_keyboard(),
    )


@router.callback_query(AddSubscriberStates.waiting_for_datetime)
async def process_datetime_callback(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    action = callback.data

    if action == "dt_manual":
        await state.set_state(AddSubscriberStates.waiting_for_manual_datetime)
        return await callback.message.edit_text(
            ACTIVE_SCENARIO.text("datetime.manual_prompt"),
            parse_mode="HTML",
        )

    run_date = parse_datetime(preset_key=action)
    time_label = TIME_MAP.get(action, action)
    await state.update_data(run_date=run_date.isoformat(), time_label=time_label)
    await state.set_state(AddSubscriberStates.waiting_for_confirm)

    data = await state.get_data()
    run_dt = datetime.fromisoformat(data["run_date"])
    await callback.message.edit_text(
        build_confirm_text(data, run_dt),
        parse_mode="HTML",
        reply_markup=get_confirm_keyboard(),
    )


@router.message(AddSubscriberStates.waiting_for_manual_datetime)
async def process_manual_datetime(message: Message, state: FSMContext):
    run_date = parse_datetime(manual_text=message.text)
    if not run_date:
        return await message.answer(
            ACTIVE_SCENARIO.text("datetime.parse_failed"),
            parse_mode="HTML",
        )

    await state.update_data(run_date=run_date.isoformat(), time_label=message.text.strip())
    await state.set_state(AddSubscriberStates.waiting_for_confirm)

    data = await state.get_data()
    run_dt = datetime.fromisoformat(data["run_date"])
    await message.answer(
        build_confirm_text(data, run_dt),
        parse_mode="HTML",
        reply_markup=get_confirm_keyboard(),
    )


@router.callback_query(AddSubscriberStates.waiting_for_confirm, F.data == "confirm_yes")
async def process_confirm_yes(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    run_date = datetime.fromisoformat(data["run_date"])

    try:
        operator = await get_operator_from_callback(callback)
        await create_card_with_reminder(
            operator=operator,
            data=data,
            chat_id=callback.from_user.id,
            run_date=run_date,
        )

        info_text = data.get("original_text") or ", ".join(filter(None, [
            data["phone"],
            data["name"],
            data["address"],
            data.get("description"),
        ]))

        await callback.message.edit_text(
            ACTIVE_SCENARIO.text(
                "card.saved",
                reminder=run_date.strftime("%d.%m.%Y в %H:%M"),
                info=escape_text(info_text),
            ),
            parse_mode="HTML",
        )
        keyboard = get_admin_keyboard() if is_admin(operator) else get_operator_keyboard()
        await callback.message.answer(ACTIVE_SCENARIO.text("app.choose_action"), reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Save subscriber failed: {e}")
        await callback.message.edit_text(ACTIVE_SCENARIO.text("error.save", error=e))
    finally:
        await state.clear()


@router.callback_query(AddSubscriberStates.waiting_for_confirm, F.data == "confirm_no")
async def process_confirm_no(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.clear()
    await state.set_state(AddSubscriberStates.waiting_for_data)
    await callback.message.edit_text(ACTIVE_SCENARIO.text("card.reenter_data"))
    await callback.message.answer(
        ACTIVE_SCENARIO.text("card.example_input"),
        parse_mode="HTML",
    )


@router.message(AddSubscriberStates.waiting_for_request_number)
async def process_request_number(message: Message, state: FSMContext):
    request_number = message.text.strip()
    if not request_number:
        return await message.answer(ACTIVE_SCENARIO.text("card.request_number_empty"))
    try:
        data = await state.get_data()
        subscriber_id = data.get("subscriber_id")
        operator = await get_operator_from_message(message)
        subscriber = await close_card_with_request_number(subscriber_id, request_number)
        if not subscriber:
            return await message.answer(ACTIVE_SCENARIO.text("card.not_found"))

        orig_text = subscriber.get("original_text") or ", ".join(filter(None, [
            subscriber.get("phone"),
            subscriber.get("name"),
            subscriber.get("address"),
            subscriber.get("description"),
        ]))
        await message.answer(
            ACTIVE_SCENARIO.text(
                "card.closed",
                info=escape_text(orig_text),
                request_number=escape_text(request_number),
            ),
            parse_mode="HTML",
            reply_markup=get_operator_keyboard() if operator.get("role") == "operator" else get_admin_keyboard(),
        )
    except Exception as e:
        logger.error(f"Process request number failed: {e}")
        await message.answer(ACTIVE_SCENARIO.text("error.generic", error=e))
    finally:
        await state.clear()
