from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Optional

from PIL import Image
from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QImage,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QApplication, QMenu, QWidget


@dataclass
class CaptureResult:
    """
    截图结果对象。
    """

    image: Image.Image
    pixmap: QPixmap
    rect: QRect


def _qimage_to_pil_image(qimage) -> Image.Image:
    """
    将 QImage 安全转换为 PIL.Image。
    """
    if qimage.isNull():
        raise ValueError("QImage 为空，无法转换为 PIL.Image。")

    converted = qimage.convertToFormat(qimage.Format.Format_RGBA8888)

    width = converted.width()
    height = converted.height()
    bytes_per_line = converted.bytesPerLine()

    ptr = converted.bits()
    buffer = ptr.asstring(bytes_per_line * height)

    return Image.frombuffer(
        "RGBA",
        (width, height),
        buffer,
        "raw",
        "RGBA",
        bytes_per_line,
        1,
    ).convert("RGB")


def _pil_image_to_qpixmap(image: Image.Image) -> QPixmap:
    """
    将 PIL.Image 转换为 QPixmap（用于跨屏拼合结果的预览显示）。
    """
    rgba_image = image.convert("RGBA")
    buffer = rgba_image.tobytes("raw", "RGBA")
    qimage = QImage(
        buffer,
        rgba_image.width,
        rgba_image.height,
        rgba_image.width * 4,
        QImage.Format.Format_RGBA8888,
    )
    return QPixmap.fromImage(qimage.copy())


def capture_region(rect: QRect) -> Optional[CaptureResult]:
    """
    根据给定矩形区域直接截图，并返回统一的 CaptureResult。

    这里使用 Qt 自带的 QScreen.grabWindow，而不是 mss。
    原因是鼠标框选得到的是 Qt 的屏幕坐标体系，在开启系统缩放
    （如 125%、150%）时，Qt 与 mss 可能出现逻辑坐标/物理像素偏移，
    导致截图位置整体上移或下移。使用 Qt 原生抓屏可保持坐标一致。

    多显示器下选区可能横跨多块屏幕（各自分辨率 / 缩放不同，
    devicePixelRatio 也不同），因此按屏幕逐块抓取：
    - 单屏选区：直接使用该屏幕原生分辨率，不做任何转换；
    - 跨屏选区：各屏分别抓取后按逻辑坐标拼合到同一张画布上，
      保证每一屏的内容都落在正确位置。
    """
    normalized_rect = rect.normalized()
    if normalized_rect.width() < 1 or normalized_rect.height() < 1:
        return None

    try:
        pieces: list[tuple[QRect, QPixmap]] = []
        for screen in QGuiApplication.screens():
            intersected = screen.geometry().intersected(normalized_rect)
            if intersected.isNull():
                continue

            screen_geometry = screen.geometry()
            local_rect = intersected.translated(-screen_geometry.topLeft())
            pixmap = screen.grabWindow(
                0,
                local_rect.x(),
                local_rect.y(),
                intersected.width(),
                intersected.height(),
            )
            if not pixmap.isNull():
                pieces.append((intersected, pixmap))

        if not pieces:
            return None

        # 常见路径：选区完全落在单块屏幕内，直接使用该屏幕原生分辨率。
        if len(pieces) == 1 and pieces[0][0] == normalized_rect:
            pixmap = pieces[0][1]
            image = _qimage_to_pil_image(pixmap.toImage())
            return CaptureResult(image=image, pixmap=pixmap, rect=normalized_rect)

        # 跨屏选区：按逻辑坐标把各屏内容拼到同一张画布上。
        canvas = Image.new(
            "RGB",
            (normalized_rect.width(), normalized_rect.height()),
            (0, 0, 0),
        )
        for intersected, pixmap in pieces:
            piece_image = _qimage_to_pil_image(pixmap.toImage())
            if (
                piece_image.width != intersected.width()
                or piece_image.height != intersected.height()
            ):
                piece_image = piece_image.resize(
                    (intersected.width(), intersected.height()),
                    Image.Resampling.LANCZOS,
                )
            offset = (
                intersected.x() - normalized_rect.x(),
                intersected.y() - normalized_rect.y(),
            )
            canvas.paste(piece_image, offset)

        return CaptureResult(
            image=canvas,
            pixmap=_pil_image_to_qpixmap(canvas),
            rect=normalized_rect,
        )
    except Exception:
        return None


class SelectionFrameOverlay(QWidget):
    """
    用于在截图完成后持续显示最近一次框选区域的位置。
    支持用户直接拖动该框、右下角拉伸该框，并同步更新截图区域。
    支持右键菜单：
    - 刷新
    - 关闭框选翻译区
    """

    region_moved = pyqtSignal(QRect)
    refresh_requested = pyqtSignal()
    close_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._target_rect = QRect()
        self._drag_offset = QPoint()
        self._dragging = False
        self._is_resizing = False
        self._resize_margin = 24
        self._resize_start_pos = QPoint()
        self._resize_start_rect = QRect()
        self._min_width = 60
        self._min_height = 40
        self._setup_window()

    def _setup_window(self) -> None:
        self.setWindowTitle("截图区域高亮框")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.hide()

    def show_region(self, rect: QRect) -> None:
        normalized_rect = rect.normalized()
        if normalized_rect.isNull():
            self.hide()
            return

        self._target_rect = normalized_rect
        self.setGeometry(normalized_rect)
        self.show()
        self.raise_()
        self.update()

    def clear_region(self) -> None:
        self._target_rect = QRect()
        self.hide()

    def _is_on_resize_handle(self, pos: QPoint) -> bool:
        return (
            pos.x() >= self.width() - self._resize_margin
            and pos.y() >= self.height() - self._resize_margin
        )

    def _update_cursor(self, pos: QPoint) -> None:
        if self._is_on_resize_handle(pos):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.SizeAllCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._target_rect.isNull():
            local_pos = event.position().toPoint()

            if self._is_on_resize_handle(local_pos):
                self._is_resizing = True
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_rect = self.geometry()
                event.accept()
                return

            self._dragging = True
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()
            return

        if event.button() == Qt.MouseButton.RightButton and not self._target_rect.isNull():
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        local_pos = event.position().toPoint()

        if self._is_resizing and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            new_width = max(self._min_width, self._resize_start_rect.width() + delta.x())
            new_height = max(self._min_height, self._resize_start_rect.height() + delta.y())

            self.setGeometry(
                self._resize_start_rect.x(),
                self._resize_start_rect.y(),
                new_width,
                new_height,
            )
            self._target_rect = self.geometry()
            self.region_moved.emit(self._target_rect.normalized())
            event.accept()
            return

        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            new_top_left = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_top_left)
            self._target_rect.moveTo(new_top_left)
            self.region_moved.emit(self._target_rect.normalized())
            event.accept()
            return

        self._update_cursor(local_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._dragging or self._is_resizing:
                self._dragging = False
                self._is_resizing = False
                self._target_rect = self.geometry()
                self.region_moved.emit(self._target_rect.normalized())
                self._update_cursor(event.position().toPoint())
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event) -> None:
        self._update_cursor(self.mapFromGlobal(QCursor.pos()))
        super().enterEvent(event)

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        refresh_action = menu.addAction("刷新")
        close_action = menu.addAction("关闭")

        chosen = menu.exec(global_pos)
        if chosen == refresh_action:
            self.refresh_requested.emit()
        elif chosen == close_action:
            self.close_requested.emit()

    def paintEvent(self, event) -> None:
        if self._target_rect.isNull():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        outer_rect = self.rect().adjusted(1, 1, -2, -2)

        # 添加极浅填充，让鼠标在框内任意位置都能稳定命中该区域
        painter.setBrush(QColor(0, 180, 255, 18))
        painter.setPen(QPen(QColor(0, 180, 255, 235), 2))
        painter.drawRoundedRect(outer_rect, 8, 8)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 220), 1, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(outer_rect.adjusted(3, 3, -3, -3), 6, 6)

        # 右下角拉伸手柄标识
        painter.setPen(QPen(QColor(255, 255, 255, 220), 2))
        right = self.width() - 10
        bottom = self.height() - 10
        painter.drawLine(right - 18, bottom, right, bottom - 18)
        painter.drawLine(right - 12, bottom, right, bottom - 12)
        painter.drawLine(right - 6, bottom, right, bottom - 6)


class _ScreenOverlayWindow(QWidget):
    """
    单块屏幕的截图遮罩窗口。

    多显示器（尤其是各屏分辨率 / 缩放比例不同）时，Qt 在 Windows 上是
    per-monitor DPI 感知的：跨屏的顶层窗口只能有一个 devicePixelRatio，
    遮罩绘制与选区矩形会在另一块屏幕上整体错位；showFullScreen() 也
    只会把窗口吸附到其所在的某一块屏幕。因此这里为每块屏幕单独创建
    一个只属于该屏幕的遮罩窗口，所有坐标都在本屏内部换算，避免跨屏
    逻辑坐标 / 物理像素不一致的问题。
    """

    selection_started = pyqtSignal(QPoint)   # 按下点（全局逻辑坐标）
    selection_moved = pyqtSignal(QPoint)     # 拖动中的点（全局逻辑坐标）
    selection_finished = pyqtSignal(QPoint)  # 释放点（全局逻辑坐标）
    capture_canceled = pyqtSignal()

    def __init__(self, screen_geometry: QRect) -> None:
        super().__init__()
        self.screen_geometry = QRect(screen_geometry)
        self._is_selecting = False
        self._selection_rect = QRect()  # 全局逻辑坐标
        self._setup_window()

    def _setup_window(self) -> None:
        self.setWindowTitle("屏幕截图")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def show_for_capture(self) -> None:
        """把窗口铺满自己负责的那块屏幕并显示。"""
        self._is_selecting = False
        self._selection_rect = QRect()
        self.setGeometry(self.screen_geometry)
        self.showFullScreen()
        self.raise_()

    def set_selection_rect(self, global_rect: QRect) -> None:
        self._selection_rect = global_rect
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_selecting = True
            self.selection_started.emit(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.capture_canceled.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._is_selecting:
            self.selection_moved.emit(event.globalPosition().toPoint())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._is_selecting:
            self._is_selecting = False
            self.selection_finished.emit(event.globalPosition().toPoint())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.capture_canceled.emit()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 整体半透明暗罩
        painter.fillRect(self.rect(), QColor(0, 0, 0, 90))

        local_rect = self._map_global_rect_to_local(self._selection_rect)
        visible_rect = local_rect.intersected(self.rect())
        if visible_rect.isNull():
            return

        # 擦除选区暗罩，突出选中范围
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(visible_rect, Qt.GlobalColor.transparent)

        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setPen(QPen(QColor(0, 180, 255), 2))
        painter.drawRect(visible_rect)

    def _map_global_rect_to_local(self, rect: QRect) -> QRect:
        """
        将全局逻辑坐标矩形转换为本窗口局部坐标。
        本窗口只覆盖一块屏幕，窗口原点即该屏幕的逻辑原点。
        """
        top_left = rect.topLeft() - self.geometry().topLeft()
        return QRect(top_left, rect.size())


class ScreenCaptureOverlay(QWidget):
    """
    全屏截图遮罩控制器：
    - 为每块显示器创建独立的遮罩窗口（多显示器 / 不同分辨率下坐标正确）
    - 框选矩形使用全局逻辑坐标，在各屏幕窗口之间共享并同步绘制
    - 截图完成后发出结果信号
    """

    capture_completed = pyqtSignal(object)
    capture_canceled = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._overlay_windows: list[_ScreenOverlayWindow] = []
        self._origin = QPoint()
        self._current = QPoint()
        self._selection_rect = QRect()
        self._is_selecting = False

    def start_capture(self) -> None:
        """
        显示截图遮罩层并进入截图模式。

        每次开始都按当前屏幕配置重建遮罩窗口，避免运行期间
        修改分辨率 / 插拔显示器后使用过期的屏幕几何信息。
        """
        self._origin = QPoint()
        self._current = QPoint()
        self._selection_rect = QRect()
        self._is_selecting = False
        self._rebuild_overlay_windows()

        for window in self._overlay_windows:
            window.show_for_capture()

        # 让鼠标所在屏幕的遮罩窗口获得键盘焦点，保证 Esc 一定生效。
        focus_window = self._window_at_cursor()
        if focus_window is None and self._overlay_windows:
            focus_window = self._overlay_windows[0]
        if focus_window is not None:
            focus_window.activateWindow()

    def _rebuild_overlay_windows(self) -> None:
        for window in self._overlay_windows:
            window.deleteLater()
        self._overlay_windows = []

        screens = [screen for screen in QGuiApplication.screens() if screen is not None]
        if not screens:
            primary = QGuiApplication.primaryScreen()
            if primary is not None:
                screens = [primary]
        for screen in screens:
            window = _ScreenOverlayWindow(screen.geometry())
            window.selection_started.connect(self._on_selection_started)
            window.selection_moved.connect(self._on_selection_moved)
            window.selection_finished.connect(self._on_selection_finished)
            window.capture_canceled.connect(self._cancel_capture)
            self._overlay_windows.append(window)

    def _window_at_cursor(self) -> Optional[_ScreenOverlayWindow]:
        cursor_screen = QGuiApplication.screenAt(QCursor.pos())
        if cursor_screen is None:
            return None
        for window in self._overlay_windows:
            if window.screen_geometry == cursor_screen.geometry():
                return window
        return None

    def _on_selection_started(self, global_pos: QPoint) -> None:
        self._is_selecting = True
        self._origin = global_pos
        self._current = global_pos
        self._update_selection()

    def _on_selection_moved(self, global_pos: QPoint) -> None:
        if not self._is_selecting:
            return
        self._current = global_pos
        self._update_selection()

    def _on_selection_finished(self, global_pos: QPoint) -> None:
        if not self._is_selecting:
            return
        self._is_selecting = False
        self._current = global_pos
        self._update_selection()

        if self._selection_rect.width() < 5 or self._selection_rect.height() < 5:
            self._cancel_capture()
            return

        self._hide_overlay_windows()
        QApplication.processEvents()
        result = self._capture_selected_region()

        if result is None:
            self.capture_canceled.emit()
        else:
            self.capture_completed.emit(result)

    def _update_selection(self) -> None:
        self._selection_rect = QRect(self._origin, self._current).normalized()
        for window in self._overlay_windows:
            window.set_selection_rect(self._selection_rect)

    def _hide_overlay_windows(self) -> None:
        for window in self._overlay_windows:
            window.hide()

    def _capture_selected_region(self) -> Optional[CaptureResult]:
        """
        抓取选区内容。选区使用全局逻辑坐标，
        由 capture_region 内部按屏幕拆分 / 拼合。
        """
        return capture_region(self._selection_rect)

    def _cancel_capture(self) -> None:
        self._is_selecting = False
        self._selection_rect = QRect()
        self._hide_overlay_windows()
        self.capture_canceled.emit()
