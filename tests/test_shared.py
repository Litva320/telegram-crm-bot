import unittest
from unittest.mock import AsyncMock
from datetime import datetime
import importlib

from app.shared.access import can_access_card
from app.shared.formatting import format_card_text, format_stats_block, subscriber_display_name
from app.shared.router import noop_callback
from config.business import ACTIVE_SCENARIO, parse_card_input
from keyboards.inline import get_result_keyboard
from keyboards.reply import get_operator_keyboard


class ScenarioConfigTests(unittest.TestCase):
    def test_result_mapping_keeps_isp_defaults(self):
        self.assertEqual(ACTIVE_SCENARIO.result_map["success"], "dozvon_zayavka")
        self.assertEqual(ACTIVE_SCENARIO.result_map["callback"], "perezvonet")
        self.assertTrue(ACTIVE_SCENARIO.action_by_callback("no1").needs_reminder)
        self.assertTrue(ACTIVE_SCENARIO.action_by_callback("success").asks_request_number)

    def test_parse_card_input_extracts_legacy_fields(self):
        parsed = parse_card_input("+380991112233\nИван\nКиев\nХочет подключение")

        self.assertEqual(parsed["phone"], "+380991112233")
        self.assertEqual(parsed["name"], "Иван")
        self.assertEqual(parsed["address"], "Киев")
        self.assertEqual(parsed["description"], "Хочет подключение")
        self.assertIn("Иван", parsed["original_text"])

    def test_timezone_comes_from_active_scenario(self):
        self.assertEqual(ACTIVE_SCENARIO.timezone, "Europe/Kyiv")
        self.assertEqual(ACTIVE_SCENARIO.timezone_obj.zone, "Europe/Kyiv")

    def test_required_phone_field_drives_missing_phone_validation_contract(self):
        required_keys = [field.key for field in ACTIVE_SCENARIO.required_card_fields]
        parsed = parse_card_input("Иван\nКиев")

        self.assertEqual(required_keys, ["phone"])
        self.assertEqual(parsed["phone"], "")
        self.assertEqual(ACTIVE_SCENARIO.field("phone").legacy_column, "phone")

    def test_text_placeholders_and_menu_labels_render(self):
        saved = ACTIVE_SCENARIO.text("card.saved", reminder="07.05.2026 в 11:30", info="Иван")

        self.assertIn("07.05.2026 в 11:30", saved)
        self.assertEqual(ACTIVE_SCENARIO.menu("my_cards"), "📋 Мои карточки")

    def test_operator_keyboard_uses_scenario_menu_labels(self):
        keyboard = get_operator_keyboard()

        self.assertEqual(keyboard.keyboard[0][0].text, ACTIVE_SCENARIO.menu("new_card"))
        self.assertEqual(keyboard.keyboard[1][0].text, ACTIVE_SCENARIO.menu("my_cards"))

    def test_result_keyboard_callbacks_are_covered_by_scenario_map(self):
        keyboard = get_result_keyboard("42")
        result_callbacks = [
            button.callback_data
            for row in keyboard.inline_keyboard
            for button in row
            if button.callback_data.startswith("res_")
        ]

        callback_keys = {
            callback.removeprefix("res_").removesuffix("_42")
            for callback in result_callbacks
        }

        self.assertEqual(callback_keys, set(ACTIVE_SCENARIO.result_map))
        for callback_key in callback_keys:
            self.assertIsNotNone(ACTIVE_SCENARIO.action_by_callback(callback_key))


class FormattingTests(unittest.TestCase):
    def test_stats_block_uses_scenario_close_actions(self):
        text = format_stats_block({
            "open_count": 2,
            "close_reason_counts": {
                "dozvon_zayavka": 3,
                "dozvon_otkaz": 1,
                "nedozvon_3": 4,
            },
        })

        self.assertIn("📂 Открыто: 2", text)
        self.assertIn("📞 Дозвон! Заявка оформлена ✅: 3", text)
        self.assertIn("❌ Абонент отказался: 1", text)
        self.assertIn("⏳ Недозвон 3 (отказ): 4", text)

    def test_format_card_text_escapes_user_text_and_shows_reminder(self):
        business_tz = ACTIVE_SCENARIO.timezone_obj
        text = format_card_text(
            {
                "id": 1,
                "last_result": "perezvonet",
                "call_count": 2,
                "original_text": "<b>unsafe</b>",
                "next_reminder_at": business_tz.localize(datetime(2026, 5, 7, 11, 30)),
            },
            index=1,
        )

        self.assertIn("🔄 Перезвонить (2x)", text)
        self.assertIn("&lt;b&gt;unsafe&lt;/b&gt;", text)
        self.assertIn("07.05.2026 11:30", text)

    def test_subscriber_display_name_falls_back_to_phone(self):
        self.assertEqual(
            subscriber_display_name({"name": None, "phone": "+380991112233"}),
            "+380991112233",
        )
        self.assertEqual(subscriber_display_name({"name": None, "phone": None}), "абонент")


class AccessTests(unittest.TestCase):
    def test_can_access_card_allows_owner_or_admin(self):
        subscriber = {"operator_id": 10}

        self.assertTrue(can_access_card({"id": 10, "role": "operator"}, subscriber))
        self.assertTrue(can_access_card({"id": 11, "role": "admin"}, subscriber))
        self.assertFalse(can_access_card({"id": 11, "role": "operator"}, subscriber))


class SmokeTests(unittest.TestCase):
    def test_app_routers_import(self):
        from app.routers import routers

        self.assertEqual(len(routers), 8)

    def test_core_modules_import_without_network_calls(self):
        modules = [
            "main",
            "config.business",
            "app.routers",
            "database.database",
            "utils.scheduler",
        ]

        for module in modules:
            with self.subTest(module=module):
                self.assertIsNotNone(importlib.import_module(module))

    def test_noop_callback_answers(self):
        callback = type("FakeCallback", (), {"answer": AsyncMock()})()

        import asyncio
        asyncio.run(noop_callback(callback))

        callback.answer.assert_awaited_once_with()


if __name__ == "__main__":
    unittest.main()
