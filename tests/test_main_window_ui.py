from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea

from ocr_translator.app_controller import AppController
from ocr_translator.config_manager import ApiConfig, AppConfig, REASONING_EFFORT_VALUES
from ocr_translator.main_window import MainWindow
from ocr_translator import theme


def sample_config() -> AppConfig:
    return AppConfig(
        ocr_api_configs=[
            ApiConfig(
                profile_id="ocr-a", profile_name="OCR A",
                base_url="https://ocr.example/v1",
                model_name="custom-vision-a", reasoning_effort="low",
            ),
            ApiConfig(
                profile_id="ocr-b", profile_name="OCR B",
                base_url="https://ocr.example/v1",
                model_name="custom-vision-b", reasoning_effort="medium",
            ),
        ],
        selected_ocr_api_config_id="ocr-a",
        translation_api_configs=[
            ApiConfig(
                profile_id="translation-a", profile_name="Translation A",
                base_url="https://translation.example/v1",
                model_name="custom-translator", reasoning_effort="high",
            ),
        ],
        selected_translation_api_config_id="translation-a",
    )


class MainWindowUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.window = MainWindow()
        self.window.set_config(sample_config())
        self.window.show()
        self.app.processEvents()

    def tearDown(self) -> None:
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def choose_effort(self, value: str) -> None:
        combo = self.window.reasoning_effort_combo
        index = combo.findData(value)
        self.assertGreaterEqual(index, 0)
        combo.setCurrentIndex(index)

    def test_reasoning_options_distinguish_default_from_explicit_none(self) -> None:
        combo = self.window.reasoning_effort_combo
        self.assertEqual(
            [combo.itemData(i) for i in range(combo.count())],
            ["", *REASONING_EFFORT_VALUES],
        )
        self.assertNotEqual(combo.findData(""), combo.findData("none"))
        self.assertFalse(combo.isEditable())
        self.assertEqual(combo.accessibleName(), "思考程度")

    def test_set_and_get_config_keep_each_roles_effort(self) -> None:
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "low")
        self.window.switch_config_role("translation")
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "high")
        restored = self.window.get_config()
        self.assertEqual([p.reasoning_effort for p in restored.ocr_api_configs], ["low", "medium"])
        self.assertEqual(restored.translation_api_configs[0].reasoning_effort, "high")
        self.assertEqual(restored.selected_ocr_api_config_id, "ocr-a")

    def test_role_switch_keeps_independent_unsaved_edits(self) -> None:
        self.choose_effort("xhigh")
        self.window.switch_config_role("translation")
        self.choose_effort("none")
        self.window.switch_config_role("ocr")
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "xhigh")
        config = self.window.get_config()
        self.assertEqual(config.ocr_api_configs[0].reasoning_effort, "xhigh")
        self.assertEqual(config.translation_api_configs[0].reasoning_effort, "none")

    def test_profile_switch_preserves_previous_draft(self) -> None:
        self.choose_effort("minimal")
        self.window.api_profile_combo.setCurrentIndex(
            self.window.api_profile_combo.findData("ocr-b")
        )
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "medium")
        self.choose_effort("high")
        self.window.api_profile_combo.setCurrentIndex(
            self.window.api_profile_combo.findData("ocr-a")
        )
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "minimal")
        self.assertEqual(
            [p.reasoning_effort for p in self.window.get_config().ocr_api_configs],
            ["minimal", "high"],
        )

    def test_new_profile_starts_with_default_and_delete_keeps_other_values(self) -> None:
        self.choose_effort("xhigh")
        self.window.create_api_profile()
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "")
        self.assertEqual(self.window.model_name_combo.currentText(), "")
        self.window.delete_current_api_profile()
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "xhigh")
        self.assertEqual(len(self.window.get_config().ocr_api_configs), 2)

    def test_profile_snapshot_is_a_deep_clone_with_effort(self) -> None:
        self.choose_effort("none")
        self.window.update_current_api_profile()
        ocr, _, translation, _ = self.window.get_api_profiles_snapshot()
        self.assertEqual(ocr[0].reasoning_effort, "none")
        self.assertEqual(translation[0].reasoning_effort, "high")
        ocr[0].reasoning_effort = "xhigh"
        translation[0].reasoning_effort = "low"
        self.assertEqual(self.window.get_config().ocr_api_configs[0].reasoning_effort, "none")
        self.assertEqual(
            self.window.get_config().translation_api_configs[0].reasoning_effort, "high"
        )

    def test_get_config_does_not_mutate_original_config(self) -> None:
        source = sample_config()
        self.window.set_config(source)
        self.choose_effort("high")
        restored = self.window.get_config()
        restored.ocr_api_configs[0].reasoning_effort = "none"
        self.assertEqual(source.ocr_api_configs[0].reasoning_effort, "low")
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "high")

    def test_invalid_config_effort_falls_back_in_the_ui(self) -> None:
        config = sample_config()
        config.ocr_api_configs[0].reasoning_effort = "unsupported"
        self.window.set_config(config)
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "")
        self.assertEqual(self.window.model_name_combo.currentText(), "custom-vision-a")

    def test_navigation_and_service_segments_are_keyboard_accessible(self) -> None:
        for button in self.window._nav_buttons.values():
            self.assertEqual(button.focusPolicy(), Qt.FocusPolicy.StrongFocus)
        self.assertEqual(
            self.window.sidebar_toggle_button.focusPolicy(), Qt.FocusPolicy.StrongFocus
        )
        for segment in (
            self.window.settings_pages.role_segment,
            self.window.settings_pages.prompt_service_segment,
        ):
            self.assertEqual(
                segment.button("translation").focusPolicy(), Qt.FocusPolicy.StrongFocus
            )
        QTest.keyClick(self.window._nav_buttons["results"], Qt.Key.Key_Space)
        self.assertEqual(self.window.current_page_key(), "results")
        QTest.keyClick(
            self.window.settings_pages.role_segment.button("translation"), Qt.Key.Key_Space
        )
        self.assertEqual(self.window.get_active_config_role(), "translation")

    def test_page_transition_cleans_up_effects_after_rapid_navigation(self) -> None:
        self.window.show_page("results")
        self.window.show_page("api")
        animation = self.window._page_animation
        self.assertIsNotNone(animation)
        completed = QSignalSpy(animation.finished)
        self.assertTrue(completed.wait(1000))
        self.assertIsNone(self.window._page_animation)
        self.assertEqual(self.window._page_effects, {})
        self.assertIsNone(self.window.page_stack.currentWidget().graphicsEffect())

    def test_save_buttons_still_use_the_controllers_single_signal_entry(self) -> None:
        spy = QSignalSpy(self.window.save_button.clicked)
        for button in self.window.settings_pages.save_buttons:
            button.click()
        self.assertEqual(len(spy), 3)

    def test_fetch_lock_keeps_profile_target_and_effort(self) -> None:
        self.window.set_models_fetching(True)
        self.assertFalse(self.window.api_profile_combo.isEnabled())
        self.assertFalse(self.window.model_name_combo.isEnabled())
        self.assertFalse(self.window.settings_pages.role_segment.isEnabled())
        self.assertTrue(
            self.window.cancel_fetch_models_button.isVisibleTo(
                self.window.settings_pages.pages["api"]
            )
        )
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "low")
        self.window.set_models_fetching(False)
        self.assertTrue(self.window.api_profile_combo.isEnabled())
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "low")

    def test_overview_config_entries_cannot_bypass_models_fetch_lock(self) -> None:
        self.window.show_page("api", animate=False)
        self.window.set_models_fetching(True)
        self.window.show_page("overview", animate=False)
        for button in self.window._profile_config_buttons.values():
            self.assertFalse(button.isEnabled())
            button.click()
        self.window._open_config_drawer_for_role("translation")
        self.assertEqual(self.window.get_active_config_role(), "ocr")
        self.assertEqual(self.window.current_page_key(), "overview")
        self.window.set_models_fetch_cancelling()
        self.assertFalse(self.window._profile_config_buttons["translation"].isEnabled())
        self.window.set_models_fetching(False)
        self.window._profile_config_buttons["translation"].click()
        self.assertEqual(self.window.get_active_config_role(), "translation")
        self.assertEqual(self.window.current_page_key(), "api")

    def test_fetch_and_cancel_controls_fit_the_small_window(self) -> None:
        self.window.resize(900, 560)
        self.window.set_sidebar_collapsed(False, animate=False)
        self.window.show_page("api", animate=False)
        for role in ("ocr", "translation"):
            self.window.switch_config_role(role)
            self.window.set_models_fetching(True)
            for cancelling in (False, True):
                if cancelling:
                    self.window.set_models_fetch_cancelling()
                self.app.processEvents()
                scroll = self.window.page_stack.currentWidget().findChild(QScrollArea)
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                self.assertLessEqual(scroll.widget().width(), scroll.viewport().width())
                for button in (
                    self.window.fetch_models_button, self.window.cancel_fetch_models_button,
                ):
                    self.assertGreaterEqual(button.width(), button.minimumSizeHint().width())
                self.assertGreaterEqual(self.window.model_name_combo.width(), 128)
            self.window.set_models_fetching(False)

    def test_service_toggles_immediately_match_programmatically_loaded_state(self) -> None:
        for value in (False, True, True):
            self.window.set_ocr_enabled(value)
            self.window.set_translation_enabled(value)
            self.window.set_display_visible(value)
            for toggle in (
                self.window.ocr_enabled_button,
                self.window.translation_enabled_button,
                self.window.display_toggle_button,
            ):
                self.assertEqual(toggle.offset, 1.0 if value else 0.0)
                self.assertEqual(toggle.isChecked(), value)

    def test_status_distinguishes_unconfigured_from_enabled(self) -> None:
        self.window.set_config(AppConfig())
        self.assertEqual(self.window.ocr_status_pill.text(), "未配置")
        self.assertEqual(self.window.translation_status_pill.text(), "未配置")
        self.window.set_config(sample_config())
        self.assertEqual(self.window.ocr_status_pill.text(), "已启用")
        self.window.set_ocr_enabled(False)
        self.assertEqual(self.window.ocr_status_pill.text(), "已停用")

    def test_equal_width_cards_and_no_horizontal_overflow_at_all_supported_sizes(self) -> None:
        config = sample_config()
        for profile in config.ocr_api_configs + config.translation_api_configs:
            profile.profile_name = "Very long profile " * 40
            profile.model_name = "custom-model-id-" * 40
        self.window.set_config(config)
        for width, height in ((900, 560), (1040, 680), (1120, 760)):
            self.window.resize(width, height)
            for collapsed in (False, True):
                self.window.set_sidebar_collapsed(collapsed, animate=False)
                for key in self.window._page_indices:
                    self.window.show_page(key, animate=False)
                    self.app.processEvents()
                    scroll = self.window.page_stack.currentWidget().findChild(QScrollArea)
                    with self.subTest(width=width, collapsed=collapsed, page=key):
                        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                        self.assertLessEqual(scroll.widget().width(), scroll.viewport().width())
                self.window.show_page("overview", animate=False)
                self.app.processEvents()
                cards = [
                    f for f in self.window.overview_page.findChildren(QFrame)
                    if f.objectName() == "StatusCard"
                ]
                self.assertEqual(len(cards), 3)
                self.assertLessEqual(
                    max(c.width() for c in cards) - min(c.width() for c in cards), 1
                )
                self.window.show_page("results", animate=False)
                self.app.processEvents()
                cards = [
                    f for f in self.window.results_page.findChildren(QFrame)
                    if f.objectName() in {"PreviewCard", "ResultCard"}
                ]
                self.assertLessEqual(abs(cards[0].width() - cards[1].width()), 1)

    def test_streaming_summary_is_incremental_and_does_not_change_text(self) -> None:
        deltas = ["原文\n", "Paragraph 1", "\n\n", "2026 年"]
        self.window.begin_ocr_stream()
        for delta in deltas:
            self.window.append_ocr_stream_text(delta)
        text = "".join(deltas)
        self.assertEqual(self.window.ocr_result_output.toPlainText(), text)
        self.assertEqual(self.window.get_ocr_result_text(), text)
        self.assertEqual(self.window.result_count_label.text(), f"{len(text):,} 字符")
        self.assertIn("正在识别", self.window.recent_result_label.toolTip())
        self.window.update_ocr_result(text)
        self.assertIn("Paragraph 1", self.window.recent_result_label.toolTip())
        self.assertEqual(self.window.get_ocr_result_text(), text)
        self.window.clear_ocr_result()
        self.assertEqual(self.window.result_count_label.text(), "0 字符")

    def test_preview_displays_actual_dimensions_and_resets(self) -> None:
        pixmap = QPixmap(1234, 567)
        pixmap.fill(Qt.GlobalColor.white)
        self.window.update_preview(pixmap)
        self.assertEqual(self.window.preview_size_label.text(), "1,234 × 567 px")
        self.window.update_preview(QPixmap())
        self.assertEqual(self.window.preview_size_label.text(), "尚未截图")

    def test_preview_rescales_to_its_real_bounds_after_page_and_window_changes(self) -> None:
        self.window.show_page("overview", animate=False)
        pixmap = QPixmap(1800, 1000)
        pixmap.fill(Qt.GlobalColor.white)
        self.window.update_preview(pixmap)
        for width, height, collapsed in ((1120, 760, False), (900, 560, False), (1120, 760, True)):
            self.window.resize(width, height)
            self.window.set_sidebar_collapsed(collapsed, animate=False)
            self.window.show_page("results", animate=False)
            self.app.processEvents()
            rendered = self.window.preview_label.pixmap().deviceIndependentSize()
            self.assertLessEqual(rendered.width(), self.window.preview_label.width())
            self.assertLessEqual(rendered.height(), self.window.preview_label.height())
            self.window.show_page("overview", animate=False)

    @unittest.skipUnless(hasattr(QFont, "Tag"), "Qt OpenType features require Qt 6.7+")
    def test_numbers_inherit_tabular_lining_font_features(self) -> None:
        for widget in (
            self.window.result_count_label, self.window.preview_size_label,
            self.window.model_name_combo, self.window.reasoning_effort_combo,
            self.window.ocr_result_output,
        ):
            with self.subTest(widget=widget.objectName()):
                self.assertEqual(widget.font().featureValue(QFont.Tag("tnum")), 1)
                self.assertEqual(widget.font().featureValue(QFont.Tag("lnum")), 1)
        self.assertEqual(
            self.window.ocr_result_output.document().defaultFont().featureValue(QFont.Tag("tnum")),
            1,
        )

    def test_informational_text_has_readable_contrast(self) -> None:
        def luminance(color: str) -> float:
            channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            values = [
                c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                for c in channels
            ]
            return sum(w * v for w, v in zip((0.2126, 0.7152, 0.0722), values))

        for text, surface in (
            (theme.INK_3, theme.WINDOW_BG),
            (theme.INK_3, theme.SURFACE_2),
            (theme.OK, theme.OK_SOFT),
            (theme.SURFACE, theme.BLUE),
        ):
            light, dark = sorted((luminance(text), luminance(surface)), reverse=True)
            self.assertGreaterEqual((light + 0.05) / (dark + 0.05), 4.5)

    def test_neutral_surfaces_and_no_decorative_emoji_or_shouting_copy(self) -> None:
        for color in (theme.WINDOW_BG, theme.SURFACE, theme.SURFACE_2, theme.SURFACE_3):
            self.assertEqual(color[1:3], color[3:5])
            self.assertEqual(color[3:5], color[5:7])
        self.assertLessEqual(theme.RADIUS_CARD, 24)
        self.assertNotIn("qlineargradient", self.window.styleSheet().lower())
        forbidden = re.compile(r"[\U0001f300-\U0001faff\u2600-\u27bf!！]")
        for label in self.window.findChildren(QLabel):
            self.assertIsNone(forbidden.search(label.text()), label.text())


class ModelsFetchUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.window = MainWindow()
        self.window.set_config(sample_config())
        self.messages: list[tuple[str, str]] = []
        self.controller = SimpleNamespace(
            main_window=self.window,
            _is_quitting=False,
            _models_fetch_role="ocr",
            _models_fetch_profile_id="ocr-a",
            _models_fetch_current_model="custom-vision-a",
            _models_fetch_url="https://ocr.example/v1/models",
            _show_info=lambda title, message: self.messages.append((title, message)),
        )

    def tearDown(self) -> None:
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_fetching_keeps_custom_model_absent_from_server_list_and_its_effort(self) -> None:
        AppController.on_models_fetch_success(self.controller, ["listed-model", "other-model"])
        self.assertEqual(self.window.model_name_combo.currentText(), "custom-vision-a")
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "low")
        self.assertEqual(self.window.model_name_combo.count(), 2)

    def test_empty_model_list_does_not_overwrite_custom_model(self) -> None:
        AppController.on_models_fetch_success(self.controller, [])
        self.assertEqual(self.window.model_name_combo.currentText(), "custom-vision-a")
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "low")

    def test_empty_selection_uses_first_listed_model(self) -> None:
        self.controller._models_fetch_current_model = ""
        self.window.model_name_combo.setCurrentText("")
        AppController.on_models_fetch_success(self.controller, ["first-model", "second-model"])
        self.assertEqual(self.window.model_name_combo.currentText(), "first-model")

    def test_switched_target_ignores_model_results(self) -> None:
        self.window.switch_config_role("translation")
        AppController.on_models_fetch_success(self.controller, ["wrong-model"])
        self.assertEqual(self.window.model_name_combo.currentText(), "custom-translator")
        self.assertEqual(self.window.reasoning_effort_combo.currentData(), "high")
        self.assertEqual(self.messages[0][0], "已忽略拉取结果")


if __name__ == "__main__":
    unittest.main()
