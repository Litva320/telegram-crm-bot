"""
Business scenario configuration.

The bot core stays the same: cards, operators, reminders, archive, stats.
This file describes the business-specific words, result buttons, and actions.
To adapt the MVP for another niche, start here before changing routers/services.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
import re

import pytz


@dataclass(frozen=True)
class ResultAction:
    code: str
    callback_key: str
    button_text: str
    title: str
    closes_card: bool = False
    needs_reminder: bool = False
    asks_request_number: bool = False
    status_line: str | None = None
    close_reason: str | None = None


@dataclass(frozen=True)
class CardField:
    key: str
    label: str
    required: bool
    legacy_column: str
    parser: str = "line"


@dataclass(frozen=True)
class DateTimePreset:
    key: str
    label: str
    amount: int
    unit: str


@dataclass(frozen=True)
class BusinessScenario:
    key: str
    business_name: str
    card_singular: str
    card_plural: str
    lead_label: str
    waiting_status_text: str
    initial_result_code: str
    result_actions: tuple[ResultAction, ...]
    timezone: str
    texts: dict[str, str]
    menu_buttons: dict[str, str]
    card_fields: tuple[CardField, ...]
    datetime_presets: tuple[DateTimePreset, ...]

    @property
    def new_card_button(self) -> str:
        return self.menu("new_card")

    @property
    def result_map(self) -> dict[str, str]:
        return {action.callback_key: action.code for action in self.result_actions}

    @property
    def result_text(self) -> dict[str, str]:
        return {action.code: action.title for action in self.result_actions}

    @property
    def status_lines(self) -> dict[str, str]:
        return {
            action.code: action.status_line
            for action in self.result_actions
            if action.status_line
        }

    @property
    def close_result_codes(self) -> set[str]:
        return {
            action.code
            for action in self.result_actions
            if action.closes_card or action.asks_request_number
        }

    @property
    def reminder_result_codes(self) -> set[str]:
        return {
            action.code
            for action in self.result_actions
            if action.needs_reminder
        }

    def action_by_code(self, code: str | None) -> ResultAction | None:
        if not code:
            return None
        for action in self.result_actions:
            if action.code == code:
                return action
        return None

    def action_by_callback(self, callback_key: str | None) -> ResultAction | None:
        if not callback_key:
            return None
        for action in self.result_actions:
            if action.callback_key == callback_key:
                return action
        return None

    def close_reason_for(self, code: str) -> str:
        action = self.action_by_code(code)
        if action and action.close_reason:
            return action.close_reason
        return code

    @property
    def timezone_obj(self):
        return pytz.timezone(self.timezone)

    @property
    def datetime_preset_labels(self) -> dict[str, str]:
        return {preset.key: preset.label for preset in self.datetime_presets}

    def text(self, key: str, **kwargs) -> str:
        template = self.texts[key]
        values = {
            "business_name": self.business_name,
            "card_singular": self.card_singular,
            "card_plural": self.card_plural,
            "lead_label": self.lead_label,
            **kwargs,
        }
        return template.format(**values)

    def menu(self, key: str) -> str:
        return self.menu_buttons[key]

    def field(self, key: str) -> CardField:
        for field in self.card_fields:
            if field.key == key:
                return field
        raise KeyError(key)

    @property
    def required_card_fields(self) -> tuple[CardField, ...]:
        return tuple(field for field in self.card_fields if field.required)

    def first_missing_required_field(self, data: dict) -> CardField | None:
        for field in self.required_card_fields:
            if not data.get(field.legacy_column):
                return field
        return None

    def card_fields_hint(self) -> str:
        labels = [field.label for field in self.card_fields]
        optional = self.text("field.optional_suffix")
        if labels:
            labels[-1] = f"{labels[-1]} {optional}"
        return ", ".join(labels)


ISP_TEXTS = {
    "access.database_error": "🚫 Ошибка доступа к базе данных.",
    "access.admin_only": "🚫 Доступ только для администратора.",
    "access.card_denied": "🚫 Нет доступа к этой карточке.",
    "access.card_denied_short": "🚫 Нет доступа.",
    "access.transfer_own_only": "🚫 Можно передать только свою карточку.",
    "error.generic": "❌ Ошибка: {error}",
    "error.save": "❌ Ошибка сохранения: {error}",
    "app.choose_action": "Выберите действие 👇",
    "app.cancelled": "❌ <b>Отменено.</b>\n\n{choose_action}",
    "app.main_menu_title": "🏠 <b>Главное меню</b>",
    "operator.welcome": "{role_emoji} <b>Добро пожаловать, {name}!</b>\n\nРоль: {role}\n\nВыберите действие 👇",
    "operator.registered": "✅ <b>Вы зарегистрированы!</b>\n\n👤 Telegram ID: <code>{telegram_id}</code>\n📛 Username: @{username}\n👑 Роль: {role}",
    "operator.role_admin": "admin",
    "operator.role_operator": "operator",
    "operator.sender_admin": "администратором",
    "operator.sender_operator": "оператором",
    "operator.button": "👤 {name}",
    "field.optional_suffix": "(необязательно)",
    "field.unknown_name": "Неизвестно",
    "card.new_title": "📝 <b>Новый абонент</b>",
    "card.enter_data": "Введите данные: {fields}.",
    "card.phone_missing": "⚠️ Не удалось найти телефон. Введите данные ещё раз:",
    "card.required_missing": "⚠️ Не удалось найти {field}. Введите данные ещё раз:",
    "card.data_accepted": "✅ <b>Данные приняты!</b>\n\n📋 <b>Информация про абонента:</b> {info}\n\n🕒 <b>Когда нужно перезвонить?</b>",
    "card.saved": "✅ <b>Абонент сохранён!</b>\n\n🕒 <b>Напоминание:</b> {reminder}\n\n📋 <b>Информация про абонента:</b> {info}\n\n<i>Бот пришлёт уведомление в назначенное время 🔔</i>",
    "card.not_found": "❌ Карточка не найдена.",
    "card.not_found_db": "❌ Карточка не найдена в базе.",
    "card.already_closed": "🚫 Карточка уже закрыта.",
    "card.closed": "✅ <b>Карточка закрыта!</b>\n\n📋 <b>Информация про абонента:</b>\n{info}\n\n📝 <b>Номер заявки:</b> {request_number}",
    "card.closed_inline": "<i>Карточка абонента {subscriber_label} закрыта.</i>",
    "card.deleted": "✅ Карточка удалена.",
    "card.already_deleted": "❌ Карточка уже удалена.",
    "card.detail_title": "📂 <b>Карточка абонента</b>",
    "card.process_title": "📞 <b>Обработка карточки</b>",
    "card.process_prompt": "📞 <b>Обработка карточки</b>\n\n📋 <b>Информация:</b>\n{info}\n\n📲 Выберите результат звонка:",
    "card.edit_title": "✏️ <b>Редактирование карточки</b>",
    "card.edit_prompt": "✏️ <b>Редактирование карточки</b>\n\nТекущее описание:\n<code>{current}</code>\n\nВведите новое описание ({fields}):",
    "card.edit_saved": "✅ <b>Данные обновлены!</b>\n\nХотите установить новое время напоминания?",
    "card.delete_prompt": "🗑 <b>Удалить карточку?</b>\n\n{info}\n\n⚠️ Действие необратимо!",
    "card.transfer_pick": "🔀 <b>Выберите оператора для передачи карточки:</b>",
    "card.transfer_no_targets": "❌ Нет других операторов для передачи.",
    "card.transfer_operator_missing": "❌ Оператор не найден.",
    "card.transfer_done": "✅ Карточка передана <b>{operator_name}</b>.",
    "card.transfer_notification": "📬 <b>Вам передана карточка</b>\n\n{time_info}📝 {info}\n\n<i>Карточка передана {sender_label} {sender_name}</i>",
    "card.transfer_call_now": "⚡ <b>Звонить сейчас!</b>\n\n",
    "card.transfer_call_at": "🕒 <b>Позвонить:</b> {reminder}\n\n",
    "card.initial_comment": "Первичное создание карточки",
    "card.edit_reschedule_comment": "Перенос при редактировании на {time_label}",
    "card.transfer_comment": "Передано от {from_operator} к {to_operator}",
    "call.reschedule_comment": "Перенос на {time_label}",
    "card.request_number_empty": "⚠️ Номер заявки не может быть пустым. Введите номер:",
    "card.request_number_prompt": "📝 <b>Введите номер заявки:</b>",
    "card.reenter_data": "✏️ Отменено. Введите данные заново:",
    "card.example_input": "📝 <b>Новый абонент</b>\n\n<code>+79991234567\nИван Иванов\nул. Пушкина, д. 1</code>",
    "list.no_active": "📭 Нет активных карточек",
    "list.open_title": "📋 <b>Активные карточки</b> ({count}):",
    "list.archive_title": "Архив",
    "list.no_cards": "📭 {title}\n\nУ вас нет карточек.",
    "list.no_cards_admin": "📭 {title}\n\nНет карточек.",
    "list.more_cards": "... и ещё {count} карточек",
    "list.title_with_count": "📋 <b>{title}</b> ({count}):",
    "list.operator_group": "👤 <b>@{operator_name}</b>",
    "stats.title": "📊 <b>Статистика</b>",
    "stats.block_title": "📊 <b>Статистика:</b>",
    "stats.total": "📁 Всего карточек: {count}",
    "stats.open": "📂 Открыто: {count}",
    "stats.created_today": "📅 Сегодня создано: {count}",
    "stats.closed_today": "📅 Сегодня закрыто: {count}",
    "stats.all_operators_title": "📊 <b>Статистика по всем операторам</b>",
    "stats.closed": "✅ Закрыто: {count}",
    "admin.pick_operator": "👥 <b>Выберите оператора:</b>",
    "admin.no_operators": "❌ Нет зарегистрированных операторов.",
    "admin.operator_cards": "📋 {name}",
    "admin.operator_fallback": "Оператор #{operator_id}",
    "admin.archive_all_title": "Архив всех операторов",
    "admin.archive_operator_title": "Архив: {operator_name}",
    "admin.export_caption": "📥 <b>Экспорт данных</b>\nВсего карточек: {count}",
    "admin.export_progress": "⏳ Формирую файл...",
    "admin.export_error": "❌ Ошибка экспорта: {error}",
    "admin.all_stats_button": "📊 Статистика всех",
    "admin.operator_line": "• {name} (@{username})",
    "admin.stats_operator_line": "👤 <b>@{username}</b>\n   📁 Всего: {total} | 📂 Открыто: {open} | ✅ Закрыто: {closed}",
    "reminder.title": "📞 <b>Напоминание</b>",
    "reminder.info": "📋 <b>Информация про абонента:</b>",
    "reminder.pick_result": "📲 Выберите результат звонка:",
    "reminder.rescheduled": "✅ <b>Напоминание перенесено!</b>\n📌 Результат: <b>{result}</b>\n🕒 Новое время: <b>{reminder}</b>\n\n<i>Бот пришлёт уведомление в назначенное время 🔔</i>",
    "reminder.set": "✅ <b>Напоминание установлено!</b>\n🕒 Новое время: <b>{reminder}</b>\n\n",
    "reminder.need_callback": "⏳ <b>Нужно перезвонить</b>\n\n📋 <b>Информация про абонента:</b>\n{info}\n\n🕒 <b>Когда перезвонить?</b>",
    "datetime.manual_prompt": "✍️ Введите дату и время:\n\n<code>15.04.2026 14:30</code>",
    "datetime.parse_failed": "❌ Не удалось распознать дату. Формат: <code>15.04.2026 14:30</code>",
    "confirm.title": "📋 <b>Проверьте данные перед сохранением:</b>",
    "confirm.info": "📋 <b>Информация про абонента:</b> {info}",
    "confirm.reminder": "🕒 <b>Напоминание:</b> {reminder}",
    "confirm.question": "Всё верно?",
    "status.line": "📌 <b>Статус:</b> {status}",
    "status.default": "📌 <b>Статус:</b> 🆕 Ожидает звонка",
    "operator.fallback": "Оператор",
    "operator.id_label": "ID:{operator_id}",
    "operator.username_missing": "—",
    "subscriber.fallback": "абонент",
    "csv.header_with_operator": "Оператор;Имя;Телефон;Адрес;Описание;Статус;Последний результат;Кол-во звонков;Создано;Закрыто;Причина закрытия",
    "csv.header": "ID;Имя;Телефон;Адрес;Описание;Статус;Последний результат;Кол-во звонков;Создано;Закрыто;Причина закрытия",
}


ISP_MENU_BUTTONS = {
    "start": "🚀 Start",
    "new_card": "➕ Новый абонент",
    "my_cards": "📋 Мои карточки",
    "operator_cards": "👥 Карточки операторов",
    "stats": "📊 Статистика",
    "archive": "📦 Архив",
    "archive_all": "📦 Архив всех операторов",
    "export_csv": "📥 Выгрузить CSV",
    "main_menu": "🏠 В меню",
    "back_to_operators": "🔙 К операторам",
    "back_to_cards": "🔙 К карточкам",
    "back_to_open": "🔙 К открытым",
    "back_to_list": "🔙 Назад к списку",
    "edit": "✏️ Редактировать",
    "delete": "🗑 Удалить",
    "process_now": "📞",
    "transfer": "🔀 Передать",
    "transfer_other": "🔀 Передать другому",
    "delete_yes": "✅ Да, удалить",
    "cancel": "❌ Отмена",
    "manual_time": "✍️ Своё время",
    "skip": "⏭️ Оставить как есть",
    "confirm": "✅ Подтвердить",
    "change": "✏️ Изменить",
    "page_prev": "◀️ Назад",
    "page_next": "Вперёд ▶️",
}


ISP_SCENARIO = BusinessScenario(
    key="isp_crm",
    business_name="ISP CRM",
    card_singular="абонент",
    card_plural="абоненты",
    lead_label="абонента",
    waiting_status_text="➕ Ожидает звонка",
    initial_result_code="perezvonet",
    timezone="Europe/Kyiv",
    texts=ISP_TEXTS,
    menu_buttons=ISP_MENU_BUTTONS,
    card_fields=(
        CardField(key="phone", label="телефон", required=True, legacy_column="phone", parser="phone"),
        CardField(key="name", label="имя", required=False, legacy_column="name", parser="line"),
        CardField(key="address", label="адрес", required=False, legacy_column="address", parser="line"),
        CardField(key="description", label="описание", required=False, legacy_column="description", parser="rest"),
    ),
    datetime_presets=(
        DateTimePreset(key="dt_1h", label="⏳ Через час", amount=1, unit="hours"),
        DateTimePreset(key="dt_1d", label="📅 Через день", amount=1, unit="days"),
        DateTimePreset(key="dt_3d", label="📅 Через 3 дня", amount=3, unit="days"),
        DateTimePreset(key="dt_1w", label="📅 Через неделю", amount=1, unit="weeks"),
    ),
    result_actions=(
        ResultAction(
            code="dozvon_zayavka",
            callback_key="success",
            button_text="✅ Заявка",
            title="📞 Дозвон! Заявка оформлена ✅",
            asks_request_number=True,
            close_reason="dozvon_zayavka",
        ),
        ResultAction(
            code="dozvon_otkaz",
            callback_key="fail",
            button_text="❌ Отказ",
            title="❌ Абонент отказался",
            closes_card=True,
            close_reason="dozvon_otkaz",
        ),
        ResultAction(
            code="nedozvon_1",
            callback_key="no1",
            button_text="⏳ Недозвон 1",
            title="⏳ Недозвон 1",
            needs_reminder=True,
            status_line="⏳ Недозвон 1",
        ),
        ResultAction(
            code="nedozvon_2",
            callback_key="no2",
            button_text="⏳ Недозвон 2",
            title="⏳ Недозвон 2",
            needs_reminder=True,
            status_line="⏳ Недозвон 2",
        ),
        ResultAction(
            code="nedozvon_3",
            callback_key="no3",
            button_text="⏳ Недозвон 3",
            title="⏳ Недозвон 3 (отказ)",
            closes_card=True,
            close_reason="nedozvon_3",
        ),
        ResultAction(
            code="perezvonet",
            callback_key="callback",
            button_text="🔄 Перезвонить",
            title="🔄 Перезвонить",
            needs_reminder=True,
            status_line="🔄 Перезвонить",
        ),
    ),
)


SCENARIOS = {
    ISP_SCENARIO.key: ISP_SCENARIO,
}


def _load_active_scenario() -> BusinessScenario:
    scenario_key = os.getenv("BUSINESS_SCENARIO", ISP_SCENARIO.key)
    return SCENARIOS.get(scenario_key, ISP_SCENARIO)


ACTIVE_SCENARIO = _load_active_scenario()


def get_result_action(code: str | None) -> ResultAction | None:
    return ACTIVE_SCENARIO.action_by_code(code)


def parse_card_input(text: str) -> dict[str, str | None]:
    """
    Parse free-form card input into legacy fields.

    The original text is still the source of truth for display, while these
    fields keep exports, search, and future integrations practical.
    """
    clean_text = text.strip()
    phone_match = re.search(r"\+?\d[\d\s\-\(\)]{8,}", clean_text)
    phone = phone_match.group().strip() if phone_match else ""
    remaining = re.sub(r"\+?\d[\d\s\-\(\)]{8,}", "", clean_text).strip()

    lines = [line.strip() for line in remaining.split("\n") if line.strip()]
    parsed_by_key: dict[str, str | None] = {}
    line_index = 0

    for field in ACTIVE_SCENARIO.card_fields:
        if field.parser == "phone":
            parsed_by_key[field.key] = phone
        elif field.parser == "line":
            parsed_by_key[field.key] = lines[line_index] if len(lines) > line_index else ""
            line_index += 1
        elif field.parser == "rest":
            parsed_by_key[field.key] = " ".join(lines[line_index:]) if len(lines) > line_index else None
        else:
            parsed_by_key[field.key] = ""

    if not parsed_by_key.get("name"):
        parsed_by_key["name"] = ACTIVE_SCENARIO.text("field.unknown_name")
    if not parsed_by_key.get("address"):
        parsed_by_key["address"] = lines[0] if lines else ""

    result = {field.legacy_column: parsed_by_key.get(field.key) for field in ACTIVE_SCENARIO.card_fields}
    result["original_text"] = clean_text
    return result
