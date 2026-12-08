from aiogram.fsm.state import State, StatesGroup


class AddSubscriberStates(StatesGroup):
    waiting_for_data = State()
    waiting_for_datetime = State()
    waiting_for_manual_datetime = State()
    waiting_for_confirm = State()
    waiting_for_request_number = State()


class RescheduleStates(StatesGroup):
    waiting_for_datetime = State()
    waiting_for_manual_datetime = State()


class CardEditStates(StatesGroup):
    waiting_for_text = State()
    waiting_for_datetime = State()
    waiting_for_manual_datetime = State()


class CardDeleteStates(StatesGroup):
    waiting_for_confirm = State()


class TransferStates(StatesGroup):
    waiting_for_operator = State()
