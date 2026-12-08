import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config.business import ACTIVE_SCENARIO
from database.database import (
    get_closed_subscribers_by_operator,
    get_stats_by_operator,
    get_subscribers_with_last_result,
)

from app.shared.access import check_access, get_operator_from_callback, is_admin
from app.shared.formatting import (
    build_card_page,
    format_stats_block,
    format_subscribers_list,
)

logger = logging.getLogger(__name__)
router = Router()


def _open_list_keyboard_rows(is_admin_user: bool) -> list:
    rows = [[InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("archive"), callback_data="show_archive")]]
    if is_admin_user:
        rows.append([InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("operator_cards"), callback_data="back_to_operators")])
    return rows


async def _send_open_cards(target, operator: dict, page: int, callback_prefix: str, edit: bool):
    stats = await get_stats_by_operator(operator_id=operator["id"])
    subscribers = await get_subscribers_with_last_result(operator["id"], status="open")
    admin = is_admin(operator)
    name = operator["first_name"] or operator["username"] or ACTIVE_SCENARIO.text("operator.fallback")

    text = f"👤 <b>{name}</b>\n\n"
    text += f"{ACTIVE_SCENARIO.text('stats.block_title')}\n"
    text += format_stats_block(stats, indent="   ")
    text += "\n"
    text += f"{ACTIVE_SCENARIO.text('list.open_title', count=len(subscribers))}\n\n"

    if not subscribers:
        text += f"{ACTIVE_SCENARIO.text('list.no_active')}\n\n"
        markup = InlineKeyboardMarkup(inline_keyboard=_open_list_keyboard_rows(admin))
    else:
        cards_text, keyboard_rows = build_card_page(
            subscribers, page=page, callback_prefix=callback_prefix
        )
        text += cards_text
        keyboard_rows.extend(_open_list_keyboard_rows(admin))
        markup = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    if edit:
        await target.edit_text(text, parse_mode="HTML", reply_markup=markup)
    else:
        await target.answer(text, parse_mode="HTML", reply_markup=markup)


@router.message(F.text == ACTIVE_SCENARIO.menu("my_cards"))
async def cmd_my_subscribers(message: Message):
    allowed, operator = await check_access(message)
    if not allowed:
        return

    try:
        await _send_open_cards(message, operator, page=0, callback_prefix="my_cards", edit=False)
    except Exception as e:
        logger.error(f"My subscribers failed: {e}")
        await message.answer(ACTIVE_SCENARIO.text("error.generic", error=e))


@router.callback_query(F.data.startswith("my_cards_"))
async def cmd_my_cards_page(callback: CallbackQuery):
    await callback.answer()
    try:
        page = int(callback.data.split("_")[2])
        operator = await get_operator_from_callback(callback)
        subscribers = await get_subscribers_with_last_result(operator["id"], status="open")
        admin = is_admin(operator)
        name = operator["first_name"] or operator["username"] or ACTIVE_SCENARIO.text("operator.fallback")

        text = f"👤 <b>{name}</b>\n\n{ACTIVE_SCENARIO.text('list.open_title', count=len(subscribers))}\n\n"
        if not subscribers:
            text += f"{ACTIVE_SCENARIO.text('list.no_active')}\n\n"
            keyboard_rows = _open_list_keyboard_rows(admin)
        else:
            cards_text, keyboard_rows = build_card_page(
                subscribers, page=page, callback_prefix="my_cards"
            )
            text += cards_text
            keyboard_rows.extend(_open_list_keyboard_rows(admin))

        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
        )
    except Exception as e:
        logger.error(f"My cards page failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data == "show_archive")
async def cmd_show_archive(callback: CallbackQuery):
    try:
        operator = await get_operator_from_callback(callback)
        admin = is_admin(operator)
        subscribers = await get_closed_subscribers_by_operator(operator["id"])

        text = format_subscribers_list(subscribers, ACTIVE_SCENARIO.text("list.archive_title"), show_closed_only=True)
        keyboard_rows = [
            [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("back_to_open"), callback_data="show_open")]
        ]
        if admin:
            keyboard_rows.append([InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("operator_cards"), callback_data="back_to_operators")])

        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
        )
    except Exception as e:
        logger.error(f"Archive failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("show_open"))
async def cmd_show_open(callback: CallbackQuery):
    try:
        page = 0
        if callback.data != "show_open":
            try:
                page = int(callback.data.split("_")[2])
            except (IndexError, ValueError):
                page = 0

        operator = await get_operator_from_callback(callback)
        await _send_open_cards(callback.message, operator, page=page, callback_prefix="show_open", edit=True)
    except Exception as e:
        logger.error(f"Show open failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)
