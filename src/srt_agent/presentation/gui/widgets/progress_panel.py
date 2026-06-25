"""
Processing progress panel.

Shows per-job stage indicators and an overall progress bar.
Updated by the main window when job state changes.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from srt_agent.core.models.job import ProcessingJob
from srt_agent.enums import JobStatus

_STAGE_ORDER = [
    JobStatus.QUEUED,
    JobStatus.EXTRACTING_AUDIO,
    JobStatus.TRANSCRIBING,
    JobStatus.ENHANCING,
    JobStatus.TRANSLATING,
    JobStatus.GENERATING_SUBTITLES,
    JobStatus.COMPLETED,
]

_STAGE_LABELS: dict[JobStatus, str] = {
    JobStatus.QUEUED:               "Queued",
    JobStatus.EXTRACTING_AUDIO:     "Audio",
    JobStatus.TRANSCRIBING:         "Transcribe",
    JobStatus.ENHANCING:            "Enhance",
    JobStatus.TRANSLATING:          "Translate",
    JobStatus.GENERATING_SUBTITLES: "Subtitles",
    JobStatus.COMPLETED:            "Done",
}

_STAGE_ICONS: dict[JobStatus, str] = {
    JobStatus.QUEUED:               "▶",
    JobStatus.EXTRACTING_AUDIO:     "🎵",
    JobStatus.TRANSCRIBING:         "🎙",
    JobStatus.ENHANCING:            "✨",
    JobStatus.TRANSLATING:          "🌐",
    JobStatus.GENERATING_SUBTITLES: "📝",
    JobStatus.COMPLETED:            "✅",
}


class _StageIndicator(QWidget):
    """Single stage pill — icon + label + active/done styling."""

    def __init__(self, status: JobStatus, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._status = status
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._icon  = QLabel(_STAGE_ICONS.get(status, "·"))
        self._label = QLabel(_STAGE_LABELS.get(status, ""))
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setObjectName("subheading")

        layout.addWidget(self._icon)
        layout.addWidget(self._label)
        self.set_state("idle")

    def set_state(self, state: str) -> None:
        """state: 'idle' | 'active' | 'done' | 'error'"""
        colour_map = {
            "idle":   "color: #585b70;",
            "active": "color: #7c6af7; font-weight: bold;",
            "done":   "color: #a6e3a1;",
            "error":  "color: #f38ba8;",
        }
        style = colour_map.get(state, "")
        self._icon.setStyleSheet(style)
        self._label.setStyleSheet(style)


class ProcessingProgressPanel(QWidget):
    """
    Shows a stage pipeline + overall progress bar for the active job.

    Call :meth:`update_job` whenever a :class:`ProcessingJob` changes.
    Call :meth:`reset` to clear the panel.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._indicators: dict[JobStatus, _StageIndicator] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Job name
        self._lbl_name = QLabel("No active job")
        self._lbl_name.setObjectName("heading")

        # Stage pipeline
        stage_row = QHBoxLayout()
        stage_row.setSpacing(2)
        for i, stage in enumerate(_STAGE_ORDER):
            ind = _StageIndicator(stage)
            self._indicators[stage] = ind
            stage_row.addWidget(ind)
            if i < len(_STAGE_ORDER) - 1:
                arrow = QLabel("›")
                arrow.setObjectName("subheading")
                arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
                stage_row.addWidget(arrow)

        # Overall progress bar
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setFixedHeight(6)
        self._progress_bar.setTextVisible(False)

        # Status message
        self._lbl_status = QLabel("")
        self._lbl_status.setObjectName("subheading")

        layout.addWidget(self._lbl_name)
        layout.addLayout(stage_row)
        layout.addWidget(self._progress_bar)
        layout.addWidget(self._lbl_status)

    # ── Public API ───────────────────────────────────────────────────────────

    def update_job(self, job: ProcessingJob) -> None:
        """Refresh the panel to reflect the current state of *job*."""
        self._lbl_name.setText(job.video_path.name)
        self._progress_bar.setValue(int(job.progress.percent))
        self._lbl_status.setText(job.progress.message)

        current_idx = next(
            (i for i, s in enumerate(_STAGE_ORDER) if s == job.status), -1
        )

        for i, stage in enumerate(_STAGE_ORDER):
            ind = self._indicators[stage]
            if job.status == JobStatus.FAILED:
                ind.set_state("error" if i == current_idx else "idle")
            elif i < current_idx:
                ind.set_state("done")
            elif i == current_idx:
                ind.set_state("active")
            else:
                ind.set_state("idle")

        if job.status == JobStatus.COMPLETED:
            for ind in self._indicators.values():
                ind.set_state("done")

    def reset(self) -> None:
        """Clear the panel back to its initial state."""
        self._lbl_name.setText("No active job")
        self._lbl_status.setText("")
        self._progress_bar.setValue(0)
        for ind in self._indicators.values():
            ind.set_state("idle")
