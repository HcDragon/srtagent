"""Unit tests for core domain models."""

from __future__ import annotations

from pathlib import Path

import pytest

from srt_agent.core.models.subtitle import (
    SubtitleBlock,
    SubtitleTrack,
    _ms_to_srt_ts,
    _ms_to_vtt_ts,
    _ms_to_ass_ts,
)
from srt_agent.core.models.transcription import TranscriptionResult, TranscriptionSegment
from srt_agent.core.models.video import VideoFile
from srt_agent.core.models.job import ProcessingJob
from srt_agent.enums import JobStatus


# ── Timestamp helpers ────────────────────────────────────────────────────────

class TestTimestampHelpers:
    def test_srt_zero(self) -> None:
        assert _ms_to_srt_ts(0) == "00:00:00,000"

    def test_srt_one_hour(self) -> None:
        assert _ms_to_srt_ts(3_661_000) == "01:01:01,000"

    def test_vtt_format(self) -> None:
        assert _ms_to_vtt_ts(1500) == "00:00:01.500"

    def test_ass_format(self) -> None:
        assert _ms_to_ass_ts(0) == "0:00:00.00"

    def test_srt_milliseconds(self) -> None:
        assert _ms_to_srt_ts(1234) == "00:00:01,234"


# ── SubtitleBlock ────────────────────────────────────────────────────────────

class TestSubtitleBlock:
    def test_basic_creation(self) -> None:
        b = SubtitleBlock(index=1, start_ms=0, end_ms=2000, text="Hello")
        assert b.duration_ms == 2000
        assert b.line_count == 1

    def test_end_before_start_raises(self) -> None:
        with pytest.raises(ValueError, match="end_ms"):
            SubtitleBlock(index=1, start_ms=5000, end_ms=1000, text="Bad")

    def test_srt_render(self) -> None:
        b = SubtitleBlock(index=1, start_ms=0, end_ms=1500, text="Hi")
        srt = b.as_srt()
        assert "00:00:00,000 --> 00:00:01,500" in srt
        assert "Hi" in srt

    def test_vtt_render(self) -> None:
        b = SubtitleBlock(index=1, start_ms=0, end_ms=1500, text="Hi")
        assert "00:00:00.000 --> 00:00:01.500" in b.as_vtt()

    def test_ass_newline_escape(self) -> None:
        b = SubtitleBlock(index=1, start_ms=0, end_ms=2000, text="Line1\nLine2")
        assert r"{\N}" in b.as_ass_event()

    def test_multiline_detection(self) -> None:
        b = SubtitleBlock(index=1, start_ms=0, end_ms=2000, text="A\nB")
        assert b.line_count == 2
        assert b.lines == ["A", "B"]

    def test_text_is_stripped(self) -> None:
        b = SubtitleBlock(index=1, start_ms=0, end_ms=1000, text="  spaces  ")
        assert b.text == "spaces"


# ── SubtitleTrack ────────────────────────────────────────────────────────────

class TestSubtitleTrack:
    def test_reindex(self, sample_track: SubtitleTrack) -> None:
        sample_track.blocks[0].index = 99
        sample_track.reindex()
        assert sample_track.blocks[0].index == 1

    def test_renumber_sorted(self) -> None:
        blocks = [
            SubtitleBlock(index=2, start_ms=3000, end_ms=4000, text="B"),
            SubtitleBlock(index=1, start_ms=0, end_ms=2000, text="A"),
        ]
        track = SubtitleTrack(blocks=blocks)
        track.renumber_sorted()
        assert track.blocks[0].text == "A"
        assert track.blocks[0].index == 1

    def test_total_duration(self, sample_track: SubtitleTrack) -> None:
        assert sample_track.total_duration_ms == 8000

    def test_len_and_iter(self, sample_track: SubtitleTrack) -> None:
        assert len(sample_track) == 3
        texts = [b.text for b in sample_track]
        assert "Hello, world." in texts


# ── VideoFile ────────────────────────────────────────────────────────────────

class TestVideoFile:
    def test_extension(self, tmp_video: VideoFile) -> None:
        assert tmp_video.extension == ".mp4"

    def test_is_supported(self, tmp_video: VideoFile) -> None:
        assert tmp_video.is_supported is True

    def test_unsupported_extension(self, tmp_path: Path) -> None:
        p = tmp_path / "file.xyz"
        p.write_bytes(b"x")
        v = VideoFile(path=p)
        assert v.is_supported is False

    def test_stem_auto_populated(self, tmp_video: VideoFile) -> None:
        assert tmp_video.stem == "sample"

    def test_size_bytes_auto_populated(self, tmp_video: VideoFile) -> None:
        assert tmp_video.size_bytes == 1024

    def test_size_mb(self, tmp_video: VideoFile) -> None:
        assert tmp_video.size_mb == round(1024 / (1024 * 1024), 2)


# ── ProcessingJob ────────────────────────────────────────────────────────────

class TestProcessingJob:
    def test_initial_status(self, tmp_path: Path) -> None:
        job = ProcessingJob(
            video_path=tmp_path / "v.mp4",
            output_dir=tmp_path / "out",
        )
        assert job.status == JobStatus.PENDING
        assert not job.is_terminal

    def test_mark_failed(self, tmp_path: Path) -> None:
        job = ProcessingJob(
            video_path=tmp_path / "v.mp4",
            output_dir=tmp_path / "out",
        )
        job.mark_failed("E001", "FFmpeg missing")
        assert job.status == JobStatus.FAILED
        assert job.is_terminal
        assert job.error_code == "E001"

    def test_mark_completed(self, tmp_path: Path) -> None:
        job = ProcessingJob(
            video_path=tmp_path / "v.mp4",
            output_dir=tmp_path / "out",
        )
        outputs = [tmp_path / "v.srt"]
        job.mark_completed(outputs)
        assert job.status == JobStatus.COMPLETED
        assert job.output_files == outputs


# ── TranscriptionResult ──────────────────────────────────────────────────────

class TestTranscriptionResult:
    def test_full_text(self, sample_transcription: TranscriptionResult) -> None:
        assert "Hello" in sample_transcription.full_text

    def test_average_confidence(self, sample_transcription: TranscriptionResult) -> None:
        avg = sample_transcription.average_confidence
        assert 0.9 < avg < 1.0

    def test_segment_count(self, sample_transcription: TranscriptionResult) -> None:
        assert sample_transcription.segment_count == 2

    def test_segment_ms(self) -> None:
        seg = TranscriptionSegment(start=1.5, end=3.0, text="Test")
        assert seg.start_ms == 1500
        assert seg.end_ms == 3000
        assert seg.duration_ms == 1500
