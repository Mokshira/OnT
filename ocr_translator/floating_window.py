from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QMouseEvent,
    QPainter,
    QPen,
    QTextCursor,
)
from PyQt6.QtWidgets import (
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from .config_manager import AppConfig
from .theme import make_font
from .ui_widgets import set_button_icon


def render_markdown_preserving_line_breaks(text: str) -> str:
    """
    将模型输出转换为可保留原始换行结构的 Markdown。

    QTextDocument 的 Markdown 渲染会把单个换行视为软换行并显示为空格。
    先统一 Windows（CRLF）和旧式 Mac（CR）换行，再把每个 LF 转为
    Markdown 硬换行（行尾两个空格 + LF），使 OCR 与翻译结果在保留
    Markdown 排版能力的同时，仍按模型返回的行结构显示。
    """
    normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized_text.split("\n")
    # Markdown 会直接丢弃完全空白的行；用不换行空格占位可以保留
    # 对应的空白文本块，视觉上仍是一行空白。
    rendered_lines = [line if line else "&nbsp;" for line in lines]
    return "  \n".join(rendered_lines)


class FloatingSubtitleWindow(QWidget):
    """
    桌面悬浮翻译窗口：
    - 无边框
    - 透明背景
    - 始终置顶
    - 支持鼠标拖拽移动
    """

    display_toggle_requested = pyqtSignal()
    appearance_changed = pyqtSignal()

    _MENU_INSET = 16
    _MENU_PADDING = 8
    _MENU_BUTTON_SIZE = 32

    def __init__(self) -> None:
        super().__init__()
        self._drag_offset: Optional[QPoint] = None
        self._is_resizing = False
        self._is_locked = False
        self._resize_margin = 22
        self._resize_start_pos = QPoint()
        self._resize_start_size = QSize()
        self._font_size = 18
        self._font_color = QColor("white")
        self._background_color = QColor("#000000")
        self._background_opacity = 24
        self._plain_text_parts = ["翻译结果将在这里显示"]
        self._is_streaming = False
        self._is_applying_appearance = False
        self._setup_window()
        self._setup_ui()

    def _setup_window(self) -> None:
        self.setWindowTitle("翻译悬浮字幕")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFont(make_font())
        self.setStyleSheet(
            """
            QToolTip {
                background: #262626;
                color: #eeeeee;
                border: none;
                border-radius: 8px;
                padding: 8px;
            }
            """
        )
        self.resize(720, 160)
        self.setMinimumSize(320, 100)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(0)

        self.background_panel = QFrame(self)
        self.background_panel.setObjectName("FloatingBackgroundPanel")
        self.background_panel.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            True,
        )

        self.menu_frame = QFrame(self)
        self.menu_frame.setObjectName("FloatingMenu")
        self.menu_frame.setFont(make_font(pixel_size=13))
        self.menu_frame.setStyleSheet(
            """
            QFrame#FloatingMenu {
                background: rgba(38, 38, 38, 240);
                border: none;
                border-radius: 12px;
            }
            QFrame#FloatingMenu QPushButton {
                color: #eeeeee;
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 0px;
                min-width: 32px;
                min-height: 32px;
            }
            QFrame#FloatingMenu QPushButton:hover,
            QFrame#FloatingMenu QPushButton:focus {
                background: #383838;
            }
            QFrame#FloatingMenu QPushButton:pressed,
            QFrame#FloatingMenu QPushButton:checked {
                background: #454545;
            }
            QFrame#FloatingMenu QPushButton::menu-indicator {
                image: none;
                width: 0px;
                height: 0px;
            }
            QFrame#FloatingMenu QLabel {
                color: #bfbfbf;
                background: transparent;
                border: none;
                padding: 0px;
            }
            """
        )

        menu_layout = QHBoxLayout(self.menu_frame)
        menu_layout.setContentsMargins(
            self._MENU_PADDING,
            self._MENU_PADDING,
            self._MENU_PADDING,
            self._MENU_PADDING,
        )
        menu_layout.setSpacing(8)
        self._menu_layout = menu_layout

        menu_style = """
            QMenu {
                background: #262626;
                color: #eeeeee;
                border: none;
                border-radius: 12px;
                padding: 8px;
            }
            QMenu::item {
                padding: 8px 16px;
                border-radius: 8px;
                margin: 0px;
            }
            QMenu::item:selected {
                background: #383838;
            }
            QMenu::item:disabled {
                color: #929292;
            }
            """

        self.font_button = QPushButton(self.menu_frame)
        self.font_menu = QMenu(self.font_button)
        self.font_menu.setFont(make_font(pixel_size=13))
        self.font_menu.setStyleSheet(menu_style)
        self.font_menu.setMinimumWidth(260)

        self.font_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_size_slider.setRange(10, 72)
        self.font_size_slider.setSingleStep(1)
        self.font_size_slider.setPageStep(2)
        self.font_size_slider.setValue(self._font_size)
        self.font_size_value_label = QLabel()
        self.font_size_value_label.setFont(
            make_font(pixel_size=13, weight=QFont.Weight.Medium)
        )
        self.font_size_value_label.setMinimumWidth(48)
        self.font_size_value_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.font_size_action = QWidgetAction(self.font_menu)
        self.font_size_action.setDefaultWidget(
            self._build_menu_slider_panel(
                "字体大小",
                self.font_size_slider,
                self.font_size_value_label,
            )
        )
        self.font_menu.addAction(self.font_size_action)
        self.font_color_action = self.font_menu.addAction("字体颜色")
        self.font_button.setMenu(self.font_menu)
        self.font_menu.aboutToHide.connect(self._schedule_menu_hide_check)

        self.background_button = QPushButton(self.menu_frame)
        self.background_menu = QMenu(self.background_button)
        self.background_menu.setFont(make_font(pixel_size=13))
        self.background_menu.setStyleSheet(menu_style)
        self.background_menu.setMinimumWidth(260)
        self.background_color_action = self.background_menu.addAction("背景颜色")

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setSingleStep(1)
        self.opacity_slider.setPageStep(5)
        self.opacity_slider.setValue(self._background_opacity)
        self.opacity_value_label = QLabel()
        self.opacity_value_label.setFont(
            make_font(pixel_size=13, weight=QFont.Weight.Medium)
        )
        self.opacity_value_label.setMinimumWidth(48)
        self.opacity_value_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.opacity_action = QWidgetAction(self.background_menu)
        self.opacity_action.setDefaultWidget(
            self._build_menu_slider_panel(
                "透明度",
                self.opacity_slider,
                self.opacity_value_label,
            )
        )
        self.background_menu.addAction(self.opacity_action)
        self.background_button.setMenu(self.background_menu)
        self.background_menu.aboutToHide.connect(self._schedule_menu_hide_check)

        self.display_toggle_button = QPushButton(self.menu_frame)
        self.lock_button = QPushButton(self.menu_frame)
        self.lock_button.setCheckable(True)
        self.style_status_label = QLabel()
        self.style_status_label.setFont(
            make_font(pixel_size=13, weight=QFont.Weight.Medium)
        )
        self.style_status_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.style_status_label.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Fixed,
        )
        self.style_status_label.setAccessibleName("字幕外观状态")

        # 纯图标按钮的尺寸不受中文标题或菜单箭头影响，320px 窗口也能容纳。
        self._menu_buttons = (
            self.font_button,
            self.background_button,
            self.display_toggle_button,
            self.lock_button,
        )
        for button in self._menu_buttons:
            button.setFixedSize(self._MENU_BUTTON_SIZE, self._MENU_BUTTON_SIZE)
            button.setFont(make_font(pixel_size=13, weight=QFont.Weight.Medium))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        set_button_icon(self.font_button, "type", color="#d4d4d4", size=16)
        set_button_icon(self.background_button, "palette", color="#d4d4d4", size=16)
        self.font_button.setAccessibleName("字体设置")
        self.background_button.setAccessibleName("背景设置")
        self.font_size_slider.setToolTip("拖动调节字幕字号，单位为 pt")
        self.font_size_slider.setAccessibleName("字幕字号（pt）")
        self.font_size_value_label.setToolTip("当前字幕字号（pt）")
        self.opacity_slider.setToolTip("拖动调节翻译显示区背景透明度")
        self.opacity_slider.setAccessibleName("字幕背景透明度")
        self.opacity_value_label.setToolTip("当前翻译显示区背景透明度")
        self.set_display_toggle_text(True)
        self._update_lock_button()

        self.font_size_slider.valueChanged.connect(self.set_font_size)
        self.font_color_action.triggered.connect(self.choose_font_color)
        self.background_color_action.triggered.connect(self.choose_background_color)
        self.opacity_slider.valueChanged.connect(self.set_background_opacity)
        self.display_toggle_button.clicked.connect(self.request_toggle_display)
        self.lock_button.clicked.connect(self.toggle_lock)

        menu_layout.addWidget(self.font_button)
        menu_layout.addWidget(self.background_button)
        menu_layout.addWidget(self.display_toggle_button)
        menu_layout.addWidget(self.lock_button)
        menu_layout.addStretch(1)
        menu_layout.addWidget(self.style_status_label)

        self.menu_frame.hide()

        self.text_label = QTextBrowser()
        self.text_label.setMarkdown(self._plain_text)
        self.text_label.setReadOnly(True)
        self.text_label.setFrameShape(QFrame.Shape.NoFrame)
        self.text_label.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.text_label.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        font = make_font(weight=QFont.Weight.Bold)
        font.setPointSize(self._font_size)
        self.text_label.setFont(font)
        self._apply_text_style()

        layout.addWidget(self.text_label, 1)

        self._apply_background_style()
        self._apply_font_size()
        self._apply_text_style()
        self._update_style_status_label()
        self._update_menu_geometry()
        self.background_panel.lower()

    def _update_background_geometry(self) -> None:
        self.background_panel.setGeometry(self.rect())
        self.background_panel.lower()

    def _update_menu_geometry(self) -> None:
        menu_width = self.width() - self._MENU_INSET * 2
        self.menu_frame.setFixedSize(
            menu_width,
            self._MENU_BUTTON_SIZE + self._MENU_PADDING * 2,
        )
        self.menu_frame.move(self._MENU_INSET, 8)
        self._update_status_visibility()
        self._menu_layout.activate()
        self._update_background_geometry()

    def _update_status_visibility(self) -> None:
        margins = self._menu_layout.contentsMargins()
        spacing = self._menu_layout.spacing()
        buttons_width = sum(button.width() for button in self._menu_buttons)
        buttons_width += spacing * (len(self._menu_buttons) - 1)
        status_space = (
            self.menu_frame.width()
            - margins.left()
            - margins.right()
            - buttons_width
            - spacing
        )
        # 不截断数值，也不让状态文字抬高窗口最小宽度；窄窗仍可读按钮提示。
        self.style_status_label.setVisible(
            status_space >= self.style_status_label.sizeHint().width()
        )

    @property
    def _plain_text(self) -> str:
        """仅在读取原文时拼接，流式追加不复制之前的全部字幕。"""
        return "".join(self._plain_text_parts)

    def set_text(self, text: str) -> None:
        # 完整渲染入口：占位提示、错误提示与最终结果都走这里。
        # 使用 QTextBrowser.setMarkdown 渲染翻译结果，支持 Markdown 排版；
        # 同时把单个换行转换为 Markdown 硬换行，保留图片中的段落结构；
        # 状态提示等非 Markdown 纯文本也能原样显示，不受影响。
        # 流式增量不再走此方法（见 append_stream_text），因此一次请求中
        # 全文 Markdown 解析渲染只发生一次（请求结束时）。
        self._is_streaming = False
        content = text.strip() or "翻译结果将在这里显示"
        self._plain_text_parts = [content]
        self.text_label.setMarkdown(render_markdown_preserving_line_breaks(content))
        self.text_label.verticalScrollBar().setValue(0)

    def begin_stream_display(self) -> None:
        """进入流式显示模式：清空旧内容，等待纯文本增量追加。"""
        self._is_streaming = True
        self._plain_text_parts.clear()
        self.text_label.clear()
        self.text_label.verticalScrollBar().setValue(0)

    def append_stream_text(self, delta: str) -> None:
        """
        在文档末尾以纯文本方式追加一段流式增量。

        QTextDocument 的 setMarkdown 没有增量接口，流式期间逐 chunk 全文
        重排是长输出卡顿、拖影与滚动条抖动的根源；这里改用 QTextCursor
        在尾部 insertText，单次代价只与增量长度成正比。滚动条仅在原本
        就位于底部时跟随新内容，用户上滚阅读时不再被强制复位。
        请求完成后由 set_text 对最终全文做一次 Markdown 渲染。
        """
        if not delta:
            return
        if not self._is_streaming:
            self.begin_stream_display()

        self._plain_text_parts.append(delta)

        scroll_bar = self.text_label.verticalScrollBar()
        should_follow_tail = scroll_bar.value() >= scroll_bar.maximum() - 4

        cursor = QTextCursor(self.text_label.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(delta)

        if should_follow_tail:
            scroll_bar.setValue(scroll_bar.maximum())

    def _emit_appearance_changed(self) -> None:
        if not self._is_applying_appearance:
            self.appearance_changed.emit()

    def _update_style_status_label(self) -> None:
        status = f"字号 {self._font_size}pt · 透明度 {self._background_opacity}%"
        self.style_status_label.setText(status)
        self.style_status_label.setToolTip(status)
        self.style_status_label.setAccessibleDescription(status)
        self.menu_frame.setToolTip(status)
        self.font_size_value_label.setText(f"{self._font_size}pt")
        self.opacity_value_label.setText(f"{self._background_opacity}%")
        self.font_button.setToolTip(
            "字体设置：调整字幕字号与颜色\n"
            f"当前字号 {self._font_size}pt（10–72pt）"
        )
        self.background_button.setToolTip(
            "背景设置：调整显示区颜色与透明度\n"
            f"当前透明度 {self._background_opacity}%"
        )
        self.font_button.setAccessibleDescription(self.font_button.toolTip())
        self.background_button.setAccessibleDescription(
            self.background_button.toolTip()
        )
        self._update_status_visibility()

    def apply_appearance_config(self, config: AppConfig) -> None:
        self._is_applying_appearance = True
        try:
            self._font_size = int(config.subtitle_font_size)
            font_color = QColor(config.subtitle_font_color)
            background_color = QColor(config.subtitle_background_color)

            if font_color.isValid():
                self._font_color = font_color
            if background_color.isValid():
                self._background_color = background_color

            self._background_opacity = int(config.subtitle_background_opacity)

            self.font_size_slider.blockSignals(True)
            self.font_size_slider.setValue(self._font_size)
            self.font_size_slider.blockSignals(False)

            self.opacity_slider.blockSignals(True)
            self.opacity_slider.setValue(self._background_opacity)
            self.opacity_slider.blockSignals(False)

            self._apply_font_size()
            self._apply_background_style()
            self._apply_text_style()
            self._update_style_status_label()
        finally:
            self._is_applying_appearance = False

    def fill_appearance_config(self, config: AppConfig) -> None:
        config.subtitle_font_size = self._font_size
        config.subtitle_font_color = self._font_color.name().lower()
        config.subtitle_background_color = self._background_color.name().lower()
        config.subtitle_background_opacity = self._background_opacity

    def set_font_size(self, value: int) -> None:
        clamped_value = min(max(int(value), 10), 72)
        if (
            self._font_size == clamped_value
            and self.font_size_slider.value() == clamped_value
        ):
            self._update_style_status_label()
            return

        self._font_size = clamped_value
        self.font_size_slider.blockSignals(True)
        self.font_size_slider.setValue(clamped_value)
        self.font_size_slider.blockSignals(False)
        self._apply_font_size()
        self._update_style_status_label()
        self._emit_appearance_changed()

    def choose_font_color(self) -> None:
        color = QColorDialog.getColor(self._font_color, self, "选择字幕颜色")
        if color.isValid():
            self._font_color = color
            self._apply_text_style()
            self._update_style_status_label()
            self._emit_appearance_changed()

    def choose_background_color(self) -> None:
        color = QColorDialog.getColor(
            self._background_color, self, "选择显示区背景颜色"
        )
        if color.isValid():
            self._background_color = color
            self._apply_background_style()
            self._update_style_status_label()
            self._emit_appearance_changed()

    def set_background_opacity(self, value: int) -> None:
        clamped_value = min(max(int(value), 0), 100)
        if (
            self._background_opacity == clamped_value
            and self.opacity_slider.value() == clamped_value
        ):
            self._update_style_status_label()
            return

        self._background_opacity = clamped_value
        self.opacity_slider.blockSignals(True)
        self.opacity_slider.setValue(clamped_value)
        self.opacity_slider.blockSignals(False)
        self._apply_background_style()
        self._apply_text_style()
        self._update_style_status_label()
        self._emit_appearance_changed()

    def toggle_lock(self) -> None:
        self._is_locked = not self._is_locked
        self._update_lock_button()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def _update_lock_button(self) -> None:
        self.lock_button.setChecked(self._is_locked)
        set_button_icon(
            self.lock_button,
            "lock" if self._is_locked else "unlock",
            color="#eeeeee" if self._is_locked else "#d4d4d4",
            size=16,
        )
        self.lock_button.setAccessibleName(
            "解锁窗口" if self._is_locked else "锁定窗口"
        )
        self.lock_button.setToolTip(
            "窗口已锁定，点击解锁后可拖动和缩放"
            if self._is_locked
            else "锁定窗口：锁定后不可拖动和缩放"
        )
        self.lock_button.setAccessibleDescription(self.lock_button.toolTip())

    def request_toggle_display(self) -> None:
        self.display_toggle_requested.emit()

    def set_display_toggle_text(self, is_visible: bool) -> None:
        # 方法名保留给控制器；按钮改用图标，状态仍由控制器回传而不是自行切换。
        set_button_icon(
            self.display_toggle_button,
            "eye" if is_visible else "eye-off",
            color="#d4d4d4" if is_visible else "#929292",
            size=16,
        )
        self.display_toggle_button.setAccessibleName(
            "隐藏翻译" if is_visible else "显示翻译"
        )
        self.display_toggle_button.setToolTip(
            "翻译已显示，点击隐藏翻译" if is_visible else "翻译已隐藏，点击显示翻译"
        )
        self.display_toggle_button.setAccessibleDescription(
            self.display_toggle_button.toolTip()
        )

    def _apply_font_size(self) -> None:
        font = make_font(weight=QFont.Weight.Bold)
        # 已保存的 subtitle_font_size 一直是 QFont 的 pointSize，不能改成 px。
        font.setPointSize(self._font_size)
        self.text_label.setFont(font)
        # QTextBrowser 的 Markdown 内容以文档形式渲染，
        # 需要同步更新文档默认字体，正文才会跟随字号设置。
        self.text_label.document().setDefaultFont(font)

    def _apply_background_style(self) -> None:
        panel_alpha = round(self._background_opacity / 100 * 255)
        self.background_panel.setStyleSheet(
            f"""
            QFrame#FloatingBackgroundPanel {{
                background: rgba(
                    {self._background_color.red()},
                    {self._background_color.green()},
                    {self._background_color.blue()},
                    {panel_alpha}
                );
                border: none;
                border-radius: 16px;
            }}
            """
        )
        self.update()

    def _apply_text_style(self) -> None:
        top_padding = self._MENU_BUTTON_SIZE + self._MENU_PADDING * 2
        decoration_scale = self._background_opacity / 100
        scroll_alpha = round(100 * decoration_scale)
        scroll_hover_alpha = round(170 * decoration_scale)
        self.text_label.setStyleSheet(
            f"""
            QTextBrowser {{
                color: {self._font_color.name()};
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: {top_padding}px 8px 8px 8px;
                selection-background-color: rgba(255, 255, 255, 56);
                selection-color: {self._font_color.name()};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                border-radius: 4px;
                margin: 8px 0 8px 0;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, {scroll_alpha});
                min-height: 24px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: rgba(255, 255, 255, {scroll_hover_alpha});
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {{
                background: transparent;
                border: none;
                height: 0px;
            }}
            """
        )

    def _build_menu_slider_panel(
        self,
        title: str,
        slider: QSlider,
        value_label: QLabel,
    ) -> QWidget:
        panel = QWidget()
        panel.setStyleSheet(
            """
            QWidget {
                background: transparent;
                border: none;
            }
            QLabel {
                color: #d4d4d4;
            }
            QSlider::groove:horizontal {
                background: #4d4d4d;
                height: 4px;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #708bb8;
                border-radius: 2px;
            }
            QSlider::add-page:horizontal {
                background: #4d4d4d;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #eeeeee;
                width: 16px;
                margin: -6px 0;
                border-radius: 8px;
                border: none;
            }
            QSlider::handle:horizontal:hover,
            QSlider::handle:horizontal:focus {
                background: #ffffff;
            }
            """
        )

        panel.setFont(make_font(pixel_size=13))
        slider.setFixedHeight(24)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        title_label = QLabel(title)
        title_label.setFont(make_font(pixel_size=13, weight=QFont.Weight.Medium))
        title_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )

        slider_row = QHBoxLayout()
        slider_row.setContentsMargins(0, 0, 0, 0)
        slider_row.setSpacing(8)
        slider_row.addWidget(slider, 1)
        slider_row.addWidget(value_label)

        layout.addWidget(title_label)
        layout.addLayout(slider_row)
        return panel

    def _show_menu(self) -> None:
        self._update_menu_geometry()
        self.menu_frame.show()
        self.menu_frame.raise_()

    def _schedule_menu_hide_check(self) -> None:
        QTimer.singleShot(0, self._hide_menu_if_cursor_outside)

    def _hide_menu_if_cursor_outside(self) -> None:
        cursor_pos = QCursor.pos()

        if self.frameGeometry().contains(cursor_pos):
            return

        for popup_menu in (self.font_menu, self.background_menu):
            if popup_menu.isVisible() and popup_menu.frameGeometry().contains(
                cursor_pos
            ):
                return

        self.menu_frame.hide()
        if not self._is_resizing and self._drag_offset is None:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def enterEvent(self, event) -> None:
        self._show_menu()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._schedule_menu_hide_check()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._is_locked:
            if self._is_on_resize_edge(event.position().toPoint()):
                self._is_resizing = True
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_size = self.size()
                event.accept()
                return

            # 优先交给窗口系统执行原生拖动。Windows DWM 会在合成器层直接移动
            # 窗口，避免 Python 鼠标事件逐帧调用 QWidget.move() 造成卡顿。
            window_handle = self.windowHandle()
            try:
                system_move_started = (
                    window_handle is not None and window_handle.startSystemMove()
                )
            except (AttributeError, RuntimeError):
                system_move_started = False
            if system_move_started:
                self._drag_offset = None
                event.accept()
                return

            # 少数平台不支持原生移动时保留手动拖动回退。
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._is_locked:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            super().mouseMoveEvent(event)
            return

        if self._is_resizing:
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            new_width = max(260, self._resize_start_size.width() + delta.x())
            new_height = max(90, self._resize_start_size.height() + delta.y())
            self.resize(new_width, new_height)
            event.accept()
            return

        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return

        self._update_resize_cursor(event.position().toPoint())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        self._is_resizing = False
        self._update_resize_cursor(event.position().toPoint())
        super().mouseReleaseEvent(event)

    def resizeEvent(self, event) -> None:
        self._update_menu_geometry()
        self._apply_text_style()
        super().resizeEvent(event)

    def showEvent(self, event) -> None:
        # 原生窗口句柄在首次显示后才完全就绪，重新应用一次背景样式确保稳定。
        super().showEvent(event)
        self._apply_background_style()

    def _is_on_resize_edge(self, pos: QPoint) -> bool:
        return (
            pos.x() >= self.width() - self._resize_margin
            and pos.y() >= self.height() - self._resize_margin
        )

    def _update_resize_cursor(self, pos: QPoint) -> None:
        if self._is_on_resize_edge(pos):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 不绘制装饰边框。缩放提示仅在未锁定时显示，并跟随用户背景透明度；
        # 透明度归零后不能留下边框或手柄残影。
        handle_alpha = round(120 * self._background_opacity / 100)
        if not self._is_locked and handle_alpha > 0:
            pen = QPen(QColor(255, 255, 255, handle_alpha), 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)

            right = self.width() - 8
            bottom = self.height() - 8

            painter.drawLine(right - 16, bottom, right, bottom - 16)
            painter.drawLine(right - 8, bottom, right, bottom - 8)

        super().paintEvent(event)
