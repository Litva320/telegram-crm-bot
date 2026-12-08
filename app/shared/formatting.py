from __future__ import annotations

import html as html_module
from datetime import datetime

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config.business import ACTIVE_SCENARIO

BUSINESS_TZ = ACTIVE_SCENARIO.timezone_obj
TIME_MAP = ACTIVE_SCENARIO.datetime_preset_labels

RESULT_TEXT = ACTIVE_SCENARIO.result_text
STATUS_LINE = ACTIVE_SCENARIO.status_lines


def escape_text(text) -> str:
    if text is None:
        return ""
    return html_module.escape(str(text))


def to_business_display(dt) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return BUSINESS_TZ.localize(dt)
    return dt.astimezone(BUSINESS_TZ)


def format_status_line(subscriber: dict) -> str:
    last_result = subscriber.get("last_result")
    if last_result in STATUS_LINE:
        return ACTIVE_SCENARIO.text("status.line", status=STATUS_LINE[last_result])
    return ACTIVE_SCENARIO.text("status.default")


def subscriber_info_text(subscriber: dict) -> str:
    if subscriber.get("original_text"):
        return subscriber["original_text"]
    return ", ".join(filter(None, [
        subscriber.get("phone"),
        subscriber.get("name"),
        subscriber.get("address"),
        subscriber.get("description"),
    ]))


def subscriber_display_name(subscriber: dict) -> str:
    return subscriber.get("name") or subscriber.get("phone") or ACTIVE_SCENARIO.text("subscriber.fallback")


def format_card_text(s: dict, index: int, indent: int = 0, show_closed: bool = False) -> str:
    space = " " * indent
    result_text = RESULT_TEXT.get(s.get("last_result"), "")
    no_result = not s.get("last_result")

    call_count = s.get("call_count")
    count_suffix = f" ({call_count}x)" if call_count and call_count > 1 else ""

    if no_result:
        header = f"{index}. {ACTIVE_SCENARIO.waiting_status_text}"
    else:
        header = f"{index}. {result_text}{count_suffix}"

    text = f"{space}{header}\n"

    if s.get("original_text"):
        info = s["original_text"]
    else:
        parts = [s.get("phone"), s.get("name")]
        if s.get("address") and s.get("address") != s.get("name"):
            parts.append(s.get("address"))
        parts.append(s.get("description"))
        info = ", ".join(filter(None, parts)) or "—"
    text += f"{space}   📝 {escape_text(info)}\n"

    if show_closed:
        if s.get("closed_at"):
            closed_at = to_business_display(s["closed_at"])
            text += f"{space}   ✅ {closed_at.strftime('%d.%m.%Y')}\n"
    elif s.get("next_reminder_at"):
        reminder_at = to_business_display(s["next_reminder_at"])
        text += f"{space}   🕒 {reminder_at.strftime('%d.%m.%Y %H:%M')}\n"

    return text + "\n"


def build_card_page(subscribers: list, page: int, callback_prefix: str = "show_open") -> tuple[str, list]:
    per_page = 10
    total = len(subscribers)
    start = page * per_page
    end = start + per_page
    page_cards = subscribers[start:end]

    text = ""
    for i, s in enumerate(page_cards, start=start + 1):
        text += format_card_text(s, index=i, indent=0, show_closed=False)

    rows = []
    for i, s in enumerate(page_cards, start=start + 1):
        sid = s["id"]
        rows.append([
            InlineKeyboardButton(text=f"{ACTIVE_SCENARIO.menu('edit').split()[0]} {i}", callback_data=f"card_edit_{sid}"),
            InlineKeyboardButton(text=f"{ACTIVE_SCENARIO.menu('delete').split()[0]} {i}", callback_data=f"card_delete_{sid}"),
            InlineKeyboardButton(text=f"{ACTIVE_SCENARIO.menu('process_now')} {i}", callback_data=f"card_process_now_{sid}"),
        ])

    nav = []
    total_pages = (total - 1) // per_page + 1 if total else 1
    if page > 0:
        nav.append(InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("page_prev"), callback_data=f"{callback_prefix}_{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="noop"))
    if end < total:
        nav.append(InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("page_next"), callback_data=f"{callback_prefix}_{page + 1}"))
    if nav:
        rows.append(nav)

    return text, rows


def format_subscribers_list(subscribers: list, title: str, show_closed_only: bool = False) -> str:
    if not subscribers:
        return ACTIVE_SCENARIO.text("list.no_cards", title=title)

    text = f"{ACTIVE_SCENARIO.text('list.title_with_count', title=escape_text(title), count=len(subscribers))}\n\n"
    for i, s in enumerate(subscribers[:15], 1):
        text += format_card_text(s, index=i, indent=0, show_closed=show_closed_only)

    if len(subscribers) > 15:
        text += ACTIVE_SCENARIO.text("list.more_cards", count=len(subscribers) - 15)

    return text


def format_subscribers_list_admin(subscribers: list, title: str, show_closed_only: bool = False) -> str:
    if not subscribers:
        return ACTIVE_SCENARIO.text("list.no_cards_admin", title=title)

    text = f"{ACTIVE_SCENARIO.text('list.title_with_count', title=escape_text(title), count=len(subscribers))}\n\n"
    current_operator = None
    for i, s in enumerate(subscribers[:20], 1):
        op_name = s.get("operator_username") or s.get("operator_first_name") or ""
        if op_name != current_operator:
            current_operator = op_name
            text += f"\n{ACTIVE_SCENARIO.text('list.operator_group', operator_name=escape_text(op_name))}\n"

        text += format_card_text(s, index=i, indent=2, show_closed=show_closed_only)

    if len(subscribers) > 20:
        text += ACTIVE_SCENARIO.text("list.more_cards", count=len(subscribers) - 20)

    return text


def format_stats_block(stats: dict, indent: str = "") -> str:
    lines = [f"{indent}{ACTIVE_SCENARIO.text('stats.open', count=stats.get('open_count', 0))}"]
    close_reason_counts = stats.get("close_reason_counts") or {}
    for action in ACTIVE_SCENARIO.result_actions:
        if not (action.closes_card or action.asks_request_number):
            continue
        reason = action.close_reason or action.code
        count = close_reason_counts.get(reason, stats.get(f"{reason}_count", 0))
        lines.append(f"{indent}{action.title}: {count}")
    return "\n".join(lines) + "\n"


def build_confirm_text(data: dict, run_date: datetime) -> str:
    info_text = data.get("original_text") or ", ".join(filter(None, [
        data.get("phone"),
        data.get("name"),
        data.get("address"),
        data.get("description"),
    ]))
    return (
        f"{ACTIVE_SCENARIO.text('confirm.title')}\n\n"
        f"{ACTIVE_SCENARIO.text('confirm.info', info=escape_text(info_text))}\n\n"
        f"{ACTIVE_SCENARIO.text('confirm.reminder', reminder=run_date.strftime('%d.%m.%Y в %H:%M'))}\n\n"
        f"{ACTIVE_SCENARIO.text('confirm.question')}"
    )


def get_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("cancel"), callback_data="cancel_add")]
        ]
    )


def get_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("confirm"), callback_data="confirm_yes"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("change"), callback_data="confirm_no"),
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("cancel"), callback_data="cancel_add"),
            ],
        ]
    )
