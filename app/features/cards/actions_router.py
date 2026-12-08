import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config.business import ACTIVE_SCENARIO, parse_card_input
from database.database import get_subscriber, get_subscriber_detail
from keyboards.inline import (
    get_card_actions_keyboard,
    get_delete_confirm_keyboard,
    get_edit_datetime_keyboard,
    get_result_keyboard,
    get_transfer_operators_keyboard,
)
from utils.scheduler import parse_datetime

from app.features.cards.service import (
    delete_card,
    get_transfer_targets,
    set_card_reminder,
    transfer_card_to_operator,
    update_card_from_data,
)
from app.features.cards.list_router import cmd_show_open
from app.shared.access import (
    can_access_card,
    get_operator_from_callback,
    get_operator_from_message,
    is_admin,
    require_card_access_callback,
)
from app.shared.formatting import TIME_MAP, escape_text, format_card_text, subscriber_info_text
from app.shared.states import CardEditStates

logger = logging.getLogger(__name__)
router = Router()


def _card_detail_text(subscriber: dict) -> str:
    text = f"{ACTIVE_SCENARIO.text('card.detail_title')}\n\n"
    text += format_card_text(subscriber, index=1, indent=0, show_closed=(subscriber["status"] == "closed"))
    return text


@router.callback_query(F.data.startswith("card_open_"))
async def cmd_card_open(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    subscriber_id = int(callback.data.split("_")[2])

    try:
        subscriber = await get_subscriber_detail(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))

        operator = await require_card_access_callback(callback, subscriber)
        if not operator:
            return

        await callback.message.edit_text(
            _card_detail_text(subscriber),
            parse_mode="HTML",
            reply_markup=get_card_actions_keyboard(subscriber_id, is_admin=is_admin(operator)),
        )
    except Exception as e:
        logger.error(f"Card open failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("card_process_now_"))
async def cmd_process_now(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    subscriber_id = int(callback.data.split("_")[3])

    try:
        subscriber = await get_subscriber_detail(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))
        if subscriber.get("status") != "open":
            return await callback.answer(ACTIVE_SCENARIO.text("card.already_closed"), show_alert=True)

        operator = await require_card_access_callback(callback, subscriber)
        if not operator:
            return

        await callback.message.edit_text(
            ACTIVE_SCENARIO.text("card.process_prompt", info=escape_text(subscriber_info_text(subscriber))),
            parse_mode="HTML",
            reply_markup=get_result_keyboard(str(subscriber_id)),
        )
    except Exception as e:
        logger.error(f"Process now failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("card_edit_"))
async def cmd_card_edit(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    subscriber_id = int(callback.data.split("_")[2])

    try:
        subscriber = await get_subscriber(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))

        operator = await require_card_access_callback(
            callback,
            subscriber,
            denied_text=ACTIVE_SCENARIO.text("access.card_denied_short"),
        )
        if not operator:
            return

        await state.set_state(CardEditStates.waiting_for_text)
        await state.update_data(subscriber_id=subscriber_id, is_admin=is_admin(operator))

        current = subscriber_info_text(subscriber)
        await callback.message.edit_text(
            ACTIVE_SCENARIO.text(
                "card.edit_prompt",
                current=escape_text(current),
                fields=ACTIVE_SCENARIO.card_fields_hint(),
            ),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("cancel"), callback_data=f"card_open_{subscriber_id}")]
            ]),
        )
    except Exception as e:
        logger.error(f"Card edit failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.message(CardEditStates.waiting_for_text)
async def process_card_edit_text(message: Message, state: FSMContext):
    data = await state.get_data()
    subscriber_id = data.get("subscriber_id")

    try:
        card_data = parse_card_input(message.text)
        missing_field = ACTIVE_SCENARIO.first_missing_required_field(card_data)
        if missing_field:
            return await message.answer(
                ACTIVE_SCENARIO.text("card.required_missing", field=missing_field.label),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("cancel"), callback_data=f"card_open_{subscriber_id}")]
                ]),
            )

        await update_card_from_data(subscriber_id, card_data)

        await state.set_state(CardEditStates.waiting_for_datetime)
        await message.answer(
            ACTIVE_SCENARIO.text("card.edit_saved"),
            parse_mode="HTML",
            reply_markup=get_edit_datetime_keyboard(subscriber_id),
        )
    except Exception as e:
        logger.error(f"Card edit save failed: {e}")
        await message.answer(ACTIVE_SCENARIO.text("error.save", error=e))
        await state.clear()


@router.callback_query(CardEditStates.waiting_for_datetime)
async def process_edit_datetime(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    action = callback.data
    data = await state.get_data()
    subscriber_id = data.get("subscriber_id")
    admin_flag = data.get("is_admin", False)

    if action.startswith("edit_skip_"):
        await state.clear()
        subscriber = await get_subscriber_detail(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))

        await callback.message.edit_text(
            _card_detail_text(subscriber),
            parse_mode="HTML",
            reply_markup=get_card_actions_keyboard(subscriber_id, is_admin=admin_flag),
        )
        return

    if action == "dt_manual":
        await state.set_state(CardEditStates.waiting_for_manual_datetime)
        return await callback.message.edit_text(
            ACTIVE_SCENARIO.text("datetime.manual_prompt"),
            parse_mode="HTML",
        )

    run_date = parse_datetime(preset_key=action)
    time_label = TIME_MAP.get(action, action)

    operator = await get_operator_from_callback(callback)
    subscriber = await get_subscriber_detail(subscriber_id)
    if not subscriber:
        await state.clear()
        return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))
    if not can_access_card(operator, subscriber):
        await state.clear()
        return await callback.answer(ACTIVE_SCENARIO.text("access.card_denied_short"), show_alert=True)

    await set_card_reminder(
        operator=operator,
        subscriber=subscriber,
        chat_id=callback.from_user.id,
        run_date=run_date,
        comment=ACTIVE_SCENARIO.text("card.edit_reschedule_comment", time_label=time_label),
    )

    await state.clear()
    subscriber = await get_subscriber_detail(subscriber_id)
    text = ACTIVE_SCENARIO.text("reminder.set", reminder=run_date.strftime("%d.%m.%Y %H:%M"))
    text += _card_detail_text(subscriber)

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=get_card_actions_keyboard(subscriber_id, is_admin=admin_flag),
    )


@router.message(CardEditStates.waiting_for_manual_datetime)
async def process_edit_manual_datetime(message: Message, state: FSMContext):
    run_date = parse_datetime(manual_text=message.text)
    if not run_date:
        return await message.answer(
            ACTIVE_SCENARIO.text("datetime.parse_failed"),
            parse_mode="HTML",
        )

    data = await state.get_data()
    subscriber_id = data.get("subscriber_id")
    admin_flag = data.get("is_admin", False)
    time_label = message.text.strip()

    subscriber = await get_subscriber_detail(subscriber_id)
    if not subscriber:
        await state.clear()
        return await message.answer(ACTIVE_SCENARIO.text("card.not_found"))

    operator = await get_operator_from_message(message)
    if not can_access_card(operator, subscriber):
        await state.clear()
        return await message.answer(ACTIVE_SCENARIO.text("access.card_denied"))

    await set_card_reminder(
        operator=operator,
        subscriber=subscriber,
        chat_id=message.from_user.id,
        run_date=run_date,
        comment=ACTIVE_SCENARIO.text("card.edit_reschedule_comment", time_label=time_label),
    )

    await state.clear()
    subscriber = await get_subscriber_detail(subscriber_id)
    text = ACTIVE_SCENARIO.text("reminder.set", reminder=run_date.strftime("%d.%m.%Y %H:%M"))
    text += _card_detail_text(subscriber)

    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=get_card_actions_keyboard(subscriber_id, is_admin=admin_flag),
    )


@router.callback_query(F.data.startswith("card_delete_"))
async def cmd_card_delete(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    subscriber_id = int(callback.data.split("_")[2])

    try:
        subscriber = await get_subscriber(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))

        operator = await require_card_access_callback(
            callback,
            subscriber,
            denied_text=ACTIVE_SCENARIO.text("access.card_denied_short"),
        )
        if not operator:
            return

        info = subscriber.get("original_text") or ", ".join(filter(None, [
            subscriber.get("name"),
            subscriber.get("address"),
        ])) or f"ID {subscriber_id}"
        await callback.message.edit_text(
            ACTIVE_SCENARIO.text("card.delete_prompt", info=escape_text(info)),
            parse_mode="HTML",
            reply_markup=get_delete_confirm_keyboard(subscriber_id),
        )
    except Exception as e:
        logger.error(f"Card delete prompt failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("card_del_yes_"))
async def cmd_card_delete_yes(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    subscriber_id = int(callback.data.split("_")[3])

    try:
        subscriber = await get_subscriber(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.already_deleted"))

        operator = await require_card_access_callback(
            callback,
            subscriber,
            denied_text=ACTIVE_SCENARIO.text("access.card_denied_short"),
        )
        if not operator:
            return

        await delete_card(subscriber_id)
        await callback.message.edit_text(ACTIVE_SCENARIO.text("card.deleted"))
    except Exception as e:
        logger.error(f"Card delete failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("card_del_no_"))
async def cmd_card_delete_no(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    subscriber_id = int(callback.data.split("_")[3])
    try:
        subscriber = await get_subscriber(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))
        operator = await get_operator_from_callback(callback)
        await callback.message.edit_text(
            _card_detail_text(subscriber),
            parse_mode="HTML",
            reply_markup=get_card_actions_keyboard(subscriber_id, is_admin=is_admin(operator)),
        )
    except Exception as e:
        logger.error(f"Card delete no failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data == "card_back_to_list")
async def cmd_card_back_to_list(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await cmd_show_open(callback)


@router.callback_query(F.data.startswith("card_transfer_"))
async def cmd_card_transfer(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    subscriber_id = int(callback.data.split("_")[2])

    try:
        subscriber = await get_subscriber(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))

        operator = await get_operator_from_callback(callback)
        if not is_admin(operator) and subscriber["operator_id"] != operator["id"]:
            return await callback.answer(ACTIVE_SCENARIO.text("access.transfer_own_only"), show_alert=True)

        operators = await get_transfer_targets(subscriber["operator_id"])
        if not operators:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.transfer_no_targets"))

        await callback.message.edit_text(
            ACTIVE_SCENARIO.text("card.transfer_pick"),
            parse_mode="HTML",
            reply_markup=get_transfer_operators_keyboard(operators, subscriber_id),
        )
    except Exception as e:
        logger.error(f"Card transfer failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("transfer_to_"))
async def cmd_transfer_to(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    parts = callback.data.split("_")
    new_operator_id = int(parts[2])
    subscriber_id = int(parts[3])

    try:
        current_op = await get_operator_from_callback(callback)
        subscriber = await get_subscriber_detail(subscriber_id)
        if not subscriber:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.not_found"))

        if not is_admin(current_op) and subscriber["operator_id"] != current_op["id"]:
            return await callback.answer(ACTIVE_SCENARIO.text("access.transfer_own_only"), show_alert=True)

        try:
            new_op = await transfer_card_to_operator(
                bot=callback.bot,
                subscriber=subscriber,
                current_op=current_op,
                new_operator_id=new_operator_id,
            )
        except Exception as notify_err:
            logger.error(f"Notify new operator failed: {notify_err}")
            new_op = None

        if not new_op:
            return await callback.message.edit_text(ACTIVE_SCENARIO.text("card.transfer_operator_missing"))

        await callback.message.edit_text(
            ACTIVE_SCENARIO.text(
                "card.transfer_done",
                operator_name=escape_text(new_op["first_name"] or new_op["username"]),
            ),
            parse_mode="HTML",
        )
    except Exception as e:
        logger.error(f"Transfer to failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)
