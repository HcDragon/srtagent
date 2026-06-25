"""SRT Agent main application window."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QMenuBar,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from srt_agent.config import Settings
from srt_agent.core.models.job import ProcessingJob
from srt_agent.enums import AppTheme
from srt_agent.infrastructure.logging import get_logger
from srt_agent.presentation.gui.dialogs.settings_dialog import SettingsDialog
from srt_agent.presentation.gui.job_queue import JobQueue
from srt_agent.presentation.gui.themes.theme_engine import ThemeEngine
from srt_agent.presentation.gui.widgets.log_viewer import LogViewerWidget
from srt_agent.presentation.gui.widgets.ollama_status import OllamaStatusWidget
from srt_agent.presentation.gui.widgets.progress_panel import ProcessingProgressPanel
from srt_agent.presentation.gui.widgets.subtitle_preview import SubtitlePreviewWidget
from srt_agent.presentation.gui.widgets.video_queue import VideoQueueWidget

log = get_logger(__name__)


class SRTAgentApp(QMainWindow):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self._settings = settings
        self._jobs: dict[UUID, ProcessingJob] = {}

        self._theme_engine = ThemeEngine(QApplication.instance())  # type: ignore[arg-type]
        self._theme_engine.apply(settings.app.theme)

        self._queue = JobQueue(settings, parent=self)
        self._queue.job_updated.connect(self._on_job_updated)
        self._queue.job_completed.connect(self._on_job_completed)

        self.setWindowTitle(f"{settings.app.name} v{settings.app.version}")
        self.resize(1280, 800)
        self._build_ui()
        log.info("SRT Agent GUI ready")

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self._build_menu()
        self._build_toolbar()
        self._build_central()
        self._build_statusbar()

    def _build_menu(self) -> None:
        mb = QMenuBar(self)

        file_menu = QMenu("&File", self)
        file_menu.addAction("&Add Videos…", self._on_add_videos)
        file_menu.addSeparator()
        file_menu.addAction("&Settings…", self._on_open_settings)
        file_menu.addSeparator()
        file_menu.addAction("&Quit", self.close)

        queue_menu = QMenu("&Queue", self)
        queue_menu.addAction("▶  Start All", self._on_start_all)
        queue_menu.addAction("⛔  Cancel All", self._on_cancel_all)
        queue_menu.addAction("🗑  Clear Queue", self._on_clear_queue)

        mb.addMenu(file_menu)
        mb.addMenu(queue_menu)
        self.setMenuBar(mb)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main", self)
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

        tb.addAction("＋  Add Videos", self._on_add_videos)
        tb.addAction("▶  Start", self._on_start_all)
        tb.addAction("⛔  Cancel", self._on_cancel_all)
        tb.addSeparator()
        tb.addAction("⚙  Settings", self._on_open_settings)
        tb.addWidget(self._spacer())

        self._ollama_status = OllamaStatusWidget(
            base_url=self._settings.ollama.base_url, parent=self
        )
        tb.addWidget(self._ollama_status)
        self.addToolBar(tb)

    def _build_central(self) -> None:
        # Left pane: queue + progress
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)

        self._queue_widget = VideoQueueWidget()
        self._progress_panel = ProcessingProgressPanel()
        self._progress_panel.setFixedHeight(120)

        left_layout.addWidget(self._queue_widget, stretch=3)
        left_layout.addWidget(self._progress_panel)

        # Right pane: preview + logs
        right = QTabWidget()
        self._preview = SubtitlePreviewWidget(
            theme=self._settings.app.theme, parent=self
        )
        self._log_viewer = LogViewerWidget()
        right.addTab(self._preview,    "📄  Preview")
        right.addTab(self._log_viewer, "📋  Logs")

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([480, 800])

        self.setCentralWidget(splitter)

        # Wire queue widget signals
        self._queue_widget.files_added.connect(self._on_files_added)
        self._queue_widget.remove_requested.connect(self._on_remove_job)
        self._queue_widget.clear_requested.connect(self._on_clear_queue)

    def _build_statusbar(self) -> None:
        sb = QStatusBar(self)
        self._status_label = sb.findChild(type(None))  # will use showMessage
        self.setStatusBar(sb)
        self.statusBar().showMessage("Ready")

    # ── Slots ─────────────────────────────────────────────────────────────────

    @Slot(list)
    def _on_files_added(self, paths: list[Path]) -> None:
        for path in paths:
            job = ProcessingJob(
                video_path=path,
                output_dir=self._settings.paths.output_dir,
                enable_enhancement=self._settings.ollama.enabled,
            )
            self._jobs[job.id] = job
            self._queue_widget.add_job(job)
        self.statusBar().showMessage(f"Added {len(paths)} file(s)")

    @Slot()
    def _on_add_videos(self) -> None:
        self._queue_widget._on_add_clicked()

    @Slot()
    def _on_start_all(self) -> None:
        pending = [j for j in self._jobs.values() if not j.is_terminal]
        if not pending:
            self.statusBar().showMessage("No pending jobs")
            return
        for job in pending:
            self._queue.submit(job)
        self.statusBar().showMessage(f"Processing {len(pending)} job(s)…")

    @Slot()
    def _on_cancel_all(self) -> None:
        self._queue.cancel_all()
        self.statusBar().showMessage("Cancelled pending jobs")

    @Slot(object)
    def _on_remove_job(self, job_id: UUID) -> None:
        self._jobs.pop(job_id, None)
        self._queue_widget.remove_job(job_id)

    @Slot()
    def _on_clear_queue(self) -> None:
        self._queue.cancel_all()
        self._jobs.clear()
        self._queue_widget.clear()
        self._progress_panel.reset()
        self.statusBar().showMessage("Queue cleared")

    @Slot(object)
    def _on_job_updated(self, job: ProcessingJob) -> None:
        self._queue_widget.update_job(job)
        self._progress_panel.update_job(job)

    @Slot(object)
    def _on_job_completed(self, job: ProcessingJob) -> None:
        self._queue_widget.update_job(job)
        self._progress_panel.update_job(job)
        if job.output_files:
            self._load_preview(job.output_files)
        status = "✅ Completed" if not job.is_terminal or job.output_files else "❌ Failed"
        self.statusBar().showMessage(f"{job.video_path.name} — {status}")
        log.info("Job done: %s", job)

    @Slot()
    def _on_open_settings(self) -> None:
        dlg = SettingsDialog(self._settings, parent=self)
        dlg.settings_saved.connect(self._on_settings_saved)
        dlg.exec()

    @Slot(object)
    def _on_settings_saved(self, settings: Settings) -> None:
        self._settings = settings
        self._theme_engine.apply(settings.app.theme)
        self._preview.apply_theme(settings.app.theme)
        settings.save_user_config()
        self.statusBar().showMessage("Settings saved")

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _load_preview(self, output_files: list[Path]) -> None:
        srt = next((p for p in output_files if p.suffix == ".srt"), None)
        if srt and srt.exists():
            from srt_agent.core.services.subtitle_parser import SubtitleParser
            try:
                track = SubtitleParser().parse_file(srt)
                self._preview.load_track(track)
            except Exception as exc:
                log.warning("Could not load preview: %s", exc)

    @staticmethod
    def _spacer() -> QWidget:
        w = QWidget()
        w.setSizePolicy(
            w.sizePolicy().horizontalPolicy(),  # type: ignore[arg-type]
            w.sizePolicy().verticalPolicy(),    # type: ignore[arg-type]
        )
        from PySide6.QtWidgets import QSizePolicy
        w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        return w

    def closeEvent(self, event: object) -> None:  # type: ignore[override]
        self._queue.cancel_all()
        self._queue.wait()
        super().closeEvent(event)  # type: ignore[arg-type]
