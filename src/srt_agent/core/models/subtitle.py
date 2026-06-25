"""Subtitle domain models."""

from __future__ import annotations

from typing import Iterator

from pydantic import BaseModel, Field, field_validator, model_validator


class SubtitleBlock(BaseModel):
    """A single subtitle cue with index, timing, and text."""

    model_config = {"frozen": False}  # mutable — LLM enhancer writes in-place

    index: int = Field(ge=1, description="1-based subtitle index")
    start_ms: int = Field(ge=0, description="Start time in milliseconds")
    end_ms: int = Field(ge=0, description="End time in milliseconds")
    text: str = Field(description="Subtitle text (may contain \\n for line breaks)")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    speaker: str | None = None

    @field_validator("text", mode="before")
    @classmethod
    def _strip_text(cls, v: object) -> str:
        return str(v).strip()

    @model_validator(mode="after")
    def _validate_timing(self) -> "SubtitleBlock":
        if self.end_ms <= self.start_ms:
            raise ValueError(
                f"end_ms ({self.end_ms}) must be greater than start_ms ({self.start_ms})"
            )
        return self

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms

    @property
    def lines(self) -> list[str]:
        """Text split into individual lines."""
        return self.text.split("\n")

    @property
    def line_count(self) -> int:
        return len(self.lines)

    def as_srt(self) -> str:
        """Render this block as an SRT cue string."""
        return (
            f"{self.index}\n"
            f"{_ms_to_srt_ts(self.start_ms)} --> {_ms_to_srt_ts(self.end_ms)}\n"
            f"{self.text}\n"
        )

    def as_vtt(self) -> str:
        """Render this block as a WebVTT cue string."""
        return (
            f"{self.index}\n"
            f"{_ms_to_vtt_ts(self.start_ms)} --> {_ms_to_vtt_ts(self.end_ms)}\n"
            f"{self.text}\n"
        )

    def as_ass_event(self) -> str:
        """Render this block as an ASS Dialogue line."""
        text = self.text.replace("\n", r"{\N}")
        return (
            f"Dialogue: 0,{_ms_to_ass_ts(self.start_ms)},"
            f"{_ms_to_ass_ts(self.end_ms)},Default,,0,0,0,,{text}"
        )

    def __repr__(self) -> str:
        return (
            f"SubtitleBlock(index={self.index}, "
            f"start={self.start_ms}ms, end={self.end_ms}ms, "
            f"text={self.text[:30]!r})"
        )


class SubtitleTrack(BaseModel):
    """An ordered collection of subtitle blocks representing one track."""

    model_config = {"frozen": False}

    blocks: list[SubtitleBlock] = Field(default_factory=list)
    language: str = ""
    source_video: str = ""

    def __len__(self) -> int:
        return len(self.blocks)

    def __iter__(self) -> Iterator[SubtitleBlock]:
        return iter(self.blocks)

    def __getitem__(self, idx: int) -> SubtitleBlock:
        return self.blocks[idx]

    def reindex(self) -> None:
        """Reassign sequential 1-based indices after modifications."""
        for i, block in enumerate(self.blocks, start=1):
            block.index = i

    def renumber_sorted(self) -> None:
        """Sort by start time and reindex."""
        self.blocks.sort(key=lambda b: b.start_ms)
        self.reindex()

    @property
    def total_duration_ms(self) -> int:
        return self.blocks[-1].end_ms if self.blocks else 0


# ── Timestamp helpers ────────────────────────────────────────────────────────

def _ms_to_srt_ts(ms: int) -> str:
    """Convert milliseconds to SRT timestamp: HH:MM:SS,mmm"""
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms_ = divmod(rem, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms_:03d}"


def _ms_to_vtt_ts(ms: int) -> str:
    """Convert milliseconds to WebVTT timestamp: HH:MM:SS.mmm"""
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms_ = divmod(rem, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms_:03d}"


def _ms_to_ass_ts(ms: int) -> str:
    """Convert milliseconds to ASS timestamp: H:MM:SS.cc (centiseconds)"""
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, cs = divmod(rem, 10)  # centiseconds
    cs = cs // 10
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
