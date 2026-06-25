"""
Log viewer widget.

An in-app log panel that:
  - Subscribes to the srt_agent logger via a Qt-safe handler
  - Colours lines by log level
  - Auto-scrolls to the bottom
  - Provides a Clear button and a level filter ComboBox
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

_LEVEL_COLOURS: dict[int, str] = {
    logging.DEBUG:    "#89dceb",   # cyan
    logging.INFO:     "#cdd6f4",   # default text
    logging.WARNING:  "#f9e2af",   # yellow
    logging.ERROR:    "#f38ba8",   # red
    logging.CRITICAL: "#ff0000",   # bright red
}


class _QtLogSignal(QObject):
    """Bridge: logging → Qt signal (thread-safe)."""
    record_emitted = Signal(int, str)  # (levelno, formatted_message)


class _QtLogHandler(logging.Handler):
    """Logging handler that emits a Qt signal per log record."""

    def __init__(self) -> None:
        super().__init__()
        self._signal_obj = _QtLogSignal()
        self.record_emitted = self._signal_obj.record_emitted
        fmt = logging.Formatter(
            "%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
            datefmt="%H:%M:%S",
        )
        self.setFormatter(fmt)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self._signal_obj.record_emitted.emit(record.levelno, msg)
        except Exception:
            self.handleError(record)


class LogViewerWidget(QWidget):
    """
    Scrollable in-app log viewer.

    Attaches a :class:`_QtLogHandler` to the ``srt_agent`` logger and
    renders each record with level-appropriate colour.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._handler: _QtLogHandler | None = None
        self._current_level = logging.DEBUG
        self._setup_ui()
        self._attach_handler()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        toolbar = QHBoxLayout()
        self._level_combo = QComboBox()
        for name in ("DEBUG", "INFO", "WARNING", "ERROR"):
            self._level_combo.addItem(name)
        self._level_combo.setCurrentText("INFO")
        self._level_combo.setFixedWidth(100)

        self._btn_clear = QPushButton("Clear")
        self._btn_clear.setFixedWidth(70)

        toolbar.addWidget(self._level_combo)
        toolbar.addStretch()
        toolbar.addWidget(self._btn_clear)

        self._editor = QTextEdit()
        self._editor.setReadOnly(True)
        self._editor.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self._editor.document().setMaximumBlockCount(5_000)

        layout.addLayout(toolbar)
        layout.addWidget(self._editor)

        self._btn_clear.clicked.connect(self._editor.clear)
        self._level_combo.currentTextChanged.connect(self._on_level_changed)

    def _attach_handler(self) -> None:
        self._handler = _QtLogHandler()
        self._handler.record_emitted.connect(self._append_record)
        logging.getLogger("srt_agent").addHandler(self._handler)

    def _on_level_changed(self, level_name: str) -> None:
        self._current_level = getattr(logging, level_name, logging.INFO)
        if self._handler:
            self._handler.setLevel(self._current_level)

    def _append_record(self, levelno: int, message: str) -> None:
        if levelno < self._current_level:
            return
        colour = _LEVEL_COLOURS.get(levelno, "#cdd6f4")
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(colour))

        cursor = self._editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(message + "\n", fmt)

        # Auto-scroll only if near the bottom
        scrollbar = self._editor.verticalScrollBar()
        if scrollbar.value() >= scrollbar.maximum() - 20:
            scrollbar.setValue(scrollbar.maximum())

    def closeEvent(self, event: object) -> None:  # type: ignore[override]
        if self._handler:
            logging.getLogger("srt_agent").removeHandler(self._handler)
        super().closeEvent(event)  # type: ignore[arg-type]
