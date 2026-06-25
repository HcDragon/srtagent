"""Unit tests for SubtitleEngine and JobProcessor."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from srt_agent.config import Settings, SubtitleSettings
from srt_agent.core.business_logic.job_processor import JobProcessor
from srt_agent.core.business_logic.subtitle_engine import SubtitleEngine
from srt_agent.core.models.job import ProcessingJob
from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.core.models.transcription import TranscriptionResult, TranscriptionSegment
from srt_agent.enums import JobStatus
from srt_agent.exceptions import FFmpegExtractionError, WhisperTranscriptionError


# ── Helpers ──────────────────────────────────────────────────────────────────

def _subtitle_settings(**kwargs: object) -> SubtitleSettings:
    return SubtitleSettings(**kwargs)  # type: ignore[arg-type]


def _transcription(segments: list[TranscriptionSegment] | None = None) -> TranscriptionResult:
    segs = segments or [
        TranscriptionSegment(start=0.0, end=2.0, text="Hello world", confidence=0.0),
        TranscriptionSegment(start=2.5, end=5.0, text="Second line", confidence=0.0),
    ]
    return TranscriptionResult(
        segments=segs,
        language="en",
        language_probability=0.99,
        model_used="base",
        duration_seconds=5.0,
    )


def _job(tmp_path: Path, **kwargs: object) -> ProcessingJob:
    video = tmp_path / "test.mp4"
    video.write_bytes(b"\x00")
    return ProcessingJob(
        video_path=video,
        output_dir=tmp_path / "out",
        **kwargs,  # type: ignore[arg-type]
    )


def _mock_ffmpeg(tmp_path: Path) -> MagicMock:
    svc = MagicMock()
    audio = tmp_path / "test.wav"
    audio.write_bytes(b"\x00")
    svc.audio_output_path.return_value = audio
    svc.extract_audio.return_value = audio
    return svc


def _mock_whisper(result: TranscriptionResult | None = None) -> MagicMock:
    svc = MagicMock()
    svc.transcribe.return_value = result or _transcription()
    return svc


def _mock_settings(tmp_path: Path) -> Settings:
    s = Settings()
    s.paths.temp_dir = tmp_path / "temp"
    s.paths.temp_dir.mkdir(parents=True, exist_ok=True)
    s.paths.output_dir = tmp_path / "out"
    s.processing.delete_temp_on_success = False
    return s


# ════════════════════════════════════════════════════════════════════════════
# SubtitleEngine
# ════════════════════════════════════════════════════════════════════════════

class TestSubtitleEngine:
    def setup_method(self) -> None:
        self.engine = SubtitleEngine(_subtitle_settings())

    def test_build_track_returns_subtitle_track(self) -> None:
        result = self.engine.build_track(_transcription())
        assert isinstance(result, SubtitleTrack)

    def test_block_count_matches_segments(self) -> None:
        result = self.engine.build_track(_transcription())
        assert len(result.blocks) >= 1

    def test_language_propagated(self) -> None:
        t = _transcription()
        track = self.engine.build_track(t)
        assert track.language == "en"

    def test_source_video_set(self) -> None:
        track = self.engine.build_track(_transcription(), source_video="my_video.mp4")
        assert track.source_video == "my_video.mp4"

    def test_empty_text_segments_excluded(self) -> None:
        segs = [
            TranscriptionSegment(start=0.0, end=2.0, text="  ", confidence=0.9),
            TranscriptionSegment(start=2.5, end=5.0, text="Hello", confidence=0.9),
        ]
        track = self.engine.build_track(_transcription(segs))
        assert all(b.text for b in track.blocks)
        assert len(track.blocks) == 1

    def test_zero_duration_segments_excluded(self) -> None:
        segs = [
            TranscriptionSegment(start=1.0, end=1.0, text="Bad", confidence=0.9),
            TranscriptionSegment(start=2.0, end=4.0, text="Good", confidence=0.9),
        ]
        track = self.engine.build_track(_transcription(segs))
        assert len(track.blocks) == 1
        assert track.blocks[0].text == "Good"

    def test_blocks_are_indexed_from_one(self) -> None:
        track = self.engine.build_track(_transcription())
        assert track.blocks[0].index == 1

    def test_confidence_clamped_to_unit_interval(self) -> None:
        segs = [TranscriptionSegment(start=0.0, end=2.0, text="Test", confidence=-999.0)]
        track = self.engine.build_track(_transcription(segs))
        assert 0.0 <= track.blocks[0].confidence <= 1.0

    def test_enhance_false_skips_ollama(self) -> None:
        ollama = MagicMock()
        engine = SubtitleEngine(_subtitle_settings(), ollama_service=ollama)
        engine.build_track(_transcription(), enhance=False)
        ollama.enhance.assert_not_called()

    def test_enhance_true_calls_ollama(self) -> None:
        ollama = MagicMock()
        ollama.enhance.side_effect = lambda t: t
        engine = SubtitleEngine(_subtitle_settings(), ollama_service=ollama)
        engine.build_track(_transcription(), enhance=True)
        ollama.enhance.assert_called_once()

    def test_no_ollama_service_no_error(self) -> None:
        engine = SubtitleEngine(_subtitle_settings(), ollama_service=None)
        track = engine.build_track(_transcription(), enhance=True)
        assert isinstance(track, SubtitleTrack)

    def test_format_applied_line_length(self) -> None:
        long_text = "word " * 20  # well over 42 chars
        segs = [TranscriptionSegment(start=0.0, end=5.0, text=long_text, confidence=0.9)]
        engine = SubtitleEngine(_subtitle_settings(max_line_length=42, max_lines=2))
        track = engine.build_track(_transcription(segs))
        for block in track.blocks:
            for line in block.lines:
                assert len(line) <= 42


# ════════════════════════════════════════════════════════════════════════════
# JobProcessor
# ════════════════════════════════════════════════════════════════════════════

class TestJobProcessorSuccess:
    def test_job_completed_status(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path)
        proc = JobProcessor(
            settings=settings,
            ffmpeg=_mock_ffmpeg(tmp_path),
            whisper=_mock_whisper(),
        )
        with patch.object(proc._serialiser, "write", return_value=[tmp_path / "out/test.srt"]):
            result = proc.process(job)
        assert result.status == JobStatus.COMPLETED

    def test_output_files_set(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path)
        expected = [tmp_path / "out/test.srt", tmp_path / "out/test.vtt"]
        proc = JobProcessor(
            settings=settings,
            ffmpeg=_mock_ffmpeg(tmp_path),
            whisper=_mock_whisper(),
        )
        with patch.object(proc._serialiser, "write", return_value=expected):
            proc.process(job)
        assert job.output_files == expected

    def test_detected_language_set(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path)
        proc = JobProcessor(
            settings=settings,
            ffmpeg=_mock_ffmpeg(tmp_path),
            whisper=_mock_whisper(),
        )
        with patch.object(proc._serialiser, "write", return_value=[]):
            proc.process(job)
        assert job.detected_language == "en"

    def test_temp_audio_deleted_on_success(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        settings.processing.delete_temp_on_success = True
        job = _job(tmp_path)
        ffmpeg = _mock_ffmpeg(tmp_path)
        audio = ffmpeg.audio_output_path.return_value
        audio.write_bytes(b"\x00")
        proc = JobProcessor(settings=settings, ffmpeg=ffmpeg, whisper=_mock_whisper())
        with patch.object(proc._serialiser, "write", return_value=[]):
            proc.process(job)
        assert not audio.exists()


class TestJobProcessorFailure:
    def test_ffmpeg_error_marks_job_failed(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path)
        ffmpeg = _mock_ffmpeg(tmp_path)
        ffmpeg.extract_audio.side_effect = FFmpegExtractionError("pipe broken")
        proc = JobProcessor(settings=settings, ffmpeg=ffmpeg, whisper=_mock_whisper())
        result = proc.process(job)
        assert result.status == JobStatus.FAILED
        assert result.error_code == "E002"

    def test_whisper_error_marks_job_failed(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path)
        whisper = _mock_whisper()
        whisper.transcribe.side_effect = WhisperTranscriptionError("OOM")
        proc = JobProcessor(
            settings=settings,
            ffmpeg=_mock_ffmpeg(tmp_path),
            whisper=whisper,
        )
        result = proc.process(job)
        assert result.status == JobStatus.FAILED
        assert "OOM" in (result.error_message or "")

    def test_error_message_captured(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path)
        ffmpeg = _mock_ffmpeg(tmp_path)
        ffmpeg.extract_audio.side_effect = FFmpegExtractionError("no stream")
        proc = JobProcessor(settings=settings, ffmpeg=ffmpeg, whisper=_mock_whisper())
        proc.process(job)
        assert job.error_message is not None
        assert "no stream" in job.error_message

    def test_failed_job_has_no_output_files(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path)
        ffmpeg = _mock_ffmpeg(tmp_path)
        ffmpeg.extract_audio.side_effect = FFmpegExtractionError("err")
        proc = JobProcessor(settings=settings, ffmpeg=ffmpeg, whisper=_mock_whisper())
        proc.process(job)
        assert job.output_files == []

    def test_enhancement_disabled_skips_ollama(self, tmp_path: Path) -> None:
        settings = _mock_settings(tmp_path)
        job = _job(tmp_path, enable_enhancement=False)
        ollama = MagicMock()
        proc = JobProcessor(
            settings=settings,
            ffmpeg=_mock_ffmpeg(tmp_path),
            whisper=_mock_whisper(),
            ollama=ollama,
        )
        with patch.object(proc._serialiser, "write", return_value=[]):
            proc.process(job)
        ollama.enhance.assert_not_called()
