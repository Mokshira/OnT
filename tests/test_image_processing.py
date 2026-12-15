"""离屏测试抓屏、后台编码、剪贴板去重和任务生命周期，不访问真实剪贴板或 API。"""
from __future__ import annotations

import base64
import os
import threading
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtCore import QEventLoop, QPoint, QRect, QTimer
from PyQt6.QtGui import QColor, QImage, QPixmap
from PyQt6.QtWidgets import QApplication

from ocr_translator.app_controller import AppController
from ocr_translator.config_manager import AppConfig
from ocr_translator.image_utils import image_to_base64, prepare_clipboard_image
from ocr_translator.image_worker import ImagePreparationWorker
from ocr_translator.screenshot_tool import CaptureResult, _ScreenOverlayWindow, capture_region


def solid(width: int, height: int, color: str) -> QImage:
    image = QImage(width, height, QImage.Format.Format_RGBA8888)
    image.fill(QColor(color))
    return image


class ImageProcessingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_small_and_large_images_use_lossless_png(self) -> None:
        for size in ((11, 7), (1200, 900), (1024, 1024)):
            with self.subTest(size=size):
                image = Image.new("RGB", size, (20, 45, 220))
                if size == (1024, 1024):
                    tile = Image.new("RGB", (32, 32))
                    tile.putdata([(x, y, 70) for y in range(32) for x in range(32)])
                    image = tile.resize(size, Image.Resampling.NEAREST)
                image.putpixel((2, 3), (40, 20, 10))
                data = base64.b64decode(image_to_base64(image), validate=True)
                with Image.open(BytesIO(data)) as decoded:
                    self.assertEqual(decoded.format, "PNG")
                    self.assertEqual(decoded.size, size)
                    self.assertEqual(decoded.tobytes(), image.tobytes())

    def test_dedup_uses_rgb_and_dimensions_not_alpha_or_row_padding(self) -> None:
        source = solid(3, 2, "#112233")
        source.setPixelColor(0, 0, QColor(17, 34, 51, 77))
        image, fingerprint = prepare_clipboard_image(source, None)
        self.assertEqual(image.getpixel((0, 0)), (17, 34, 51))
        padded = (bytes([17, 34, 51, 255]) * 3 + b"xxxx") * 2
        same = QImage(padded, 3, 2, 16, QImage.Format.Format_RGBX8888)
        with patch("ocr_translator.image_utils.qimage_to_pil_image") as convert:
            self.assertIsNone(prepare_clipboard_image(same, fingerprint))
            convert.assert_not_called()
        self.assertIsNotNone(prepare_clipboard_image(solid(2, 3, "#112233"), fingerprint))
        source.setPixelColor(1, 0, QColor(17, 34, 52))
        self.assertIsNotNone(prepare_clipboard_image(source, fingerprint))

    def test_multi_screen_capture_aligns_logical_pixels_and_retains_gaps(self) -> None:
        left, right = Mock(), Mock()
        left.geometry.return_value = QRect(-10, 0, 10, 10)
        right.geometry.return_value = QRect(1, 0, 10, 10)
        red = QPixmap.fromImage(solid(4, 6, "red"))
        red.setDevicePixelRatio(2)
        left.grabWindow.return_value = red
        right.grabWindow.return_value = QPixmap.fromImage(solid(2, 3, "blue"))
        with patch("ocr_translator.screenshot_tool.QGuiApplication.screens",
                   return_value=[left, right]):
            capture = capture_region(QRect(-2, 1, 5, 3))
        left.grabWindow.assert_called_once_with(0, 8, 1, 2, 3)
        right.grabWindow.assert_called_once_with(0, 0, 1, 2, 3)

        prepared = []
        worker = ImagePreparationWorker(capture)
        worker.prepared.connect(prepared.append)
        worker.run()
        self.assertEqual(len(prepared), 1)
        result = prepared[0]
        self.assertIsNone(result.clipboard_hash)
        with Image.open(BytesIO(base64.b64decode(result.image_base64))) as image:
            self.assertEqual(image.size, (5, 3))
            for x, color in enumerate(("red", "red", "black", "blue", "blue")):
                self.assertEqual(image.getpixel((x, 1)), QColor(color).getRgb()[:3])
                self.assertEqual(result.preview.pixelColor(x, 1), QColor(color))

    def test_overlay_only_repaints_changed_local_region_and_old_outline(self) -> None:
        screen = QRect(-800, 0, 800, 600)
        overlay = _ScreenOverlayWindow(screen)
        self.addCleanup(overlay.deleteLater)
        overlay.setGeometry(screen)
        with patch.object(overlay, "update") as update:
            overlay.set_selection_rect(QRect(10, 30, 100, 200))
            update.assert_not_called()
            overlay.set_selection_rect(QRect(-350, 30, 100, 200))
            overlay.set_selection_rect(QRect(-350, 30, 101, 200))
            dirty = update.call_args.args[0]
            self.assertTrue(dirty.contains(QPoint(549, 80)))
            self.assertTrue(dirty.contains(QPoint(552, 80)))
            self.assertFalse(dirty.contains(QPoint(500, 80)))
            self.assertLess(dirty.boundingRect().width(), 10)

            overlay.set_selection_rect(QRect(-350, 30, 400, 200))
            update.reset_mock()
            overlay.set_selection_rect(QRect(-350, 30, 500, 200))
            update.assert_not_called()  # 只有另一块屏上的选区发生了变化。
            overlay.set_selection_rect(QRect(10, 30, 100, 200))
            self.assertTrue(update.call_args.args[0].contains(QPoint(500, 80)))


class ImageRequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        config = AppConfig()
        for profile in config.ocr_api_configs + config.translation_api_configs:
            profile.base_url = "https://model.example/v1"
            profile.model_name = "original"
        manager = Mock()
        manager.load.return_value = config
        with patch.multiple(
            AppController,
            _setup_windows=Mock(), _setup_system_tray=Mock(),
            _connect_signals=Mock(), _register_global_hotkeys=Mock(),
        ):
            self.controller = AppController(manager)
        self.addCleanup(self.controller.finalize_threads)
        self.controller._show_error = Mock()
        self.controller._start_api_request = Mock()
        self.controller._get_image_from_clipboard = Mock(return_value=solid(9, 5, "green"))

    def _wait_for_image(self) -> None:
        loop = QEventLoop()
        thread = self.controller._request_threads["image"]
        thread.finished.connect(loop.quit)
        timer = QTimer(loop)
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(3000)
        loop.exec()
        self.assertFalse(self.controller._has_active_requests())
        self.assertFalse(self.controller._request_workers)
        self.assertIsNone(self.controller._image_config)

    def test_single_screen_encodes_once_off_gui_thread_with_original_config(self) -> None:
        controller = self.controller
        rect = QRect(2, 4, 12, 8)
        pixels = solid(24, 16, "red")
        pixels.setDevicePixelRatio(2.0)
        threads = []

        def encode(image):
            threads.append(threading.get_ident())
            return image_to_base64(image)

        with patch("ocr_translator.image_worker.image_to_base64", side_effect=encode):
            controller._process_capture_result(CaptureResult(rect, [(rect, pixels)]))
            controller._persisted_config.ocr_api_configs[0].model_name = "changed"
            controller._persisted_config.translation_enabled = False
            controller.translate_clipboard_image()
            controller._get_image_from_clipboard.assert_not_called()
            self._wait_for_image()

        controller._show_error.assert_not_called()
        self.assertEqual(len(threads), 1)
        self.assertNotEqual(threads[0], threading.get_ident())
        ocr, translation = controller._start_api_request.call_args_list
        self.assertEqual((ocr.args[0], translation.args[0]), ("ocr", "translation"))
        self.assertEqual(ocr.args[1].model_name, "original")
        encoded = ocr.kwargs["image_base64"]
        self.assertIs(encoded, translation.kwargs["image_base64"])
        with Image.open(BytesIO(base64.b64decode(encoded))) as image:
            self.assertEqual(image.size, (24, 16))
        self.assertEqual(controller.main_window._preview_source_pixmap.devicePixelRatio(), 2)

    def test_duplicate_skips_encoding_and_force_bypasses_dedup(self) -> None:
        controller = self.controller
        controller._persisted_config.ocr_enabled = False
        with patch("ocr_translator.image_worker.image_to_base64", wraps=image_to_base64) as encode:
            for force, expected in ((False, 1), (False, 1), (True, 2)):
                controller.translate_clipboard_image(force=force)
                self._wait_for_image()
                self.assertEqual(encode.call_count, expected)
                self.assertEqual(controller._start_api_request.call_count, expected)
        controller._show_error.assert_not_called()
        self.assertEqual(controller._start_api_request.call_args.args[0], "translation")

    def test_encoding_error_does_not_mark_clipboard_as_processed(self) -> None:
        controller = self.controller
        with patch("ocr_translator.image_worker.image_to_base64", side_effect=ValueError("error")):
            controller.translate_clipboard_image()
            self._wait_for_image()
        controller._show_error.assert_called_once_with("剪贴板处理失败", "error")
        controller._start_api_request.assert_not_called()
        self.assertIsNone(controller._last_clipboard_image_hash)
        controller.translate_clipboard_image()
        self._wait_for_image()
        self.assertEqual(controller._start_api_request.call_count, 2)

    def test_shutdown_drains_preparation_without_starting_network_requests(self) -> None:
        controller = self.controller
        with patch("ocr_translator.app_controller.QTimer") as timer:
            controller.translate_clipboard_image()
            controller.shutdown_application()
            self.assertFalse(controller._quit_scheduled)
            self._wait_for_image()
            timer.singleShot.assert_called_once()
        controller._show_error.assert_not_called()
        controller._start_api_request.assert_not_called()
        self.assertIsNone(controller._last_clipboard_image_hash)
