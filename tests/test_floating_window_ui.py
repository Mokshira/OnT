from __future__ import annotations

import copy
import os
import sys
import unittest
from itertools import combinations
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtCore import QEvent, QPoint, QPointF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QMouseEvent
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import (
    QApplication,
    QMenu,
    QPushButton,
    QStyle,
    QStyleOptionButton,
)

from ocr_translator.config_manager import AppConfig
from ocr_translator.floating_window import FloatingSubtitleWindow
from ocr_translator.theme import make_font


class FloatingSubtitleWindowUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.window = FloatingSubtitleWindow()

    def tearDown(self) -> None:
        self.window.font_menu.hide()
        self.window.background_menu.hide()
        self.window.close()
        self.app.processEvents()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def _show_toolbar(self, width: int, height: int = 160) -> None:
        self.window.resize(width, height)
        self.window.show()
        self.app.processEvents()
        self.window._show_menu()
        self.app.processEvents()

    def _assert_toolbar_bounds(self) -> None:
        window = self.window
        self.assertEqual(window.minimumSize(), QSize(320, 100))
        self.assertTrue(window.rect().contains(window.menu_frame.geometry()))
        self.assertTrue(window.menu_frame.isVisible())

        buttons = (
            window.font_button,
            window.background_button,
            window.display_toggle_button,
            window.lock_button,
        )
        for button in buttons:
            self.assertIs(type(button), QPushButton)
            self.assertIs(button.parentWidget(), window.menu_frame)
            self.assertEqual(button.size(), QSize(32, 32))
            self.assertEqual(button.text(), "")
            self.assertFalse(button.icon().isNull())
            self.assertTrue(button.toolTip())
            self.assertTrue(button.accessibleName())
            self.assertTrue(button.accessibleDescription())
            self.assertTrue(window.menu_frame.rect().contains(button.geometry()))

        for first, second in combinations(buttons, 2):
            self.assertFalse(first.geometry().intersects(second.geometry()))

        for first, second in zip(buttons, buttons[1:]):
            self.assertEqual(second.x() - (first.x() + first.width()), 8)

        if window.style_status_label.isVisible():
            status_rect = window.style_status_label.geometry()
            self.assertTrue(window.menu_frame.rect().contains(status_rect))
            self.assertGreaterEqual(
                status_rect.width(), window.style_status_label.sizeHint().width()
            )
            for button in buttons:
                self.assertFalse(button.geometry().intersects(status_rect))

    def test_toolbar_fits_320px_minimum_without_status_overlap(self) -> None:
        self._show_toolbar(320, 100)
        self._assert_toolbar_bounds()
        self.assertEqual(self.window.size(), QSize(320, 100))
        self.assertTrue(self.window.style_status_label.isHidden())
        self.assertIn("18pt", self.window.font_button.toolTip())
        self.assertIn("24%", self.window.background_button.toolTip())

    def test_toolbar_shows_complete_status_at_720px_and_resizes_back(self) -> None:
        for width in (720, 320, 720):
            with self.subTest(width=width):
                self._show_toolbar(width)
                self._assert_toolbar_bounds()
                self.assertEqual(
                    self.window.style_status_label.isHidden(), width == 320
                )
        self.assertIn("18pt", self.window.style_status_label.text())
        self.assertIn("24%", self.window.style_status_label.text())

    def test_font_and_background_buttons_keep_native_qmenu_popups(self) -> None:
        self._show_toolbar(320)
        for button, menu in (
            (self.window.font_button, self.window.font_menu),
            (self.window.background_button, self.window.background_menu),
        ):
            with self.subTest(button=button.accessibleName()):
                self.assertIs(type(menu), QMenu)
                self.assertIs(button.menu(), menu)
                option = QStyleOptionButton()
                button.initStyleOption(option)
                self.assertEqual(
                    button.style().pixelMetric(
                        QStyle.PixelMetric.PM_MenuButtonIndicator, option, button
                    ),
                    0,
                )
                shown = QSignalSpy(menu.aboutToShow)
                hidden = QSignalSpy(menu.aboutToHide)
                # showMenu uses Qt's native popup loop, not a custom overlay.
                QTimer.singleShot(0, menu.close)
                button.showMenu()
                self.app.processEvents()
                self.assertEqual(len(shown), 1)
                self.assertEqual(len(hidden), 1)

    def test_lock_button_updates_icon_tooltip_and_keeps_appearance_signal_quiet(
        self,
    ) -> None:
        self._show_toolbar(320)
        window = self.window
        clicked = QSignalSpy(window.lock_button.clicked)
        appearance = QSignalSpy(window.appearance_changed)
        unlocked_icon = window.lock_button.icon().pixmap(16, 16).toImage()
        self.assertFalse(window._is_locked)
        self.assertFalse(window.lock_button.isChecked())
        self.assertEqual(window.lock_button.accessibleName(), "锁定窗口")

        QTest.mouseClick(window.lock_button, Qt.MouseButton.LeftButton)
        self.assertEqual(len(clicked), 1)
        self.assertTrue(window._is_locked)
        self.assertTrue(window.lock_button.isChecked())
        self.assertEqual(window.lock_button.accessibleName(), "解锁窗口")
        self.assertIn("已锁定", window.lock_button.toolTip())
        self.assertNotEqual(
            unlocked_icon, window.lock_button.icon().pixmap(16, 16).toImage()
        )
        self.assertEqual(window.cursor().shape(), Qt.CursorShape.ArrowCursor)

        QTest.mouseClick(window.lock_button, Qt.MouseButton.LeftButton)
        self.assertEqual(len(clicked), 2)
        self.assertFalse(window._is_locked)
        self.assertFalse(window.lock_button.isChecked())
        self.assertEqual(window.lock_button.accessibleName(), "锁定窗口")
        self.assertEqual(
            unlocked_icon, window.lock_button.icon().pixmap(16, 16).toImage()
        )
        self.assertEqual(len(appearance), 0)

    def test_display_button_emits_request_and_uses_controller_visibility_state(
        self,
    ) -> None:
        self._show_toolbar(320)
        window = self.window
        requested = QSignalSpy(window.display_toggle_requested)
        appearance = QSignalSpy(window.appearance_changed)
        visible_icon = window.display_toggle_button.icon().pixmap(16, 16).toImage()
        self.assertEqual(window.display_toggle_button.accessibleName(), "隐藏翻译")

        QTest.mouseClick(window.display_toggle_button, Qt.MouseButton.LeftButton)
        self.assertEqual(len(requested), 1)
        self.assertTrue(window.isVisible())
        self.assertEqual(window.display_toggle_button.accessibleName(), "隐藏翻译")

        window.set_display_toggle_text(False)
        self.assertEqual(window.display_toggle_button.accessibleName(), "显示翻译")
        self.assertIn("已隐藏", window.display_toggle_button.toolTip())
        self.assertNotEqual(
            visible_icon,
            window.display_toggle_button.icon().pixmap(16, 16).toImage(),
        )
        QTest.mouseClick(window.display_toggle_button, Qt.MouseButton.LeftButton)
        self.assertEqual(len(requested), 2)

        window.set_display_toggle_text(True)
        self.assertEqual(window.display_toggle_button.accessibleName(), "隐藏翻译")
        self.assertEqual(
            visible_icon,
            window.display_toggle_button.icon().pixmap(16, 16).toImage(),
        )
        self.assertEqual(len(appearance), 0)

    def test_subtitle_font_sizes_keep_point_units_and_correct_unit_labels(self) -> None:
        self._show_toolbar(720)
        for point_size in (18, 10, 31, 72):
            with self.subTest(point_size=point_size):
                self.window.set_font_size(point_size)
                self.app.processEvents()
                for font in (
                    self.window.text_label.font(),
                    self.window.text_label.document().defaultFont(),
                ):
                    self.assertEqual(font.pointSize(), point_size)
                    self.assertEqual(font.pixelSize(), -1)
                    self.assertTrue(font.bold())
                self.assertEqual(
                    self.window.font_size_value_label.text(), f"{point_size}pt"
                )
                self.assertIn(f"{point_size}pt", self.window.style_status_label.text())
                self.assertNotIn("px", self.window.style_status_label.text())

    def test_menu_and_numeric_labels_use_modern_tabular_fonts(self) -> None:
        self._show_toolbar(720)
        expected_families = make_font(pixel_size=13).families()
        for widget in (
            self.window.menu_frame,
            self.window.font_button,
            self.window.background_button,
            self.window.font_menu,
            self.window.background_menu,
            self.window.style_status_label,
            self.window.font_size_value_label,
            self.window.opacity_value_label,
        ):
            with self.subTest(widget=type(widget).__name__):
                font = widget.font()
                self.assertEqual(font.pixelSize(), 13)
                self.assertEqual(font.families(), expected_families)
                if hasattr(font, "setFeature") and hasattr(QFont, "Tag"):
                    for feature in ("tnum", "lnum"):
                        tag = QFont.Tag(feature)
                        self.assertTrue(font.isFeatureSet(tag))
                        self.assertEqual(font.featureValue(tag), 1)

    def test_appearance_round_trip_preserves_saved_colors_sizes_and_other_fields(
        self,
    ) -> None:
        appearance = QSignalSpy(self.window.appearance_changed)
        for point_size, opacity, font_color, background_color in (
            (10, 0, "#ffbb66", "#112233"),
            (31, 63, "#c06a93", "#174a29"),
            (72, 100, "#2255dd", "#efdec1"),
        ):
            with self.subTest(point_size=point_size, opacity=opacity):
                source = AppConfig(
                    subtitle_font_size=point_size,
                    subtitle_font_color=font_color,
                    subtitle_background_color=background_color,
                    subtitle_background_opacity=opacity,
                )
                source_before = copy.deepcopy(source)
                self.window.apply_appearance_config(source)
                self.assertEqual(source, source_before)
                self.assertEqual(self.window.font_size_slider.value(), point_size)
                self.assertEqual(self.window.opacity_slider.value(), opacity)
                self.assertEqual(self.window.text_label.font().pointSize(), point_size)
                self.assertIn(font_color, self.window.text_label.styleSheet())

                destination = AppConfig(
                    target_language="English",
                    ocr_prompt_template="unchanged OCR prompt",
                    translation_prompt_template="unchanged translation prompt",
                    refresh_shortcut="Ctrl+Shift+T",
                )
                expected = copy.deepcopy(destination)
                expected.subtitle_font_size = point_size
                expected.subtitle_font_color = font_color
                expected.subtitle_background_color = background_color
                expected.subtitle_background_opacity = opacity
                self.window.fill_appearance_config(destination)
                self.assertEqual(destination, expected)
        self.assertEqual(len(appearance), 0)

    def test_menu_edits_emit_once_and_cancelled_color_choices_do_not_emit(self) -> None:
        self._show_toolbar(720)
        window = self.window
        appearance = QSignalSpy(window.appearance_changed)
        window.font_size_slider.setValue(29)
        self.assertEqual(len(appearance), 1)
        window.set_font_size(29)
        self.assertEqual(len(appearance), 1)
        window.opacity_slider.setValue(57)
        self.assertEqual(len(appearance), 2)
        window.set_background_opacity(57)
        self.assertEqual(len(appearance), 2)

        for action, color in (
            (window.font_color_action, "#ddaacc"),
            (window.background_color_action, "#294a38"),
        ):
            triggered = QSignalSpy(action.triggered)
            previous_count = len(appearance)
            with patch(
                "ocr_translator.floating_window.QColorDialog.getColor",
                return_value=QColor(color),
            ):
                action.trigger()
            self.assertEqual(len(triggered), 1)
            self.assertEqual(len(appearance), previous_count + 1)

        saved = AppConfig()
        window.fill_appearance_config(saved)
        self.assertEqual(saved.subtitle_font_size, 29)
        self.assertEqual(saved.subtitle_background_opacity, 57)
        self.assertEqual(saved.subtitle_font_color, "#ddaacc")
        self.assertEqual(saved.subtitle_background_color, "#294a38")

        with patch(
            "ocr_translator.floating_window.QColorDialog.getColor",
            return_value=QColor(),
        ):
            window.font_color_action.trigger()
            window.background_color_action.trigger()
        self.assertEqual(len(appearance), 4)
        after_cancel = copy.deepcopy(saved)
        window.fill_appearance_config(after_cancel)
        self.assertEqual(after_cancel, saved)

    def test_zero_opacity_has_no_residual_border_or_resize_decoration(self) -> None:
        self._show_toolbar(320, 100)
        window = self.window
        window.begin_stream_display()
        window.set_background_opacity(0)
        for locked in (False, True):
            with self.subTest(locked=locked):
                if window._is_locked != locked:
                    window.toggle_lock()
                window.menu_frame.hide()
                self.app.processEvents()
                image = window.grab().toImage()
                self.assertTrue(image.hasAlphaChannel())
                maximum_alpha = max(
                    image.pixelColor(x, y).alpha()
                    for y in range(image.height())
                    for x in range(image.width())
                )
                self.assertEqual(maximum_alpha, 0)

    def test_saved_background_color_and_opacity_render_without_recoloring(self) -> None:
        self._show_toolbar(720)
        window = self.window
        window.begin_stream_display()
        window.apply_appearance_config(
            AppConfig(
                subtitle_background_color="#174a29",
                subtitle_background_opacity=63,
            )
        )
        window.menu_frame.hide()
        self.app.processEvents()
        image = window.grab().toImage()
        background = image.pixelColor(image.width() // 2, image.height() // 2)
        self.assertEqual(background.alpha(), round(63 / 100 * 255))
        # Grabs use premultiplied alpha; channels can round by a single level.
        for actual, expected in zip(background.getRgb()[:3], (23, 74, 41)):
            self.assertLessEqual(abs(actual - expected), 1)

    def test_window_flags_native_drag_and_locked_input_remain_compatible(self) -> None:
        self._show_toolbar(320)
        window = self.window
        flags = window.windowFlags()
        self.assertTrue(flags & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(flags & Qt.WindowType.WindowStaysOnTopHint)
        self.assertTrue(
            window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        )
        handle = Mock()
        handle.startSystemMove.return_value = True
        local_pos = QPoint(80, 80)
        global_pos = window.mapToGlobal(local_pos)
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(local_pos),
            QPointF(global_pos),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        with patch.object(window, "windowHandle", return_value=handle):
            window.mousePressEvent(press)
            handle.startSystemMove.assert_called_once_with()
            self.assertIsNone(window._drag_offset)
            window.toggle_lock()
            window.mousePressEvent(press)
            handle.startSystemMove.assert_called_once_with()
            self.assertIsNone(window._drag_offset)
            self.assertFalse(window._is_resizing)

    def test_stream_chunks_still_append_without_markdown_rerender(self) -> None:
        window = self.window
        window.begin_stream_display()
        with patch.object(
            window.text_label, "setMarkdown", wraps=window.text_label.setMarkdown
        ) as render:
            window.append_stream_text("第一行\n")
            window.append_stream_text("第二行")
            window.append_stream_text("")
            self.assertTrue(window._is_streaming)
            self.assertEqual(window._plain_text, "第一行\n第二行")
            self.assertEqual(window.text_label.toPlainText(), "第一行\n第二行")
            render.assert_not_called()
            window.set_text("**第一行**\n第二行")
            render.assert_called_once()
        self.assertFalse(window._is_streaming)
        self.assertEqual(window._plain_text, "**第一行**\n第二行")
        self.assertEqual(window.text_label.toPlainText(), "第一行\n第二行")
        window.begin_stream_display()
        self.assertEqual(window._plain_text, "")
        for _ in range(500):
            window.append_stream_text("新字幕\n")
        self.assertEqual(window._plain_text, "新字幕\n" * 500)


if __name__ == "__main__":
    unittest.main()
