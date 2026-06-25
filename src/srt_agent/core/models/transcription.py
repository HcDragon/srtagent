"""Transcription result domain models."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TranscriptionSegment(BaseModel):
    """A single word or phrase segment returned by Faster-Whisper."""

    model_config = {"frozen": True}

    start: float = Field(ge=0.0, description="Start time in seconds")
    end: float = Field(ge=0.0, description="End time in seconds")
    text: str
    confidence: float = Field(default=0.0, description="avg_logprob from Whisper (typically ≤ 0)")
    words: list[dict[str, float | str]] = Field(
        default_factory=list,
        description="Per-word timestamps: [{'word': str, 'start': float, 'end': float, 'probability': float}]",
    )

    @property
    def start_ms(self) -> int:
        return int(self.start * 1000)

    @property
    def end_ms(self) -> int:
        return int(self.end * 1000)

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


class TranscriptionResult(BaseModel):
    """Complete transcription output for a single video/audio file."""

    model_config = {"frozen": False}

    segments: list[TranscriptionSegment] = Field(default_factory=list)
    language: str = ""
    language_probability: float = Field(default=0.0, ge=0.0, le=1.0)
    model_used: str = ""
    duration_seconds: float = 0.0
    processing_time_seconds: float = 0.0

    @property
    def full_text(self) -> str:
        """Concatenated text of all segments."""
        return " ".join(s.text.strip() for s in self.segments)

    @property
    def segment_count(self) -> int:
        return len(self.segments)

    @property
    def average_confidence(self) -> float:
        if not self.segments:
            return 0.0
        return sum(s.confidence for s in self.segments) / len(self.segments)
