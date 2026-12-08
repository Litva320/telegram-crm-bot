import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config.business import ACTIVE_SCENARIO
from database.database import (
    Database,
    get_all_closed_subscribers_with_operators,
    get_all_operators,
    get_closed_subscribers_by_operator,
    get_stats_by_operator,
    get_subscribers_with_last_result,
)
from keyboards.reply import get_admin_keyboard

from app.shared.access import check_access, is_admin, require_admin_callback
from app.shared.csv import generate_csv
from app.shared.formatting import build_card_page, escape_text, format_stats_block, format_subscribers_list_admin

logger = logging.getLogger(__name__)
router = Router()


async def _operators_list_message():
    operators = await get_all_operators()
    if not operators:
        return ACTIVE_SCENARIO.text("admin.no_operators"), None

    text = f"{ACTIVE_SCENARIO.text('admin.pick_operator')}\n\n"
    keyboard_rows = []
    for op in operators:
        name = op["first_name"] or op["username"] or ACTIVE_SCENARIO.text("operator.id_label", operator_id=op["id"])
        username = op["username"] or ACTIVE_SCENARIO.text("operator.username_missing")
        text += ACTIVE_SCENARIO.text(
            "admin.operator_line",
            name=escape_text(name),
            username=escape_text(username),
        ) + "\n"
        keyboard_rows.append([
            InlineKeyboardButton(
                text=ACTIVE_SCENARIO.text("admin.operator_cards", name=name),
                callback_data=f"admin_op_{op['id']}",
            )
        ])

    keyboard_rows.append([
        InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("archive_all"), callback_data="admin_archive_all")
    ])
    keyboard_rows.append([
        InlineKeyboardButton(text=ACTIVE_SCENARIO.text("admin.all_stats_button"), callback_data="admin_stats_all")
    ])
    return text, InlineKeyboardMarkup(inline_keyboard=keyboard_rows)


@router.message(F.text == ACTIVE_SCENARIO.menu("operator_cards"))
async def cmd_all_operators_cards(message: Message):
    allowed, operator = await check_access(message)
    if not allowed or not is_admin(operator):
        return await message.answer(ACTIVE_SCENARIO.text("access.admin_only"))

    try:
        text, markup = await _operators_list_message()
        await message.answer(text, parse_mode="HTML", reply_markup=markup)
    except Exception as e:
        logger.error(f"Operators list failed: {e}")
        await message.answer(ACTIVE_SCENARIO.text("error.generic", error=e))


@router.callback_query(F.data.startswith("admin_op_"))
async def cmd_admin_view_operator(callback: CallbackQuery):
    await callback.answer()

    try:
        parts = callback.data.split("_")
        operator_id = int(parts[2])
        page = int(parts[3]) if len(parts) > 3 else 0

        operator = await require_admin_callback(callback)
        if not operator:
            return

        stats = await get_stats_by_operator(operator_id=operator_id)
        subscribers = await get_subscribers_with_last_result(operator_id, status="open")

        op_data = await Database.fetchrow("SELECT * FROM operators WHERE id = $1", operator_id)
        op_name = op_data["first_name"] or op_data["username"] or ACTIVE_SCENARIO.text("admin.operator_fallback", operator_id=operator_id)
        username = op_data["username"] or ACTIVE_SCENARIO.text("operator.username_missing")

        text = f"👤 <b>{escape_text(op_name)}</b>\n"
        text += f"   @{escape_text(username)}\n\n"
        text += f"{ACTIVE_SCENARIO.text('stats.block_title')}\n"
        text += format_stats_block(stats, indent="   ")
        text += "\n"
        text += f"{ACTIVE_SCENARIO.text('list.open_title', count=len(subscribers))}\n\n"

        if not subscribers:
            text += ACTIVE_SCENARIO.text("list.no_active")
            keyboard_rows = [
                [
                    InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("archive"), callback_data=f"admin_archive_{operator_id}"),
                    InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("export_csv"), callback_data=f"admin_export_{operator_id}"),
                ],
                [
                    InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("archive_all"), callback_data="admin_archive_all"),
                    InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("main_menu"), callback_data="admin_main_menu"),
                ],
                [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("back_to_operators"), callback_data="back_to_operators")],
            ]
            await callback.message.edit_text(
                text,
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
            )
            return

        cards_text, keyboard_rows = build_card_page(
            subscribers, page=page, callback_prefix=f"admin_op_{operator_id}"
        )
        text += cards_text
        keyboard_rows.extend([
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("archive"), callback_data=f"admin_archive_{operator_id}"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("export_csv"), callback_data=f"admin_export_{operator_id}"),
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("archive_all"), callback_data="admin_archive_all"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("main_menu"), callback_data="admin_main_menu"),
            ],
            [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("back_to_operators"), callback_data="back_to_operators")],
        ])

        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
        )
    except Exception as e:
        logger.error(f"Admin view operator failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("admin_archive_"))
async def cmd_admin_archive(callback: CallbackQuery):
    await callback.answer()
    data = callback.data
    try:
        operator = await require_admin_callback(callback)
        if not operator:
            return

        if data == "admin_archive_all":
            subscribers = await get_all_closed_subscribers_with_operators()
            title = ACTIVE_SCENARIO.text("admin.archive_all_title")
            export_data = "all"
        else:
            operator_id = int(data.split("_")[2])
            subscribers = await get_closed_subscribers_by_operator(operator_id)
            op_data = await Database.fetchrow("SELECT * FROM operators WHERE id = $1", operator_id)
            op_name = op_data["first_name"] or op_data["username"] or ACTIVE_SCENARIO.text("admin.operator_fallback", operator_id=operator_id)
            title = ACTIVE_SCENARIO.text("admin.archive_operator_title", operator_name=op_name)
            export_data = str(operator_id)

        text = format_subscribers_list_admin(subscribers, title, show_closed_only=True)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("export_csv"), callback_data=f"admin_export_{export_data}")],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("back_to_cards"), callback_data=f"admin_op_{export_data}" if export_data != "all" else "back_to_operators"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("main_menu"), callback_data="admin_main_menu"),
            ],
            [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("back_to_operators"), callback_data="back_to_operators")],
        ])

        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Admin archive failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data.startswith("admin_export_"))
async def cmd_admin_export_csv(callback: CallbackQuery, state: FSMContext):
    await callback.answer(ACTIVE_SCENARIO.text("admin.export_progress"))
    data = callback.data.split("_")[2]

    try:
        operator = await require_admin_callback(callback)
        if not operator:
            return

        if data == "all":
            subscribers = await get_all_closed_subscribers_with_operators()
            filename = "all_operators_archive_export.csv"
        else:
            operator_id = int(data)
            subscribers = await get_closed_subscribers_by_operator(operator_id)
            op_data = await Database.fetchrow("SELECT * FROM operators WHERE id = $1", operator_id)
            op_name = op_data["username"] or op_data["first_name"] or str(operator_id)
            filename = f"operator_{op_name}_archive_export.csv"

        file = BufferedInputFile(generate_csv(subscribers, include_operator=data == "all").encode("utf-8"), filename=filename)
        await callback.message.answer_document(
            file,
            caption=ACTIVE_SCENARIO.text("admin.export_caption", count=len(subscribers)),
        )
    except Exception as e:
        logger.error(f"Admin export failed: {e}")
        await callback.message.answer(ACTIVE_SCENARIO.text("admin.export_error", error=e))


@router.callback_query(F.data == "back_to_operators")
async def cmd_back_to_operators(callback: CallbackQuery):
    await callback.answer()

    try:
        operator = await require_admin_callback(callback)
        if not operator:
            return

        text, markup = await _operators_list_message()
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
    except Exception as e:
        logger.error(f"Back to operators failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)


@router.callback_query(F.data == "admin_main_menu")
async def cmd_admin_main_menu(callback: CallbackQuery):
    await callback.answer()

    operator = await require_admin_callback(callback)
    if not operator:
        return

    await callback.message.edit_text(ACTIVE_SCENARIO.text("app.main_menu_title"), parse_mode="HTML")
    await callback.message.answer(ACTIVE_SCENARIO.text("app.choose_action"), reply_markup=get_admin_keyboard())


@router.callback_query(F.data == "admin_stats_all")
async def cmd_admin_stats_all(callback: CallbackQuery):
    await callback.answer()

    try:
        operator = await require_admin_callback(callback)
        if not operator:
            return

        operators = await get_all_operators()
        text = f"{ACTIVE_SCENARIO.text('stats.all_operators_title')}\n\n"

        for op in operators:
            stats = await get_stats_by_operator(operator_id=op["id"])
            closed_count = stats.get("total_count", 0) - stats.get("open_count", 0)
            username = op["username"] or ACTIVE_SCENARIO.text("operator.username_missing")

            text += ACTIVE_SCENARIO.text(
                "admin.stats_operator_line",
                username=escape_text(username),
                total=stats.get("total_count", 0),
                open=stats.get("open_count", 0),
                closed=closed_count,
            ) + "\n\n"

        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("back_to_operators"), callback_data="back_to_operators")],
                [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("main_menu"), callback_data="admin_main_menu")],
            ]),
        )
    except Exception as e:
        logger.error(f"Admin stats all failed: {e}")
        await callback.answer(ACTIVE_SCENARIO.text("error.generic", error=e), show_alert=True)
