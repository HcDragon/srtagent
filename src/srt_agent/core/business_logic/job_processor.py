"""Orchestrates the full video-to-subtitle pipeline for a ProcessingJob."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING

from srt_agent.core.business_logic.subtitle_engine import SubtitleEngine
from srt_agent.core.models.job import CancelledError, ProcessingJob
from srt_agent.core.services.subtitle_serialiser import SubtitleSerialiser
from srt_agent.enums import JobStatus, SubtitleFormat
from srt_agent.exceptions import SRTAgentError
from srt_agent.infrastructure.file_system.ffmpeg_service import FFmpegService
from srt_agent.infrastructure.logging import get_logger
from srt_agent.infrastructure.whisper_service import WhisperService

if TYPE_CHECKING:
    from srt_agent.config import Settings
    from srt_agent.infrastructure.ollama_service import OllamaService

log = get_logger(__name__)


class JobProcessor:
    def __init__(
        self,
        settings: Settings,
        ffmpeg: FFmpegService,
        whisper: WhisperService,
        ollama: OllamaService | None = None,
    ) -> None:
        self._settings = settings
        self._ffmpeg = ffmpeg
        self._whisper = whisper
        self._engine = SubtitleEngine(settings.subtitle, ollama_service=ollama)
        self._serialiser = SubtitleSerialiser()
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Signal the running job to stop at the next checkpoint."""
        self._cancel_event.set()

    def _check_cancelled(self, job: ProcessingJob) -> None:
        if self._cancel_event.is_set():
            raise CancelledError()

    def process(self, job: ProcessingJob) -> ProcessingJob:
        self._cancel_event.clear()
        job.mark_started()
        audio_path = self._ffmpeg.audio_output_path(job.video_path, self._settings.paths.temp_dir)

        try:
            self._check_cancelled(job)
            job.progress.stage = JobStatus.EXTRACTING_AUDIO
            self._ffmpeg.extract_audio(job.video_path, audio_path)

            self._check_cancelled(job)
            job.progress.stage = JobStatus.TRANSCRIBING
            result = self._whisper.transcribe(audio_path)
            job.detected_language = result.language
            job.transcription_confidence = result.average_confidence

            self._check_cancelled(job)
            job.progress.stage = JobStatus.ENHANCING
            track = self._engine.build_track(
                result, source_video=job.video_path.name, enhance=job.enable_enhancement
            )

            self._check_cancelled(job)
            job.progress.stage = JobStatus.GENERATING_SUBTITLES
            formats = [SubtitleFormat(f) for f in self._settings.subtitle.formats]
            output_files = self._serialiser.write(
                track, job.output_dir, job.video_path.stem, formats,
                encoding=self._settings.subtitle.encoding,
            )
        except CancelledError:
            log.info("Job %s cancelled.", job.id.hex[:8])
            job.mark_cancelled()
            return job
        except SRTAgentError as exc:
            log.error("Job %s failed: %s", job.id.hex[:8], exc)
            job.mark_failed(exc.error_code.value, str(exc))
            return job
        finally:
            self._cleanup(audio_path)

        job.mark_completed(output_files)
        log.info("Completed %s → %d files", job, len(output_files))
        return job

    def _cleanup(self, audio_path: Path) -> None:
        if self._settings.processing.delete_temp_on_success and audio_path.exists():
            try:
                audio_path.unlink()
            except OSError as exc:
                log.warning("Could not remove temp audio: %s", exc)
