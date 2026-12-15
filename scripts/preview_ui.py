r"""Capture native UI previews using sample data, without keys or desktop hooks.

Run from the repository root:
    .venv\Scripts\python.exe scripts\preview_ui.py
    .venv\Scripts\python.exe scripts\preview_ui.py --offscreen --size 900x560
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def parse_size(value: str) -> tuple[int, int]:
    try:
        width, height = (int(part) for part in value.lower().split("x"))
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("Size must be WIDTHxHEIGHT, e.g. 1120x760") from None
    if width < 900 or height < 560:
        raise argparse.ArgumentTypeError("The main window requires at least 900x560")
    return width, height


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offscreen", action="store_true", help="Use Qt's headless platform")
    parser.add_argument("--size", type=parse_size, default=(1120, 760))
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "build" / "ui-preview")
    args = parser.parse_args()
    if args.offscreen:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    from PyQt6.QtGui import QColor, QFont, QPainter, QPixmap
    from PyQt6.QtWidgets import QApplication

    from ocr_translator.config_manager import ApiConfig, AppConfig
    from ocr_translator.floating_window import FloatingSubtitleWindow
    from ocr_translator.main_window import MainWindow
    from ocr_translator.theme import make_font

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    floating = FloatingSubtitleWindow()
    config = AppConfig(
        ocr_api_configs=[ApiConfig(
            profile_id="preview-ocr", profile_name="图像识别",
            base_url="https://api.example.com/v1", model_name="gpt-5.4", reasoning_effort="low",
        )],
        selected_ocr_api_config_id="preview-ocr",
        translation_api_configs=[ApiConfig(
            profile_id="preview-translation", profile_name="自定义翻译模型",
            base_url="https://api.example.com/v1",
            model_name="my-vision-translator", reasoning_effort="high",
        )],
        selected_translation_api_config_id="preview-translation",
    )
    sample_text = (
        "Reading notes\n\n"
        "Good tools stay out of the way.\n"
        "Select a region, extract the text, then continue reading.\n\n"
        "Keep recognition and translation separate.\n"
        "Choose the model and reasoning effort for each task."
    )
    source = QPixmap(760, 480)
    source.fill(QColor("#fafafa"))
    painter = QPainter(source)
    painter.setPen(QColor("#262626"))
    painter.setFont(make_font(28, QFont.Weight.DemiBold))
    painter.drawText(40, 64, "Reading notes")
    painter.setFont(make_font(20))
    for index, line in enumerate(sample_text.splitlines()[2:]):
        painter.drawText(40, 120 + index * 40, line)
    painter.end()

    def capture(widget, name: str) -> None:
        app.processEvents()
        path = output / f"{name}.png"
        if not widget.grab().save(str(path)):
            raise RuntimeError(f"Unable to save {path}")
        print(path)

    try:
        window.set_config(config)
        window.resize(*args.size)
        window.update_preview(source)
        window.update_ocr_result(sample_text)
        window.show()
        for key in window._page_indices:
            window.show_page(key, animate=False)
            capture(window, key)
        window.switch_config_role("translation")
        window.show_page("api", animate=False)
        capture(window, "api-translation")
        window.show_page("overview", animate=False)
        window.set_sidebar_collapsed(True, animate=False)
        capture(window, "overview-collapsed")
        floating.apply_appearance_config(config)
        floating.set_text("好工具不打断阅读。\n框选区域，提取原文，再继续阅读。")
        floating.show()
        for width in (720, 320):
            floating.resize(width, 200)
            floating._show_menu()
            capture(floating, f"floating-{width}")
    finally:
        floating.close()
        window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
