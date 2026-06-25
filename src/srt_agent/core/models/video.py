"""VideoFile domain model."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from srt_agent.constants import SUPPORTED_VIDEO_EXTENSIONS


class VideoFile(BaseModel):
    """Represents a video file submitted for subtitle generation."""

    model_config = {"frozen": True}

    path: Path
    """Absolute path to the video file."""

    stem: str = Field(default="")
    """Filename without extension, populated automatically."""

    size_bytes: int = Field(default=0, ge=0)
    """File size in bytes."""

    duration_seconds: float | None = None
    """Duration detected by FFmpeg (populated during processing)."""

    detected_language: str | None = None
    """BCP-47 language code detected by Whisper."""

    added_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    """Timestamp when this file was added to the queue."""

    @field_validator("path", mode="before")
    @classmethod
    def _resolve_path(cls, v: object) -> Path:
        return Path(str(v)).resolve()

    @field_validator("stem", mode="before")
    @classmethod
    def _default_stem(cls, v: object) -> str:
        return str(v) if v else ""

    def model_post_init(self, __context: object) -> None:
        # Pydantic frozen models forbid direct assignment, use object.__setattr__
        if not self.stem and self.path:
            object.__setattr__(self, "stem", self.path.stem)
        if self.size_bytes == 0 and self.path.exists():
            object.__setattr__(self, "size_bytes", self.path.stat().st_size)

    @property
    def extension(self) -> str:
        """Lowercase file extension including the dot, e.g. '.mp4'."""
        return self.path.suffix.lower()

    @property
    def is_supported(self) -> bool:
        """True if the video extension is in the supported set."""
        return self.extension in SUPPORTED_VIDEO_EXTENSIONS

    @property
    def size_mb(self) -> float:
        """File size in megabytes."""
        return round(self.size_bytes / (1024 * 1024), 2)

    def __str__(self) -> str:
        return f"VideoFile({self.path.name})"
