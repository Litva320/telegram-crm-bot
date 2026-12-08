from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

from config.business import ACTIVE_SCENARIO


def get_start_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ACTIVE_SCENARIO.menu("start"))]
        ],
        resize_keyboard=True,
        persistent=True
    )


def get_operator_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ACTIVE_SCENARIO.new_card_button)],
            [KeyboardButton(text=ACTIVE_SCENARIO.menu("my_cards"))]
        ],
        resize_keyboard=True,
        persistent=True
    )


def get_admin_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ACTIVE_SCENARIO.new_card_button)],
            [KeyboardButton(text=ACTIVE_SCENARIO.menu("my_cards"))],
            [KeyboardButton(text=ACTIVE_SCENARIO.menu("operator_cards"))]
        ],
        resize_keyboard=True,
        persistent=True
    )
