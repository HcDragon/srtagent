"""Thread-pool job queue with Qt signals for GUI updates."""

from __future__ import annotations

from uuid import UUID

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from srt_agent.config import Settings
from srt_agent.core.business_logic.job_processor import JobProcessor
from srt_agent.core.models.job import ProcessingJob
from srt_agent.infrastructure.file_system.ffmpeg_service import FFmpegService
from srt_agent.infrastructure.logging import get_logger
from srt_agent.infrastructure.ollama_service import OllamaService
from srt_agent.infrastructure.whisper_service import WhisperService

log = get_logger(__name__)


class _JobSignals(QObject):
    updated   = Signal(object)
    completed = Signal(object)


class _JobRunnable(QRunnable):
    def __init__(self, job: ProcessingJob, processor: JobProcessor) -> None:
        super().__init__()
        self.signals = _JobSignals()
        self._job = job
        self._processor = processor

    def cancel(self) -> None:
        self._processor.cancel()

    @Slot()
    def run(self) -> None:
        try:
            self._processor.process(self._job)
        except Exception as exc:
            log.error("Unexpected error in job %s: %s", self._job.id.hex[:8], exc)
        finally:
            self.signals.completed.emit(self._job)


class JobQueue(QObject):
    """
    Submits ProcessingJobs to a QThreadPool and forwards signals to the GUI.

    Signals:
        job_updated(ProcessingJob):   emitted when a job changes state mid-run.
        job_completed(ProcessingJob): emitted when a job reaches a terminal state.
    """

    job_updated   = Signal(object)
    job_completed = Signal(object)

    def __init__(self, settings: Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(settings.processing.max_concurrent_jobs)
        self._active: dict[UUID, _JobRunnable] = {}

    def submit(self, job: ProcessingJob) -> None:
        processor = _build_processor(self._settings)
        runnable = _JobRunnable(job, processor)
        runnable.signals.updated.connect(self.job_updated)
        runnable.signals.completed.connect(self._on_completed)
        self._active[job.id] = runnable
        self._pool.start(runnable)
        log.info("Queued %s", job)

    def cancel(self, job_id: UUID) -> None:
        """Cancel a single job by id."""
        runnable = self._active.get(job_id)
        if runnable:
            runnable.cancel()

    def cancel_all(self) -> None:
        """Cancel all queued and running jobs."""
        self._pool.clear()                       # drop jobs not yet started
        for runnable in list(self._active.values()):
            runnable.cancel()                    # signal running jobs to stop

    def wait(self) -> None:
        self._pool.waitForDone()

    @Slot(object)
    def _on_completed(self, job: ProcessingJob) -> None:
        self._active.pop(job.id, None)
        self.job_completed.emit(job)


def _build_processor(settings: Settings) -> JobProcessor:
    ffmpeg  = FFmpegService()
    whisper = WhisperService(settings.transcription)
    ollama  = OllamaService(settings.ollama) if settings.ollama.enabled else None
    return JobProcessor(settings, ffmpeg, whisper, ollama)
