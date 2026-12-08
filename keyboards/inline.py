from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from config.business import ACTIVE_SCENARIO


def get_card_actions_keyboard(subscriber_id: int, is_admin: bool = False) -> InlineKeyboardMarkup:
    """Клавиатура действий для открытой карточки."""
    rows = [
        [
            InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("edit"), callback_data=f"card_edit_{subscriber_id}"),
            InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("delete"), callback_data=f"card_delete_{subscriber_id}"),
        ],
        [
            InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("back_to_list"), callback_data="card_back_to_list"),
        ]
    ]
    if is_admin:
        rows[0].append(
            InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("transfer"), callback_data=f"card_transfer_{subscriber_id}")
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_delete_confirm_keyboard(subscriber_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("delete_yes"), callback_data=f"card_del_yes_{subscriber_id}"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("cancel"), callback_data=f"card_del_no_{subscriber_id}"),
            ]
        ]
    )


def get_transfer_operators_keyboard(operators: list, subscriber_id: int) -> InlineKeyboardMarkup:
    """Клавиатура выбора оператора для передачи карточки."""
    rows = []
    for op in operators:
        name = op.get("first_name") or op.get("username") or ACTIVE_SCENARIO.text("operator.id_label", operator_id=op["id"])
        rows.append([
            InlineKeyboardButton(
                text=ACTIVE_SCENARIO.text("operator.button", name=name),
                callback_data=f"transfer_to_{op['id']}_{subscriber_id}"
            )
        ])
    rows.append([
        InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("cancel"), callback_data=f"card_open_{subscriber_id}")
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_datetime_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_1h"], callback_data="dt_1h"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_1d"], callback_data="dt_1d")
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_3d"], callback_data="dt_3d"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_1w"], callback_data="dt_1w")
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("manual_time"), callback_data="dt_manual")
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("cancel"), callback_data="cancel_add")
            ]
        ]
    )


def get_edit_datetime_keyboard(subscriber_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_1h"], callback_data="dt_1h"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_1d"], callback_data="dt_1d")
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_3d"], callback_data="dt_3d"),
                InlineKeyboardButton(text=ACTIVE_SCENARIO.datetime_preset_labels["dt_1w"], callback_data="dt_1w")
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("manual_time"), callback_data="dt_manual")
            ],
            [
                InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("skip"), callback_data=f"edit_skip_{subscriber_id}")
            ]
        ]
    )


def get_result_keyboard(subscriber_id: str) -> InlineKeyboardMarkup:
    rows = []
    actions = list(ACTIVE_SCENARIO.result_actions)
    for i in range(0, len(actions), 2):
        row = []
        for action in actions[i:i + 2]:
            row.append(
                InlineKeyboardButton(
                    text=action.button_text,
                    callback_data=f"res_{action.callback_key}_{subscriber_id}"
                )
            )
        rows.append(row)

    rows.append([
        InlineKeyboardButton(text=ACTIVE_SCENARIO.menu("transfer_other"), callback_data=f"card_transfer_{subscriber_id}")
    ])

    return InlineKeyboardMarkup(
        inline_keyboard=rows
    )
