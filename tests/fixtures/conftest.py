"""Shared pytest fixtures for the SRT Agent test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from srt_agent.config import Settings
from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.core.models.transcription import TranscriptionResult, TranscriptionSegment
from srt_agent.core.models.video import VideoFile


@pytest.fixture()
def tmp_video(tmp_path: Path) -> VideoFile:
    """A VideoFile pointing to a real (empty) .mp4 file in a temp dir."""
    p = tmp_path / "sample.mp4"
    p.write_bytes(b"\x00" * 1024)  # dummy bytes
    return VideoFile(path=p)


@pytest.fixture()
def sample_blocks() -> list[SubtitleBlock]:
    return [
        SubtitleBlock(index=1, start_ms=0, end_ms=2000, text="Hello, world."),
        SubtitleBlock(index=2, start_ms=2500, end_ms=5000, text="This is a subtitle."),
        SubtitleBlock(index=3, start_ms=5500, end_ms=8000, text="Testing one two three."),
    ]


@pytest.fixture()
def sample_track(sample_blocks: list[SubtitleBlock]) -> SubtitleTrack:
    return SubtitleTrack(blocks=sample_blocks, language="en", source_video="sample.mp4")


@pytest.fixture()
def sample_transcription() -> TranscriptionResult:
    return TranscriptionResult(
        segments=[
            TranscriptionSegment(start=0.0, end=2.0, text=" Hello, world.", confidence=0.95),
            TranscriptionSegment(start=2.5, end=5.0, text=" This is a subtitle.", confidence=0.92),
        ],
        language="en",
        language_probability=0.99,
        model_used="base",
        duration_seconds=5.0,
    )


@pytest.fixture()
def default_settings(tmp_path: Path) -> Settings:
    """Settings instance with all paths redirected to a temp dir."""
    s = Settings()
    # Override paths to use tmp_path
    s.paths.input_dir = tmp_path / "input"
    s.paths.output_dir = tmp_path / "output"
    s.paths.temp_dir = tmp_path / "temp"
    s.paths.logs_dir = tmp_path / "logs"
    s.paths.database_path = tmp_path / "test.db"
    return s
