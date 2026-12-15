from __future__ import annotations

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config_manager import (
    DEFAULT_CAPTURE_SHORTCUT,
    DEFAULT_MODEL_NAME,
    DEFAULT_REASONING_EFFORT,
    DEFAULT_REFRESH_SHORTCUT,
    REASONING_EFFORT_VALUES,
)
from .theme import PAGE_PADDING
from .ui_widgets import (
    IconButton,
    Pill,
    PromptTextEdit,
    SegmentedControl,
    ShortcutCaptureEdit,
    StyledComboBox,
    icon_label,
)


class SettingsPages(QObject):
    """In-window settings. AppController remains the only persistence owner."""

    saveRequested = pyqtSignal()
    roleChanged = pyqtSignal(str)
    PAGE_KEYS = ("api", "prompt", "shortcut", "about")

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.save_buttons: list[QPushButton] = []
        self.pages: dict[str, QWidget] = {}
        self.pages["api"] = self._build_api_page()
        self.pages["prompt"] = self._build_prompt_page()
        self.pages["shortcut"] = self._build_shortcut_page()
        self.pages["about"] = self._build_about_page()
        self.role_segment.selectionChanged.connect(self._on_role_selected)
        self.prompt_service_segment.selectionChanged.connect(self._on_role_selected)

    def _on_role_selected(self, role: str) -> None:
        self.roleChanged.emit(role)

    def set_role(self, role: str) -> None:
        self.role_segment.setCurrentKey(role, emit_signal=False)
        self.prompt_service_segment.setCurrentKey(role, emit_signal=False)

    def set_role_locked(self, locked: bool, tooltip: str = "") -> None:
        for segment in (self.role_segment, self.prompt_service_segment):
            segment.setEnabled(not locked)
            segment.setToolTip(tooltip)

    # Shared page, surface and field layouts use 8 / 16 / 24 / 32px spacing.
    def _page_scaffold(
        self,
        title_text: str,
        description_text: str,
        with_save: bool = True,
    ) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        page.setObjectName("ContentViewport")
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setObjectName("SettingsPageViewport")
        scroll.viewport().setAutoFillBackground(False)
        viewport = QWidget()
        viewport.setObjectName("SettingsPageViewport")
        scroll.setWidget(viewport)
        layout = QVBoxLayout(viewport)
        layout.setContentsMargins(PAGE_PADDING, PAGE_PADDING, PAGE_PADDING, PAGE_PADDING)
        layout.setSpacing(0)

        title = QLabel(title_text)
        title.setObjectName("PageTitle")
        description = QLabel(description_text)
        description.setObjectName("PageDescription")
        description.setWordWrap(True)
        layout.addWidget(title)
        layout.addSpacing(8)
        layout.addWidget(description)
        layout.addSpacing(24)
        page_layout.addWidget(scroll, 1)
        if with_save:
            page_layout.addWidget(self._build_actions_bar())
        return page, layout

    def _build_actions_bar(self) -> QFrame:
        actions = QFrame()
        actions.setObjectName("SettingsPageActions")
        layout = QHBoxLayout(actions)
        layout.setContentsMargins(PAGE_PADDING, 16, PAGE_PADDING, 16)
        layout.setSpacing(16)
        hint = QLabel("保存后用于新的识别与翻译请求")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint, 1)
        save_button = QPushButton("保存设置")
        save_button.setProperty("variant", "primary")
        save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        save_button.setMinimumWidth(112)
        save_button.setToolTip("验证并保存服务、提示词和快捷键")
        save_button.clicked.connect(lambda _checked=False: self.saveRequested.emit())
        layout.addWidget(save_button)
        self.save_buttons.append(save_button)
        return actions

    @staticmethod
    def _panel() -> tuple[QFrame, QVBoxLayout]:
        panel = QFrame()
        panel.setObjectName("SettingsPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        return panel, layout

    @staticmethod
    def _divider() -> QFrame:
        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        return divider

    def _settings_row(
        self, title: str, description: str, control: QWidget
    ) -> QFrame:
        row = QFrame()
        row.setObjectName("SettingsRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)
        labels = QWidget()
        labels.setObjectName("FieldGroup")
        labels.setFixedWidth(152)
        label_layout = QVBoxLayout(labels)
        label_layout.setContentsMargins(0, 0, 0, 0)
        label_layout.setSpacing(4)
        label = QLabel(title)
        label.setObjectName("RowLabel")
        label.setBuddy(control)
        detail = QLabel(description)
        detail.setObjectName("RowDescription")
        detail.setWordWrap(True)
        label_layout.addWidget(label)
        label_layout.addWidget(detail)
        control.setSizePolicy(QSizePolicy.Policy.Expanding, control.sizePolicy().verticalPolicy())
        layout.addWidget(labels)
        layout.addWidget(control, 1)
        return row

    @staticmethod
    def _inline_group(spacing: int = 8) -> tuple[QWidget, QHBoxLayout]:
        group = QWidget()
        group.setObjectName("FieldGroup")
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(spacing)
        return group, layout

    @staticmethod
    def _field_group(spacing: int = 8) -> tuple[QWidget, QVBoxLayout]:
        group = QWidget()
        group.setObjectName("FieldGroup")
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(spacing)
        return group, layout

    def _build_api_page(self) -> QWidget:
        page, layout = self._page_scaffold("API 服务", "分别设置 OCR 与翻译的连接、模型和思考程度。")
        self.role_segment = SegmentedControl([("ocr", "OCR 识别"), ("translation", "翻译")])
        layout.addWidget(self.role_segment)
        layout.addSpacing(16)

        profiles, profiles_layout = self._panel()
        profile_group, profile_layout = self._inline_group()
        self.api_profile_combo = StyledComboBox()
        self.api_profile_combo.setAccessibleName("已保存配置")
        self.add_api_profile_button = IconButton("plus", "新增配置")
        self.update_api_profile_button = IconButton("refresh", "更新并保存此配置")
        self.delete_api_profile_button = IconButton("trash", "删除此配置")
        self.delete_api_profile_button.setProperty("variant", "danger")
        profile_layout.addWidget(self.api_profile_combo, 1)
        for button in (
            self.add_api_profile_button,
            self.update_api_profile_button,
            self.delete_api_profile_button,
        ):
            profile_layout.addWidget(button)
        profiles_layout.addWidget(self._settings_row("配置档", "选择或管理已保存配置", profile_group))
        self.api_profile_name_input = QLineEdit()
        self.api_profile_name_input.setPlaceholderText("例如：工作区 OCR")
        self.api_profile_name_input.setAccessibleName("配置名称")
        profiles_layout.addWidget(
            self._settings_row("配置名称", "用于区分不同连接", self.api_profile_name_input)
        )
        layout.addWidget(profiles)
        layout.addSpacing(16)

        connection, connection_layout = self._panel()
        connection_layout.setSpacing(8)
        connection_title = QLabel("连接与模型")
        connection_title.setObjectName("SectionTitle")
        connection_layout.addWidget(connection_title)
        connection_layout.addSpacing(8)
        self.base_url_input = QLineEdit()
        self.base_url_input.setPlaceholderText("https://api.example.com/v1")
        self.base_url_input.setAccessibleName("Base URL")
        connection_layout.addWidget(
            self._settings_row("Base URL", "Chat Completions 兼容地址", self.base_url_input)
        )

        key_group, key_layout = self._inline_group()
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("输入访问密钥")
        self.api_key_input.setAccessibleName("API Key")
        self.toggle_api_key_button = IconButton("eye", "显示密钥")
        key_layout.addWidget(self.api_key_input, 1)
        key_layout.addWidget(self.toggle_api_key_button)
        connection_layout.addWidget(self._settings_row("API Key", "仅保存在本机", key_group))
        connection_layout.addWidget(self._divider())

        model_group, model_layout = self._inline_group()
        self.model_name_combo = StyledComboBox()
        self.model_name_combo.setEditable(True)
        # Leave room for both progress/cancel controls in the smallest window;
        # long custom IDs scroll inside the editor rather than widen the page.
        self.model_name_combo.setMinimumContentsLength(6)
        self.model_name_combo.setAccessibleName("模型名称")
        self.model_name_combo.addItems([DEFAULT_MODEL_NAME, "gpt-4.1", "gpt-4o", "qwen-vl-plus"])
        self.model_name_combo.setCurrentText(DEFAULT_MODEL_NAME)
        self.model_name_combo.lineEdit().setPlaceholderText("输入自定义模型 ID")
        self.fetch_models_button = QPushButton("拉取模型")
        self.fetch_models_button.setProperty("variant", "soft")
        self.fetch_models_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fetch_models_button.setFixedWidth(112)
        self.cancel_fetch_models_button = QPushButton("取消")
        self.cancel_fetch_models_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_fetch_models_button.setFixedWidth(88)
        self.cancel_fetch_models_button.hide()
        model_layout.addWidget(self.model_name_combo, 1)
        model_layout.addWidget(self.fetch_models_button)
        model_layout.addWidget(self.cancel_fetch_models_button)
        connection_layout.addWidget(self._settings_row("模型", "输入 ID 或拉取可用列表", model_group))

        self.reasoning_effort_combo = StyledComboBox()
        self.reasoning_effort_combo.setAccessibleName("思考程度")
        self.reasoning_effort_combo.addItem("服务默认", DEFAULT_REASONING_EFFORT)
        labels = {
            "none": "不思考 · none",
            "minimal": "最低 · minimal",
            "low": "低 · low",
            "medium": "中 · medium",
            "high": "高 · high",
            "xhigh": "最高 · xhigh",
        }
        for effort in REASONING_EFFORT_VALUES:
            self.reasoning_effort_combo.addItem(labels[effort], effort)
        self.reasoning_effort_combo.setToolTip("按配置档独立保存；服务默认不发送 reasoning_effort")
        effort_group, effort_layout = self._field_group()
        effort_layout.addWidget(self.reasoning_effort_combo)
        self.reasoning_effort_hint = QLabel("默认不发送参数；手动选择需模型与服务支持。")
        self.reasoning_effort_hint.setObjectName("Hint")
        self.reasoning_effort_hint.setWordWrap(True)
        effort_layout.addWidget(self.reasoning_effort_hint)
        connection_layout.addWidget(self._settings_row("思考程度", "reasoning_effort", effort_group))

        self.target_language_input = QLineEdit()
        self.target_language_input.setPlaceholderText("简体中文、English、日本語")
        self.target_language_input.setAccessibleName("目标语言")
        self.target_language_row = self._settings_row("目标语言", "仅用于翻译", self.target_language_input)
        connection_layout.addWidget(self.target_language_row)
        layout.addWidget(connection)
        layout.addStretch(1)
        return page

    def _build_prompt_page(self) -> QWidget:
        page, layout = self._page_scaffold("提示词", "编辑发送给模型的指令，OCR 与翻译分别保存。")
        self.prompt_service_segment = SegmentedControl([("ocr", "OCR 识别"), ("translation", "翻译")])
        layout.addWidget(self.prompt_service_segment)
        layout.addSpacing(24)
        panel, panel_layout = self._panel()
        self.prompt_label = QLabel("OCR 提示词")
        self.prompt_label.setObjectName("SectionTitle")
        panel_layout.addWidget(self.prompt_label)
        self.prompt_input = PromptTextEdit()
        self.prompt_input.setObjectName("PromptEditor")
        self.prompt_input.setAccessibleName("提示词内容")
        self.prompt_input.setMinimumHeight(240)
        self.prompt_input.setPlaceholderText("输入发送给模型的提示词")
        panel_layout.addWidget(self.prompt_input, 1)
        prompt_hint = QLabel("翻译支持 [目标语言] 占位符，发起请求时替换为所选语言。")
        prompt_hint.setObjectName("Hint")
        prompt_hint.setWordWrap(True)
        panel_layout.addWidget(prompt_hint)
        layout.addWidget(panel, 1)
        return page

    def _build_shortcut_page(self) -> QWidget:
        page, layout = self._page_scaffold("快捷键", "在其他应用中开始框选，或重新识别同一片区域。")
        panel, panel_layout = self._panel()
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(icon_label("shortcut"))
        title = QLabel("全局快捷键")
        title.setObjectName("SectionTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        panel_layout.addLayout(title_row)

        self.capture_shortcut_hint_label = QLabel()
        self.capture_shortcut_hint_label.setObjectName("Hint")
        self.capture_shortcut_input = ShortcutCaptureEdit(self.capture_shortcut_hint_label)
        self.capture_shortcut_input.setAccessibleName("开始框选快捷键")
        self.capture_shortcut_input.setKeySequence(DEFAULT_CAPTURE_SHORTCUT)
        capture_group, capture_layout = self._field_group()
        capture_layout.addWidget(self.capture_shortcut_input)
        capture_layout.addWidget(self.capture_shortcut_hint_label)
        self.capture_shortcut_row = self._settings_row("开始框选", "重新选择屏幕区域", capture_group)
        panel_layout.addWidget(self.capture_shortcut_row)
        panel_layout.addWidget(self._divider())

        self.refresh_shortcut_hint_label = QLabel()
        self.refresh_shortcut_hint_label.setObjectName("Hint")
        self.refresh_shortcut_input = ShortcutCaptureEdit(self.refresh_shortcut_hint_label)
        self.refresh_shortcut_input.setAccessibleName("刷新截图快捷键")
        self.refresh_shortcut_input.setKeySequence(DEFAULT_REFRESH_SHORTCUT)
        shortcut_group, shortcut_layout = self._field_group()
        shortcut_layout.addWidget(self.refresh_shortcut_input)
        shortcut_layout.addWidget(self.refresh_shortcut_hint_label)
        self.refresh_shortcut_row = self._settings_row("刷新截图", "再次识别上次框选区域", shortcut_group)
        panel_layout.addWidget(self.refresh_shortcut_row)
        layout.addWidget(panel)
        layout.addSpacing(16)
        note = QFrame()
        note.setObjectName("NoteCard")
        note_layout = QVBoxLayout(note)
        note_layout.setContentsMargins(24, 16, 24, 16)
        note_layout.setSpacing(8)
        note_title = QLabel("组合键被占用时")
        note_title.setObjectName("CardTitle")
        note_text = QLabel("保存会提示冲突并保留原有快捷键。请更换组合键后重试。")
        note_text.setObjectName("CardDetail")
        note_text.setWordWrap(True)
        note_layout.addWidget(note_title)
        note_layout.addWidget(note_text)
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _build_about_page(self) -> QWidget:
        page, layout = self._page_scaffold("关于", "OnT · 识别与翻译", with_save=False)
        panel, panel_layout = self._panel()
        title_row = QHBoxLayout()
        title_row.setSpacing(16)
        title_row.addWidget(icon_label("brand", size=32))
        name = QLabel("OnT")
        name.setObjectName("CaptureTitle")
        title_row.addWidget(name)
        title_row.addStretch(1)
        title_row.addWidget(Pill("v1.0.0"))
        panel_layout.addLayout(title_row)
        description = QLabel("从屏幕区域或剪贴板图片提取文字，在桌面悬浮窗中查看翻译。")
        description.setObjectName("PageDescription")
        description.setWordWrap(True)
        panel_layout.addWidget(description)
        panel_layout.addWidget(self._divider())
        for title, detail in (
            ("识别与翻译", "独立的服务配置、模型与思考程度"),
            ("结果显示", "流式文本与 Markdown 排版"),
            ("桌面操作", "全局快捷键、悬浮字幕与系统托盘"),
        ):
            row = QHBoxLayout()
            row.setSpacing(24)
            label = QLabel(title)
            label.setObjectName("RowLabel")
            label.setFixedWidth(152)
            value = QLabel(detail)
            value.setObjectName("CardDetail")
            value.setWordWrap(True)
            row.addWidget(label)
            row.addWidget(value, 1)
            panel_layout.addLayout(row)
        layout.addWidget(panel)
        layout.addSpacing(16)
        stack = QLabel("PyQt6 Widgets · OpenAI Chat Completions 兼容接口")
        stack.setObjectName("Hint")
        stack.setWordWrap(True)
        layout.addWidget(stack)
        layout.addStretch(1)
        return page
