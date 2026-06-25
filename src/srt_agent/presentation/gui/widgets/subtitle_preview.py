"""
Subtitle preview widget.

Displays SRT, VTT, or ASS subtitle content with lightweight syntax
highlighting (timestamp, index, and text lines in distinct colours).
"""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from srt_agent.core.models.subtitle import SubtitleTrack
from srt_agent.core.services.subtitle_serialiser import SubtitleSerialiser
from srt_agent.enums import AppTheme

_SERIALISER = SubtitleSerialiser()


class _SubtitleHighlighter(QSyntaxHighlighter):
    """Minimal syntax highlighter for SRT/VTT content."""

    def __init__(self, parent: object, theme: AppTheme) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        dark = theme == AppTheme.DARK

        self._fmt_index = QTextCharFormat()
        self._fmt_index.setForeground(QColor("#7c6af7" if dark else "#7287fd"))
        self._fmt_index.setFontWeight(QFont.Weight.Bold)

        self._fmt_ts = QTextCharFormat()
        self._fmt_ts.setForeground(QColor("#89dceb" if dark else "#04a5e5"))

        self._fmt_text = QTextCharFormat()
        self._fmt_text.setForeground(QColor("#cdd6f4" if dark else "#4c4f69"))

        self._fmt_header = QTextCharFormat()
        self._fmt_header.setForeground(QColor("#a6e3a1" if dark else "#40a02b"))
        self._fmt_header.setFontWeight(QFont.Weight.Bold)

    def highlightBlock(self, text: str) -> None:
        # WEBVTT / Script Info headers
        if text.startswith("WEBVTT") or text.startswith("["):
            self.setFormat(0, len(text), self._fmt_header)
            return
        # Timestamp lines (SRT/VTT)
        if re.search(r"\d{1,2}:\d{2}:\d{2}[,\.]\d{3}\s*-->", text):
            self.setFormat(0, len(text), self._fmt_ts)
            return
        # Pure digit lines = index
        if re.fullmatch(r"\s*\d+\s*", text):
            self.setFormat(0, len(text), self._fmt_index)
            return
        # Everything else = subtitle text
        if text.strip():
            self.setFormat(0, len(text), self._fmt_text)


class SubtitlePreviewWidget(QWidget):
    """
    Read-only subtitle preview pane.

    Call :meth:`load_track` to display a :class:`SubtitleTrack` as SRT,
    or :meth:`load_text` to display raw text directly.
    """

    def __init__(
        self,
        theme: AppTheme = AppTheme.DARK,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._track: SubtitleTrack | None = None
        self._current_fmt = "srt"
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Header row
        header = QHBoxLayout()
        self._lbl_title = QLabel("Subtitle Preview")
        self._lbl_title.setObjectName("heading")
        self._lbl_info  = QLabel("")
        self._lbl_info.setObjectName("subheading")
        self._btn_srt = QPushButton("SRT")
        self._btn_vtt = QPushButton("VTT")
        self._btn_ass = QPushButton("ASS")
        for btn in (self._btn_srt, self._btn_vtt, self._btn_ass):
            btn.setFixedWidth(48)
            btn.setCheckable(True)
        self._btn_srt.setChecked(True)

        header.addWidget(self._lbl_title)
        header.addWidget(self._lbl_info)
        header.addStretch()
        header.addWidget(self._btn_srt)
        header.addWidget(self._btn_vtt)
        header.addWidget(self._btn_ass)

        # Editor
        self._editor = QPlainTextEdit()
        self._editor.setReadOnly(True)
        self._editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        font = QFont("JetBrains Mono", 12) if self._is_font_available("JetBrains Mono") \
               else QFont("Menlo", 12)
        self._editor.setFont(font)

        self._highlighter = _SubtitleHighlighter(self._editor.document(), self._theme)

        layout.addLayout(header)
        layout.addWidget(self._editor)

        self._btn_srt.clicked.connect(lambda: self._switch_fmt("srt"))
        self._btn_vtt.clicked.connect(lambda: self._switch_fmt("vtt"))
        self._btn_ass.clicked.connect(lambda: self._switch_fmt("ass"))

    # ── Public API ───────────────────────────────────────────────────────────

    def load_track(self, track: SubtitleTrack) -> None:
        """Render *track* in the currently selected format."""
        self._track = track
        n = len(track.blocks)
        lang = track.language or "auto"
        self._lbl_info.setText(f"{n} blocks · {lang}")
        self._refresh()

    def load_text(self, text: str) -> None:
        """Display raw *text* directly (no format switching)."""
        self._track = None
        self._editor.setPlainText(text)

    def clear(self) -> None:
        self._track = None
        self._editor.clear()
        self._lbl_info.setText("")

    def apply_theme(self, theme: AppTheme) -> None:
        self._theme = theme
        self._highlighter = _SubtitleHighlighter(self._editor.document(), theme)
        self._editor.update()

    # ── Internal ─────────────────────────────────────────────────────────────

    def _switch_fmt(self, fmt: str) -> None:
        self._current_fmt = fmt
        for btn, name in ((self._btn_srt, "srt"), (self._btn_vtt, "vtt"), (self._btn_ass, "ass")):
            btn.setChecked(name == fmt)
        self._refresh()

    def _refresh(self) -> None:
        if self._track is None:
            return
        try:
            if self._current_fmt == "srt":
                text = _SERIALISER.render_srt(self._track)
            elif self._current_fmt == "vtt":
                text = _SERIALISER.render_vtt(self._track)
            else:
                text = _SERIALISER.render_ass(self._track)
            self._editor.setPlainText(text)
        except Exception as exc:
            self._editor.setPlainText(f"Error rendering preview:\n{exc}")

    @staticmethod
    def _is_font_available(name: str) -> bool:
        from PySide6.QtGui import QFontDatabase
        return name in QFontDatabase.families()
