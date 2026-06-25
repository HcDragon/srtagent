"""
Theme engine.

Provides dark, light, and system-aware QSS stylesheets.
All colours are defined as tokens so the whole palette can be swapped
by changing a single dict.
"""

from __future__ import annotations

from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import QApplication

from srt_agent.enums import AppTheme

# ── Colour tokens ─────────────────────────────────────────────────────────────

_DARK: Final[dict[str, str]] = {
    "bg_base":       "#1e1e2e",
    "bg_surface":    "#2a2a3e",
    "bg_elevated":   "#313147",
    "bg_hover":      "#3a3a52",
    "bg_selected":   "#4a4a6a",
    "accent":        "#7c6af7",
    "accent_hover":  "#9580ff",
    "accent_text":   "#ffffff",
    "text_primary":  "#cdd6f4",
    "text_secondary":"#a6adc8",
    "text_disabled": "#585b70",
    "border":        "#45475a",
    "border_focus":  "#7c6af7",
    "success":       "#a6e3a1",
    "warning":       "#f9e2af",
    "error":         "#f38ba8",
    "scrollbar_bg":  "#1e1e2e",
    "scrollbar_fg":  "#45475a",
}

_LIGHT: Final[dict[str, str]] = {
    "bg_base":       "#eff1f5",
    "bg_surface":    "#e6e9ef",
    "bg_elevated":   "#dce0e8",
    "bg_hover":      "#ccd0da",
    "bg_selected":   "#bcc0cc",
    "accent":        "#7287fd",
    "accent_hover":  "#5c6fd6",
    "accent_text":   "#ffffff",
    "text_primary":  "#4c4f69",
    "text_secondary":"#6c6f85",
    "text_disabled": "#acb0be",
    "border":        "#bcc0cc",
    "border_focus":  "#7287fd",
    "success":       "#40a02b",
    "warning":       "#df8e1d",
    "error":         "#d20f39",
    "scrollbar_bg":  "#eff1f5",
    "scrollbar_fg":  "#bcc0cc",
}


def _build_qss(t: dict[str, str]) -> str:
    return f"""
/* ── Base ───────────────────────────────────────────────────────────── */
QWidget {{
    background-color: {t['bg_base']};
    color: {t['text_primary']};
    font-family: "SF Pro Text", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}
QMainWindow {{
    background-color: {t['bg_base']};
}}

/* ── Panels / Frames ────────────────────────────────────────────────── */
QFrame, QGroupBox {{
    background-color: {t['bg_surface']};
    border: 1px solid {t['border']};
    border-radius: 6px;
}}
QGroupBox::title {{
    color: {t['text_secondary']};
    subcontrol-origin: margin;
    left: 8px;
    padding: 0 4px;
}}

/* ── Toolbar ────────────────────────────────────────────────────────── */
QToolBar {{
    background-color: {t['bg_surface']};
    border-bottom: 1px solid {t['border']};
    spacing: 4px;
    padding: 2px 6px;
}}
QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 8px;
    color: {t['text_primary']};
}}
QToolButton:hover {{
    background-color: {t['bg_hover']};
    border-color: {t['border']};
}}
QToolButton:pressed {{
    background-color: {t['bg_selected']};
}}

/* ── Menu bar ───────────────────────────────────────────────────────── */
QMenuBar {{
    background-color: {t['bg_surface']};
    border-bottom: 1px solid {t['border']};
    padding: 2px;
}}
QMenuBar::item {{
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background-color: {t['bg_hover']};
}}
QMenu {{
    background-color: {t['bg_elevated']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    padding: 4px 0;
}}
QMenu::item {{
    padding: 6px 28px 6px 16px;
    border-radius: 4px;
    margin: 1px 4px;
}}
QMenu::item:selected {{
    background-color: {t['accent']};
    color: {t['accent_text']};
}}
QMenu::separator {{
    height: 1px;
    background: {t['border']};
    margin: 4px 8px;
}}

/* ── Status bar ─────────────────────────────────────────────────────── */
QStatusBar {{
    background-color: {t['bg_surface']};
    border-top: 1px solid {t['border']};
    color: {t['text_secondary']};
    padding: 2px 8px;
    font-size: 12px;
}}

/* ── Buttons ────────────────────────────────────────────────────────── */
QPushButton {{
    background-color: {t['bg_elevated']};
    color: {t['text_primary']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    padding: 6px 16px;
    min-height: 28px;
}}
QPushButton:hover {{
    background-color: {t['bg_hover']};
    border-color: {t['accent']};
}}
QPushButton:pressed {{
    background-color: {t['bg_selected']};
}}
QPushButton:disabled {{
    color: {t['text_disabled']};
    border-color: {t['border']};
}}
QPushButton#primary {{
    background-color: {t['accent']};
    color: {t['accent_text']};
    border: none;
    font-weight: 600;
}}
QPushButton#primary:hover {{
    background-color: {t['accent_hover']};
}}
QPushButton#primary:disabled {{
    background-color: {t['bg_selected']};
    color: {t['text_disabled']};
}}
QPushButton#danger {{
    background-color: transparent;
    color: {t['error']};
    border-color: {t['error']};
}}
QPushButton#danger:hover {{
    background-color: {t['error']};
    color: {t['accent_text']};
}}

/* ── Input fields ───────────────────────────────────────────────────── */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{
    background-color: {t['bg_elevated']};
    color: {t['text_primary']};
    border: 1px solid {t['border']};
    border-radius: 5px;
    padding: 5px 8px;
    selection-background-color: {t['accent']};
    selection-color: {t['accent_text']};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {t['border_focus']};
}}
QLineEdit:disabled, QTextEdit:disabled {{
    color: {t['text_disabled']};
    background-color: {t['bg_surface']};
}}

/* ── ComboBox ───────────────────────────────────────────────────────── */
QComboBox {{
    background-color: {t['bg_elevated']};
    color: {t['text_primary']};
    border: 1px solid {t['border']};
    border-radius: 5px;
    padding: 5px 8px;
    min-height: 28px;
}}
QComboBox:hover {{ border-color: {t['accent']}; }}
QComboBox:focus {{ border-color: {t['border_focus']}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: right center;
    width: 24px;
    border-left: 1px solid {t['border']};
    border-radius: 0 5px 5px 0;
}}
QComboBox QAbstractItemView {{
    background-color: {t['bg_elevated']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    selection-background-color: {t['accent']};
    selection-color: {t['accent_text']};
    padding: 4px;
}}

/* ── CheckBox / RadioButton ─────────────────────────────────────────── */
QCheckBox, QRadioButton {{
    color: {t['text_primary']};
    spacing: 6px;
    background: transparent;
    border: none;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {t['border']};
    border-radius: 3px;
    background-color: {t['bg_elevated']};
}}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background-color: {t['accent']};
    border-color: {t['accent']};
}}

/* ── Slider ─────────────────────────────────────────────────────────── */
QSlider::groove:horizontal {{
    height: 4px;
    background: {t['border']};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {t['accent']};
    border: none;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}
QSlider::sub-page:horizontal {{
    background: {t['accent']};
    border-radius: 2px;
}}

/* ── Tab widget ─────────────────────────────────────────────────────── */
QTabWidget::pane {{
    border: 1px solid {t['border']};
    border-radius: 0 6px 6px 6px;
    background-color: {t['bg_surface']};
}}
QTabBar::tab {{
    background-color: {t['bg_base']};
    color: {t['text_secondary']};
    border: 1px solid {t['border']};
    border-bottom: none;
    padding: 7px 18px;
    border-radius: 6px 6px 0 0;
    margin-right: 2px;
}}
QTabBar::tab:selected {{
    background-color: {t['bg_surface']};
    color: {t['text_primary']};
    border-color: {t['border']};
}}
QTabBar::tab:hover:!selected {{
    background-color: {t['bg_hover']};
    color: {t['text_primary']};
}}

/* ── Table / List ───────────────────────────────────────────────────── */
QTableWidget, QListWidget, QTreeWidget {{
    background-color: {t['bg_surface']};
    alternate-background-color: {t['bg_elevated']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    gridline-color: {t['border']};
    outline: none;
}}
QTableWidget::item, QListWidget::item, QTreeWidget::item {{
    padding: 4px 8px;
    border-radius: 3px;
}}
QTableWidget::item:selected, QListWidget::item:selected,
QTreeWidget::item:selected {{
    background-color: {t['accent']};
    color: {t['accent_text']};
}}
QTableWidget::item:hover, QListWidget::item:hover {{
    background-color: {t['bg_hover']};
}}
QHeaderView::section {{
    background-color: {t['bg_elevated']};
    color: {t['text_secondary']};
    border: none;
    border-right: 1px solid {t['border']};
    border-bottom: 1px solid {t['border']};
    padding: 6px 8px;
    font-weight: 600;
    font-size: 12px;
}}

/* ── ScrollBar ──────────────────────────────────────────────────────── */
QScrollBar:vertical {{
    background: {t['scrollbar_bg']};
    width: 8px;
    border-radius: 4px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {t['scrollbar_fg']};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t['accent']};
}}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{
    background: {t['scrollbar_bg']};
    height: 8px;
    border-radius: 4px;
    margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: {t['scrollbar_fg']};
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {t['accent']};
}}

/* ── Progress bar ───────────────────────────────────────────────────── */
QProgressBar {{
    background-color: {t['bg_elevated']};
    border: 1px solid {t['border']};
    border-radius: 5px;
    height: 8px;
    text-align: center;
    font-size: 11px;
    color: {t['text_secondary']};
}}
QProgressBar::chunk {{
    background-color: {t['accent']};
    border-radius: 4px;
}}

/* ── Splitter ───────────────────────────────────────────────────────── */
QSplitter::handle {{
    background-color: {t['border']};
}}
QSplitter::handle:horizontal {{ width: 2px; }}
QSplitter::handle:vertical   {{ height: 2px; }}

/* ── Dialog ─────────────────────────────────────────────────────────── */
QDialog {{
    background-color: {t['bg_base']};
}}

/* ── Label ──────────────────────────────────────────────────────────── */
QLabel {{
    background: transparent;
    border: none;
    color: {t['text_primary']};
}}
QLabel#heading {{
    font-size: 15px;
    font-weight: 700;
    color: {t['text_primary']};
}}
QLabel#subheading {{
    font-size: 12px;
    color: {t['text_secondary']};
}}
QLabel#success {{ color: {t['success']}; }}
QLabel#warning {{ color: {t['warning']}; }}
QLabel#error   {{ color: {t['error']};   }}
"""


class ThemeEngine:
    """Applies a QSS theme to a :class:`QApplication` instance."""

    def __init__(self, app: QApplication) -> None:
        self._app = app

    def apply(self, theme: AppTheme) -> None:
        """
        Apply *theme* to the application.

        Args:
            theme: One of DARK, LIGHT, or SYSTEM.
        """
        if theme == AppTheme.SYSTEM:
            theme = self._detect_system_theme()
        tokens = _DARK if theme == AppTheme.DARK else _LIGHT
        self._app.setStyleSheet(_build_qss(tokens))
        self._apply_palette(tokens)

    def _apply_palette(self, t: dict[str, str]) -> None:
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window,          QColor(t["bg_base"]))
        palette.setColor(QPalette.ColorRole.WindowText,      QColor(t["text_primary"]))
        palette.setColor(QPalette.ColorRole.Base,            QColor(t["bg_elevated"]))
        palette.setColor(QPalette.ColorRole.AlternateBase,   QColor(t["bg_surface"]))
        palette.setColor(QPalette.ColorRole.Text,            QColor(t["text_primary"]))
        palette.setColor(QPalette.ColorRole.Button,          QColor(t["bg_elevated"]))
        palette.setColor(QPalette.ColorRole.ButtonText,      QColor(t["text_primary"]))
        palette.setColor(QPalette.ColorRole.Highlight,       QColor(t["accent"]))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(t["accent_text"]))
        palette.setColor(QPalette.ColorRole.Link,            QColor(t["accent"]))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["text_disabled"]))
        self._app.setPalette(palette)

    @staticmethod
    def _detect_system_theme() -> AppTheme:
        """Best-effort system dark mode detection."""
        palette = QApplication.palette()
        bg = palette.color(QPalette.ColorRole.Window).lightness()
        return AppTheme.DARK if bg < 128 else AppTheme.LIGHT

    @staticmethod
    def tokens(theme: AppTheme) -> dict[str, str]:
        """Return the raw colour token dict for *theme*."""
        if theme == AppTheme.DARK:
            return _DARK
        return _LIGHT
