"""Unit tests for FFmpegService — all subprocess calls are mocked."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from srt_agent.exceptions import (
    FFmpegExtractionError,
    FFmpegNotFoundError,
    InsufficientDiskSpaceError,
    VideoCorruptedError,
    VideoNotFoundError,
)
from srt_agent.infrastructure.file_system.ffmpeg_service import (
    FFmpegService,
    VideoProbeResult,
)

# ── Helpers ──────────────────────────────────────────────────────────────────

PROBE_PAYLOAD = {
    "format": {"duration": "120.5", "size": "52428800"},
    "streams": [
        {
            "codec_type": "video",
            "codec_name": "h264",
            "width": 1920,
            "height": 1080,
        },
        {
            "codec_type": "audio",
            "codec_name": "aac",
            "sample_rate": "44100",
            "channels": 2,
        },
    ],
}


def _make_service(ffmpeg: str = "/usr/bin/ffmpeg", ffprobe: str = "/usr/bin/ffprobe") -> FFmpegService:
    """Build an FFmpegService bypassing binary detection."""
    svc = FFmpegService.__new__(FFmpegService)
    svc._ffmpeg = ffmpeg
    svc._ffprobe = ffprobe
    return svc


def _completed(stdout: str = "", returncode: int = 0) -> subprocess.CompletedProcess[str]:
    r = MagicMock(spec=subprocess.CompletedProcess)
    r.stdout = stdout
    r.stderr = ""
    r.returncode = returncode
    return r


# ── FFmpegService construction ───────────────────────────────────────────────

class TestFFmpegServiceInit:
    def test_raises_when_ffmpeg_missing(self) -> None:
        with patch("shutil.which", return_value=None):
            with pytest.raises(FFmpegNotFoundError):
                FFmpegService()

    def test_accepts_explicit_paths(self) -> None:
        svc = _make_service()
        assert svc._ffmpeg == "/usr/bin/ffmpeg"
        assert svc._ffprobe == "/usr/bin/ffprobe"

    def test_is_available_true(self) -> None:
        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            assert FFmpegService.is_available() is True

    def test_is_available_false(self) -> None:
        with patch("shutil.which", return_value=None):
            assert FFmpegService.is_available() is False


# ── probe() ──────────────────────────────────────────────────────────────────

class TestProbe:
    def test_probe_returns_result(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        svc = _make_service()
        with patch.object(svc, "_run", return_value=_completed(json.dumps(PROBE_PAYLOAD))):
            result = svc.probe(video)
        assert isinstance(result, VideoProbeResult)
        assert result.duration_seconds == pytest.approx(120.5)
        assert result.width == 1920
        assert result.height == 1080
        assert result.video_codec == "h264"
        assert result.audio_codec == "aac"
        assert result.has_audio is True
        assert result.has_video is True

    def test_probe_missing_file_raises(self, tmp_path: Path) -> None:
        svc = _make_service()
        with pytest.raises(VideoNotFoundError):
            svc.probe(tmp_path / "missing.mp4")

    def test_probe_corrupt_json_raises(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        svc = _make_service()
        with patch.object(svc, "_run", return_value=_completed("not json")):
            with pytest.raises(VideoCorruptedError):
                svc.probe(video)

    def test_probe_no_audio_stream(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        payload = {"format": {"duration": "10"}, "streams": []}
        svc = _make_service()
        with patch.object(svc, "_run", return_value=_completed(json.dumps(payload))):
            result = svc.probe(video)
        assert result.has_audio is False
        assert result.has_video is False
        assert result.duration_seconds == pytest.approx(10.0)

    def test_probe_missing_duration(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        payload = {"format": {}, "streams": []}
        svc = _make_service()
        with patch.object(svc, "_run", return_value=_completed(json.dumps(payload))):
            result = svc.probe(video)
        assert result.duration_seconds == 0.0


# ── extract_audio() ───────────────────────────────────────────────────────────

class TestExtractAudio:
    def test_extract_creates_output(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        out = tmp_path / "v.wav"

        svc = _make_service()

        def _fake_run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
            out.write_bytes(b"\x00" * 1024)  # simulate ffmpeg creating the file
            return _completed()

        with patch.object(svc, "_run", side_effect=_fake_run):
            with patch.object(FFmpegService, "_check_disk_space"):
                result = svc.extract_audio(video, out)

        assert result == out
        assert out.exists()

    def test_extract_missing_video_raises(self, tmp_path: Path) -> None:
        svc = _make_service()
        with pytest.raises(VideoNotFoundError):
            svc.extract_audio(tmp_path / "missing.mp4", tmp_path / "out.wav")

    def test_extract_ffmpeg_error_raises(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        svc = _make_service()

        with patch.object(
            svc, "_run",
            side_effect=FFmpegExtractionError("Invalid data found"),
        ):
            with patch.object(FFmpegService, "_check_disk_space"):
                with pytest.raises(FFmpegExtractionError):
                    svc.extract_audio(video, tmp_path / "out.wav")

    def test_extract_insufficient_disk_raises(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        svc = _make_service()

        with patch(
            "srt_agent.infrastructure.file_system.ffmpeg_service.shutil.disk_usage",
            return_value=MagicMock(free=1024),  # 1 KB free
        ):
            with pytest.raises(InsufficientDiskSpaceError):
                svc.extract_audio(video, tmp_path / "out.wav")

    def test_audio_output_path(self, tmp_path: Path) -> None:
        svc = _make_service()
        result = svc.audio_output_path(Path("/videos/my_film.mp4"), tmp_path)
        assert result == tmp_path / "my_film.wav"


# ── _run() error handling ─────────────────────────────────────────────────────

class TestRunMethod:
    def test_timeout_raises_extraction_error(self) -> None:
        svc = _make_service()
        with patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="ffmpeg", timeout=5),
        ):
            with pytest.raises(FFmpegExtractionError, match="timed out"):
                svc._run(["ffmpeg", "-i", "x"], timeout=5)

    def test_binary_not_found_raises(self) -> None:
        svc = _make_service()
        with patch("subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(FFmpegNotFoundError):
                svc._run(["ffmpeg", "-i", "x"], timeout=5)

    def test_nonzero_exit_raises_extraction_error(self) -> None:
        svc = _make_service()
        result = _completed(returncode=1)
        result.stderr = "some error\nfinal error line"
        with patch("subprocess.run", return_value=result):
            with pytest.raises(FFmpegExtractionError):
                svc._run(["ffmpeg", "-i", "x"], timeout=5)
