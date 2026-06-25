"""
Video queue widget.

Supports:
  - Drag-and-drop from Finder / Explorer
  - Add via file dialog
  - Per-row status icon and progress bar
  - Remove selected / clear all
  - Signals for queue changes consumed by the main window
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from srt_agent.constants import SUPPORTED_VIDEO_EXTENSIONS
from srt_agent.core.models.job import ProcessingJob
from srt_agent.enums import JobStatus
from srt_agent.infrastructure.logging import get_logger

log = get_logger(__name__)

_STATUS_ICONS: dict[JobStatus, str] = {
    JobStatus.PENDING:              "⏳",
    JobStatus.QUEUED:               "▶",
    JobStatus.EXTRACTING_AUDIO:     "🎵",
    JobStatus.TRANSCRIBING:         "🎙",
    JobStatus.ENHANCING:            "✨",
    JobStatus.TRANSLATING:          "🌐",
    JobStatus.GENERATING_SUBTITLES: "📝",
    JobStatus.COMPLETED:            "✅",
    JobStatus.FAILED:               "❌",
    JobStatus.CANCELLED:            "⛔",
    JobStatus.SKIPPED:              "⏭",
}

_COL_STATUS  = 0
_COL_NAME    = 1
_COL_SIZE    = 2
_COL_LANG    = 3
_COL_PROGRESS= 4

_HEADERS = ["", "File", "Size", "Language", "Progress"]


class VideoQueueWidget(QWidget):
    """
    Table-based video queue with drag-and-drop support.

    Signals:
        files_added(list[Path]):  Emitted when new video paths are queued.
        remove_requested(UUID):   Emitted when user removes a job row.
        clear_requested():        Emitted when user clears the whole queue.
    """

    files_added      = Signal(list)
    remove_requested = Signal(object)   # UUID
    clear_requested  = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._job_rows: dict[UUID, int] = {}   # job_id → row index
        self._setup_ui()
        self.setAcceptDrops(True)

    # ── UI construction ──────────────────────────────────────────────────────

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Toolbar row
        btn_row = QHBoxLayout()
        self._btn_add = QPushButton("＋  Add Videos")
        self._btn_remove = QPushButton("Remove")
        self._btn_clear  = QPushButton("Clear All")
        self._btn_remove.setObjectName("danger")
        self._lbl_count  = QLabel("0 files")
        self._lbl_count.setObjectName("subheading")

        btn_row.addWidget(self._btn_add)
        btn_row.addWidget(self._btn_remove)
        btn_row.addWidget(self._btn_clear)
        btn_row.addStretch()
        btn_row.addWidget(self._lbl_count)

        # Table
        self._table = QTableWidget(0, len(_HEADERS))
        self._table.setHorizontalHeaderLabels(_HEADERS)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.setShowGrid(False)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.horizontalHeader().setSectionResizeMode(
            _COL_NAME, QHeaderView.ResizeMode.Stretch
        )
        self._table.setColumnWidth(_COL_STATUS,   32)
        self._table.setColumnWidth(_COL_SIZE,     72)
        self._table.setColumnWidth(_COL_LANG,     80)
        self._table.setColumnWidth(_COL_PROGRESS, 120)

        # Drop hint overlay label (shown when table is empty)
        self._drop_hint = QLabel(
            "🎬  Drag & drop video files here\nor click  ＋ Add Videos",
            alignment=Qt.AlignmentFlag.AlignCenter,
        )
        self._drop_hint.setObjectName("subheading")
        self._drop_hint.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        layout.addLayout(btn_row)
        layout.addWidget(self._table)
        layout.addWidget(self._drop_hint)
        self._sync_hint_visibility()

        # Connections
        self._btn_add.clicked.connect(self._on_add_clicked)
        self._btn_remove.clicked.connect(self._on_remove_clicked)
        self._btn_clear.clicked.connect(self._on_clear_clicked)

    # ── Public API ───────────────────────────────────────────────────────────

    def add_job(self, job: ProcessingJob) -> None:
        """Insert a new job row into the table."""
        row = self._table.rowCount()
        self._table.insertRow(row)
        self._job_rows[job.id] = row

        status_item = QTableWidgetItem(_STATUS_ICONS.get(job.status, ""))
        status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        name_item    = QTableWidgetItem(job.video_path.name)
        size_mb      = job.video_path.stat().st_size / 1_048_576 if job.video_path.exists() else 0
        size_item    = QTableWidgetItem(f"{size_mb:.1f} MB")
        lang_item    = QTableWidgetItem(job.detected_language or "auto")
        progress_bar = QProgressBar()
        progress_bar.setRange(0, 100)
        progress_bar.setValue(0)
        progress_bar.setTextVisible(False)

        self._table.setItem(row, _COL_STATUS,   status_item)
        self._table.setItem(row, _COL_NAME,     name_item)
        self._table.setItem(row, _COL_SIZE,     size_item)
        self._table.setItem(row, _COL_LANG,     lang_item)
        self._table.setCellWidget(row, _COL_PROGRESS, progress_bar)
        self._table.setRowHeight(row, 36)

        self._sync_hint_visibility()
        self._update_count()

    def update_job(self, job: ProcessingJob) -> None:
        """Refresh the row for *job* with latest status and progress."""
        row = self._job_rows.get(job.id)
        if row is None:
            return

        icon = _STATUS_ICONS.get(job.status, "")
        status_item = self._table.item(row, _COL_STATUS)
        if status_item:
            status_item.setText(icon)

        if job.detected_language:
            lang_item = self._table.item(row, _COL_LANG)
            if lang_item:
                lang_item.setText(job.detected_language)

        bar = self._table.cellWidget(row, _COL_PROGRESS)
        if isinstance(bar, QProgressBar):
            bar.setValue(int(job.progress.percent))

    def remove_job(self, job_id: UUID) -> None:
        """Remove the row for *job_id*."""
        row = self._job_rows.pop(job_id, None)
        if row is not None:
            self._table.removeRow(row)
            # Rebuild index after removal
            self._rebuild_index()
            self._sync_hint_visibility()
            self._update_count()

    def clear(self) -> None:
        """Remove all rows."""
        self._table.setRowCount(0)
        self._job_rows.clear()
        self._sync_hint_visibility()
        self._update_count()

    # ── Drag & Drop ──────────────────────────────────────────────────────────

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if Path(url.toLocalFile()).suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS
        ]
        if paths:
            log.info("Drag-dropped %d video(s)", len(paths))
            self.files_added.emit(paths)
        event.acceptProposedAction()

    # ── Slots ────────────────────────────────────────────────────────────────

    def _on_add_clicked(self) -> None:
        exts = " ".join(f"*.{e}" for e in ("mp4", "mov", "mkv", "avi", "webm"))
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select Video Files", "", f"Videos ({exts});;All Files (*)"
        )
        if paths:
            self.files_added.emit([Path(p) for p in paths])

    def _on_remove_clicked(self) -> None:
        rows = {idx.row() for idx in self._table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            job_id = self._row_to_job_id(row)
            if job_id is not None:
                self.remove_requested.emit(job_id)

    def _on_clear_clicked(self) -> None:
        self.clear_requested.emit()

    # ── Internal helpers ─────────────────────────────────────────────────────

    def _sync_hint_visibility(self) -> None:
        empty = self._table.rowCount() == 0
        self._drop_hint.setVisible(empty)
        self._table.setVisible(not empty)

    def _update_count(self) -> None:
        n = self._table.rowCount()
        self._lbl_count.setText(f"{n} file{'s' if n != 1 else ''}")

    def _rebuild_index(self) -> None:
        self._job_rows = {
            jid: row for jid, row in self._job_rows.items()
            if self._table.item(row, _COL_NAME) is not None
        }

    def _row_to_job_id(self, row: int) -> UUID | None:
        for jid, r in self._job_rows.items():
            if r == row:
                return jid
        return None
