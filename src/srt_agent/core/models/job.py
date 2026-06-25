"""Processing job domain models."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from srt_agent.enums import JobStatus
from srt_agent.exceptions import SRTAgentError
from srt_agent.enums import ErrorCode


class CancelledError(SRTAgentError):
    def __init__(self) -> None:
        super().__init__("Job was cancelled.", ErrorCode.UNKNOWN_ERROR)


class JobProgress(BaseModel):
    """Snapshot of a job's current progress."""

    model_config = {"frozen": False}

    stage: JobStatus = JobStatus.PENDING
    percent: float = Field(default=0.0, ge=0.0, le=100.0)
    message: str = ""
    elapsed_seconds: float = 0.0
    estimated_remaining_seconds: float | None = None


class ProcessingJob(BaseModel):
    """Represents one video-to-subtitle processing job."""

    model_config = {"frozen": False}

    id: UUID = Field(default_factory=uuid4)
    video_path: Path
    output_dir: Path
    status: JobStatus = JobStatus.PENDING
    progress: JobProgress = Field(default_factory=JobProgress)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: datetime | None = None
    completed_at: datetime | None = None

    error_code: str | None = None
    error_message: str | None = None
    retry_count: int = Field(default=0, ge=0)

    output_files: list[Path] = Field(default_factory=list)
    detected_language: str | None = None
    transcription_confidence: float | None = None

    # Options for this specific job (override global settings)
    whisper_model: str | None = None
    target_language: str | None = None
    enable_enhancement: bool = True
    enable_translation: bool = False

    @property
    def is_terminal(self) -> bool:
        """True if the job has reached a final state."""
        return self.status in (
            JobStatus.COMPLETED,
            JobStatus.FAILED,
            JobStatus.CANCELLED,
            JobStatus.SKIPPED,
        )

    @property
    def duration_seconds(self) -> float | None:
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None

    def mark_started(self) -> None:
        self.status = JobStatus.QUEUED
        self.started_at = datetime.now(timezone.utc)

    def mark_cancelled(self) -> None:
        self.status = JobStatus.CANCELLED
        self.completed_at = datetime.now(timezone.utc)

    def mark_failed(self, error_code: str, message: str) -> None:
        self.status = JobStatus.FAILED
        self.error_code = error_code
        self.error_message = message
        self.completed_at = datetime.now(timezone.utc)

    def mark_completed(self, output_files: list[Path]) -> None:
        self.status = JobStatus.COMPLETED
        self.output_files = output_files
        self.completed_at = datetime.now(timezone.utc)

    def __str__(self) -> str:
        return f"Job({self.id.hex[:8]}, {self.video_path.name}, {self.status.value})"
