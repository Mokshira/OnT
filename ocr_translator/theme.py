from __future__ import annotations

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QWidget


# Light theme: neutral surfaces, one restrained blue accent.
WINDOW_BG = "#f5f5f5"
BG_BASE = WINDOW_BG
SURFACE = "#ffffff"
SURFACE_2 = "#f1f1f1"
SURFACE_3 = "#e9e9e9"
SIDEBAR_BG = WINDOW_BG
NAV_HOVER = "rgba(0, 0, 0, 8)"
NAV_PRESSED = "rgba(0, 0, 0, 16)"
LINE = "rgba(0, 0, 0, 18)"
LINE_STRONG = "#d4d4d4"
LINE_SOFT = "rgba(0, 0, 0, 12)"
INK = "#202020"
INK_HOVER = "#363636"
INK_PRESSED = "#171717"
INK_2 = "#484848"
INK_3 = "#6c6c6c"
INK_4 = INK_3
INK_5 = "#b5b5b5"
BLUE = "#3264d8"
BLUE_HOVER = "#2856c1"
BLUE_PRESSED = "#244ba5"
BLUE_SOFT = "#edf2fc"
BLUE_SOFT_STRONG = "#e1e9f9"
BLUE_RING = "rgba(50, 100, 216, 40)"
OK = "#52745d"
OK_SOFT = "#f0f4f1"
WARN = "#8a6e43"
WARN_SOFT = "#f6f3ed"
ERR = "#a45454"
ERR_SOFT = "#f7eeee"
ERR_BORDER = "rgba(164, 84, 84, 18)"
BLUE_BORDER = BLUE_RING
BLUE_BORDER_HOVER = BLUE_RING
WARN_BORDER = "rgba(138, 110, 67, 18)"
SEG_BG = SURFACE_3
TOGGLE_OFF = "#cecece"
TOAST_BG = "#262626"

# Spacing and sizing use the same 8px rhythm throughout the window.
SPACE_SM = 8
SPACE_MD = 16
SPACE_LG = 24
PAGE_PADDING = 32
RADIUS_CARD = 16
RADIUS_PANEL = 16
RADIUS_CONTROL = 10
RADIUS_SM = 6
SIDEBAR_WIDTH = 208
SIDEBAR_COLLAPSED_WIDTH = 64
SIDEBAR_TOGGLE_WIDTH = 32
SIDEBAR_TOGGLE_HEIGHT = 32
SIDEBAR_TOGGLE_MARGIN = 16
SIDEBAR_TOGGLE_MARGIN_COLLAPSED = 16
SIDEBAR_TOGGLE_BOTTOM_MARGIN = 24
SIDEBAR_TOGGLE_SIZE = SIDEBAR_TOGGLE_HEIGHT
# Page layouts own the outer padding; avoid a second inset frame.
CONTENT_MARGIN = 0
TOAST_BOTTOM_OFFSET = 24
NAV_ITEM_HEIGHT = 40
NAV_ITEM_SPACING = 8
CONTROL_HEIGHT = 40
COMBO_HEIGHT = 40
BASE_FONT_PIXEL_SIZE = 13

FONT_FAMILIES = [
    "Inter",
    "Geist",
    "Plus Jakarta Sans",
    "Segoe UI Variable Text",
    "Segoe UI",
    "MiSans",
    "PingFang SC",
    "HarmonyOS Sans SC",
    "Noto Sans SC",
    "Microsoft YaHei UI",
]
MONO_FONT_FAMILIES = ["JetBrains Mono", "Geist Mono", "Cascadia Code", "Consolas"]


def make_font(
    pixel_size: int = BASE_FONT_PIXEL_SIZE,
    weight: QFont.Weight = QFont.Weight.Normal,
    *,
    monospaced: bool = False,
) -> QFont:
    """Qt's equivalent of tabular-nums, shared by labels and text documents."""
    font = QFont()
    font.setFamilies(MONO_FONT_FAMILIES if monospaced else FONT_FAMILIES)
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    # QSS does not support font-variant-numeric. Set OpenType features on the
    # inherited QFont instead, so model IDs, dimensions and shortcut values
    # retain lining, equal-width digits even when their size/weight changes.
    if hasattr(font, "setFeature") and hasattr(QFont, "Tag"):
        font.setFeature(QFont.Tag("tnum"), 1)
        font.setFeature(QFont.Tag("lnum"), 1)
    return font


def build_stylesheet() -> str:
    """Window-scoped QSS; configurable subtitle colors remain independent."""
    return f"""
    QMainWindow#MainWindow,
    QWidget#AppRoot {{
        background: {WINDOW_BG};
        color: {INK};
    }}
    QWidget#SettingsRoot,
    QWidget#ContentViewport,
    QWidget#SettingsPageViewport,
    QWidget#SidebarNav,
    QWidget#BrandRow,
    QWidget#FieldGroup {{
        background: transparent;
        color: {INK};
    }}
    QLabel {{
        background: transparent;
        color: {INK_2};
        font-size: 13px;
    }}
    QLabel#AppBrand {{
        color: {INK};
        font-size: 22px;
        font-weight: 600;
    }}
    QLabel#BrandDetail,
    QLabel#NavigationLabel {{
        color: {INK_3};
        font-size: 11px;
        font-weight: 400;
    }}
    QLabel#NavigationLabel {{ padding-left: 12px; }}
    QLabel#PageTitle {{
        color: {INK};
        font-size: 26px;
        font-weight: 600;
    }}
    QLabel#PageDescription {{
        color: {INK_3};
        font-size: 13px;
    }}
    QLabel#SectionTitle {{
        color: {INK};
        font-size: 15px;
        font-weight: 600;
    }}
    QLabel#CaptureTitle {{
        color: {INK};
        font-size: 20px;
        font-weight: 600;
    }}
    QLabel#CardTitle,
    QLabel#ModelName {{
        color: {INK};
        font-size: 14px;
        font-weight: 500;
    }}
    QLabel#CardDetail {{ color: {INK_3}; font-size: 12px; }}
    QLabel#Hint,
    QLabel#RowDescription {{ color: {INK_3}; font-size: 11px; }}
    QLabel#RowLabel {{ color: {INK_2}; font-size: 13px; font-weight: 500; }}
    QLabel#Muted {{ color: {INK_4}; font-size: 12px; }}
    QLabel#ResultSummary {{ color: {INK_2}; font-size: 13px; }}
    QLabel#BrandMark {{
        background: {INK};
        border: none;
        border-radius: 10px;
    }}
    QLabel#CaptureIcon {{
        background: {SURFACE_2};
        border: none;
        border-radius: 12px;
    }}

    QFrame#Sidebar {{
        background: {SIDEBAR_BG};
        border: none;
        border-right: 1px solid {LINE_SOFT};
    }}
    QFrame#ContentArea,
    QFrame#ContentCard {{ background: transparent; border: none; }}
    QFrame#CapturePanel,
    QFrame#StatusCard,
    QFrame#PreviewCard,
    QFrame#ResultCard,
    QFrame#RecentResultCard,
    QFrame#SettingsPanel,
    QFrame#AboutPanel {{
        background: {SURFACE};
        border: none;
        border-radius: {RADIUS_CARD}px;
    }}
    QFrame#SettingsPageActions {{
        background: {WINDOW_BG};
        border: none;
        border-top: 1px solid {LINE_SOFT};
    }}
    QFrame#HintCard,
    QFrame#NoteCard {{
        background: {SURFACE_2};
        border: none;
        border-radius: {RADIUS_CONTROL}px;
    }}
    QFrame#SettingsRow {{ background: transparent; border: none; }}
    QFrame#Divider {{
        background: {LINE_SOFT};
        border: none;
        max-height: 1px;
    }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QStackedWidget {{ background: transparent; border: none; }}

    QPushButton {{
        min-height: 22px;
        padding: 8px 16px;
        border: 1px solid transparent;
        border-radius: {RADIUS_CONTROL}px;
        background: transparent;
        color: {INK_2};
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{ background: {SURFACE_2}; }}
    QPushButton:pressed {{ background: {SURFACE_3}; }}
    QPushButton:focus {{ border-color: {LINE_STRONG}; }}
    QPushButton:disabled {{
        background: transparent;
        color: {INK_5};
        border-color: transparent;
    }}
    QPushButton[variant="primary"],
    QPushButton[variant="blue"],
    QPushButton#PrimaryButton {{
        background: {BLUE};
        color: {SURFACE};
        border-color: transparent;
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover,
    QPushButton[variant="blue"]:hover,
    QPushButton#PrimaryButton:hover {{ background: {BLUE_HOVER}; }}
    QPushButton[variant="primary"]:pressed,
    QPushButton[variant="blue"]:pressed,
    QPushButton#PrimaryButton:pressed {{ background: {BLUE_PRESSED}; }}
    QPushButton[variant="primary"]:disabled,
    QPushButton[variant="blue"]:disabled {{
        background: {SURFACE_3};
        color: {INK_5};
    }}
    QPushButton[variant="ghost"],
    QPushButton#SecondaryButton {{
        background: {SURFACE};
        border-color: {LINE};
    }}
    QPushButton[variant="ghost"]:hover,
    QPushButton#SecondaryButton:hover {{ background: {SURFACE_2}; }}
    QPushButton[variant="ghost"]:pressed,
    QPushButton#SecondaryButton:pressed {{ background: {SURFACE_3}; }}
    QPushButton[variant="soft"] {{ background: {SURFACE_2}; }}
    QPushButton[variant="soft"]:hover {{ background: {SURFACE_3}; }}
    QPushButton[variant="danger"] {{ color: {ERR}; background: transparent; }}
    QPushButton[variant="danger"]:hover {{ background: {ERR_SOFT}; }}
    QPushButton[variant="link"] {{
        min-height: 16px;
        padding: 4px 0px;
        background: transparent;
        border: none;
        color: {INK_3};
        text-align: left;
        font-size: 12px;
    }}
    QPushButton[variant="link"]:hover {{ color: {BLUE}; }}
    QPushButton[variant="link"]:focus {{ color: {BLUE}; }}
    QPushButton[variant="link"]:disabled {{ color: {INK_5}; }}
    QPushButton#ClipboardButton {{
        background: transparent;
        color: {INK_3};
        border-color: transparent;
    }}
    QPushButton#ClipboardButton:hover {{ background: {SURFACE_3}; }}
    QPushButton#ClipboardButton:checked {{
        color: {BLUE};
        background: {BLUE_SOFT};
    }}
    QPushButton#IconButton,
    QPushButton#SidebarToggle {{
        min-width: 0px;
        min-height: 0px;
        padding: 0px;
        background: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
    }}
    QPushButton#IconButton:hover,
    QPushButton#SidebarToggle:hover {{ background: {SURFACE_3}; }}
    QPushButton#IconButton:focus,
    QPushButton#SidebarToggle:focus {{ border-color: {LINE_STRONG}; }}
    QPushButton#IconButton[variant="danger"]:hover {{ background: {ERR_SOFT}; }}

    QLineEdit,
    QPlainTextEdit,
    QTextBrowser,
    QComboBox,
    QKeySequenceEdit {{
        min-height: 22px;
        background: {SURFACE};
        border: 1px solid {LINE};
        border-radius: {RADIUS_CONTROL}px;
        padding: 8px 12px;
        color: {INK};
        selection-background-color: {BLUE_SOFT_STRONG};
        selection-color: {INK};
        placeholder-text-color: {INK_3};
        font-size: 13px;
    }}
    QLineEdit:hover,
    QPlainTextEdit:hover,
    QComboBox:hover,
    QKeySequenceEdit:hover {{ border-color: {LINE_STRONG}; }}
    QLineEdit:focus,
    QPlainTextEdit:focus,
    QTextBrowser:focus,
    QComboBox:focus,
    QComboBox:on,
    QKeySequenceEdit:focus {{ border-color: {BLUE}; }}
    QLineEdit:disabled,
    QPlainTextEdit:disabled,
    QTextBrowser:disabled,
    QComboBox:disabled,
    QKeySequenceEdit:disabled {{ background: {SURFACE_2}; color: {INK_5}; }}
    QLineEdit[readOnly="true"] {{ background: {SURFACE_2}; }}
    QComboBox {{ padding-right: 32px; }}
    QComboBox QLineEdit {{
        min-height: 0px;
        background: transparent;
        border: none;
        border-radius: 0px;
        padding: 0px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 32px;
        border: none;
        background: transparent;
    }}
    QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
    QComboBox QAbstractItemView {{
        background: {SURFACE};
        border: 1px solid {LINE};
        border-radius: {RADIUS_CONTROL}px;
        color: {INK};
        selection-background-color: {SURFACE_2};
        selection-color: {INK};
        outline: none;
        padding: 4px;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 32px;
        padding: 0px 8px;
        border: none;
        border-radius: {RADIUS_SM}px;
    }}
    QComboBox QAbstractItemView::item:hover {{ background: {SURFACE_2}; }}
    QPlainTextEdit#PromptEditor {{
        background: {WINDOW_BG};
        padding: 16px;
        border-color: transparent;
        font-size: 14px;
    }}
    QPlainTextEdit#PromptEditor:focus {{ border-color: {BLUE_RING}; }}

    QWidget#SegmentedControl {{
        background: {SEG_BG};
        border: none;
        border-radius: {RADIUS_CONTROL}px;
    }}
    QPushButton#SegmentButton {{
        min-height: 0px;
        padding: 4px 16px;
        border: 1px solid transparent;
        border-radius: 8px;
        color: {INK_3};
        background: transparent;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#SegmentButton:hover {{ color: {INK}; background: transparent; }}
    QPushButton#SegmentButton[active="true"] {{
        color: {INK};
        background: {SURFACE};
        font-weight: 600;
    }}
    QPushButton#SegmentButton:focus {{ border-color: {LINE_STRONG}; }}
    QPushButton#SegmentButton:disabled {{ color: {INK_5}; background: transparent; }}
    QLabel#Pill {{
        padding: 4px 8px;
        border: none;
        border-radius: {RADIUS_SM}px;
        background: {SURFACE_2};
        color: {INK_3};
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#Pill[tone="blue"] {{ background: {BLUE_SOFT}; color: {BLUE}; }}
    QLabel#Pill[tone="ok"] {{ background: {OK_SOFT}; color: {OK}; }}
    QLabel#Pill[tone="warn"] {{ background: {WARN_SOFT}; color: {WARN}; }}
    QLabel#Pill[tone="outline"] {{ background: {SURFACE_2}; color: {INK_2}; }}
    QLabel#Kbd {{
        padding: 4px 8px;
        background: {SURFACE_2};
        color: {INK_2};
        border: none;
        border-radius: {RADIUS_SM}px;
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#PreviewCanvas {{
        background: {WINDOW_BG};
        border: none;
        border-radius: {RADIUS_CONTROL}px;
        color: {INK_4};
        font-size: 12px;
    }}
    QTextBrowser#ResultOutput {{
        background: transparent;
        border: none;
        border-radius: 0px;
        padding: 0px;
        font-size: 14px;
    }}
    QLabel#Toast {{
        padding: 8px 16px;
        background: {TOAST_BG};
        color: {SURFACE};
        border: none;
        border-radius: {RADIUS_CONTROL}px;
        font-size: 12px;
        font-weight: 500;
    }}
    QToolTip {{
        background: {TOAST_BG};
        color: {SURFACE};
        border: none;
        border-radius: {RADIUS_SM}px;
        padding: 8px;
        font-size: 11px;
    }}
    QScrollBar:vertical {{
        width: 8px;
        margin: 8px 0px;
        background: transparent;
    }}
    QScrollBar::handle:vertical {{
        min-height: 24px;
        background: #cccccc;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical:hover {{ background: #b5b5b5; }}
    QScrollBar::handle:vertical:pressed {{ background: #929292; }}
    QScrollBar::add-line:vertical,
    QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical,
    QScrollBar::sub-page:vertical {{ width: 0; height: 0; background: transparent; }}
    QScrollBar:horizontal {{ height: 8px; margin: 0px 8px; background: transparent; }}
    QScrollBar::handle:horizontal {{
        min-width: 24px;
        background: #cccccc;
        border-radius: 4px;
    }}
    QScrollBar::handle:horizontal:hover {{ background: #b5b5b5; }}
    QScrollBar::add-line:horizontal,
    QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal,
    QScrollBar::sub-page:horizontal {{ width: 0; height: 0; background: transparent; }}
    """


def apply_window_theme(widget: QWidget) -> None:
    """Apply fonts and surfaces locally, without changing QApplication state."""
    widget.setFont(make_font())
    widget.setStyleSheet(build_stylesheet())
