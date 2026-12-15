from __future__ import annotations

import threading
from dataclasses import dataclass

from PIL import Image
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QImage

from .image_utils import image_to_base64, prepare_clipboard_image, qimage_to_pil_image
from .screenshot_tool import CaptureResult


@dataclass
class PreparedImage:
    preview: QImage
    image_base64: str
    clipboard_hash: str | None


def _compose_capture(capture: CaptureResult) -> tuple[Image.Image, QImage]:
    rect = capture.rect
    if len(capture.pieces) == 1 and capture.pieces[0][0] == rect:
        # 单屏保留原生像素和预览的 devicePixelRatio。
        preview = capture.pieces[0][1]
        return qimage_to_pil_image(preview), preview

    # 跨屏按逻辑坐标对齐，不同缩放比例的屏幕分别采样。
    canvas = Image.new("RGB", (rect.width(), rect.height()))
    for area, pixels in capture.pieces:
        piece = qimage_to_pil_image(pixels)
        size = (area.width(), area.height())
        if piece.size != size:
            piece = piece.resize(size, Image.Resampling.LANCZOS)
        canvas.paste(piece, (area.x() - rect.x(), area.y() - rect.y()))

    # 预览跨线程传递，不能引用临时的 Python 字节缓冲区。
    pixels = canvas.tobytes()
    preview = QImage(
        pixels, canvas.width, canvas.height,
        canvas.width * 3, QImage.Format.Format_RGB888,
    ).copy()
    return canvas, preview


class ImagePreparationWorker(QObject):
    """截图和剪贴板共用的预处理任务；只操作 QImage 和 PIL，不访问窗口。"""

    prepared = pyqtSignal(object)
    error = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(
        self, source: CaptureResult | QImage, previous_hash: str | None = None
    ) -> None:
        super().__init__()
        self._source = source
        self.from_clipboard = isinstance(source, QImage)
        self._previous_hash = previous_hash
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    def run(self) -> None:
        try:
            if self._cancelled.is_set():
                return

            clipboard_hash = None
            if isinstance(self._source, QImage):
                preview = self._source
                result = prepare_clipboard_image(preview, self._previous_hash)
                if result is None:
                    return
                image, clipboard_hash = result
            else:
                image, preview = _compose_capture(self._source)

            try:
                if self._cancelled.is_set():
                    return
                encoded = image_to_base64(image)
            finally:
                image.close()

            if not self._cancelled.is_set():
                self.prepared.emit(PreparedImage(preview, encoded, clipboard_hash))
        except Exception as exc:
            if not self._cancelled.is_set():
                self.error.emit(str(exc))
        finally:
            self.done.emit()
