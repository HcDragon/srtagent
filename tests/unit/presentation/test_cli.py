"""Unit tests for the CLI commands."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from srt_agent.presentation.cli.app import cli, _parse_whisper_model, _build_processor

runner = CliRunner()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _invoke(*args: str) -> object:
    return runner.invoke(cli, list(args))


def _completed_job(tmp_path: Path) -> MagicMock:
    job = MagicMock()
    job.output_files = [tmp_path / "v.srt"]
    job.error_message = None
    job.is_terminal = True
    return job


def _failed_job() -> MagicMock:
    job = MagicMock()
    job.output_files = []
    job.error_message = "FFmpeg missing"
    return job


# ── version ───────────────────────────────────────────────────────────────────

class TestVersion:
    def test_prints_version(self) -> None:
        result = _invoke("version")
        assert result.exit_code == 0
        assert "1.0.0" in result.output


# ── doctor ────────────────────────────────────────────────────────────────────

class TestDoctor:
    def test_runs_checks(self) -> None:
        result = _invoke("doctor", "--no-network")
        assert result.exit_code in (0, 1)  # may fail if ffmpeg absent in CI
        assert "System Health" in result.output

    def test_no_network_flag(self) -> None:
        result = _invoke("doctor", "--no-network")
        # Ollama check is skipped — no network errors expected
        assert "Ollama" not in result.output or result.exit_code == 0


# ── config ────────────────────────────────────────────────────────────────────

class TestConfig:
    def test_show(self) -> None:
        result = _invoke("config", "--show")
        assert result.exit_code == 0
        assert "transcription" in result.output

    def test_no_option_prints_hint(self) -> None:
        result = _invoke("config")
        assert result.exit_code == 0
        assert "--show" in result.output

    def test_save(self, tmp_path: Path) -> None:
        fake_path = tmp_path / "settings.toml"
        with patch("srt_agent.config.Settings.save_user_config", return_value=fake_path):
            result = _invoke("config", "--save")
        assert result.exit_code == 0
        assert "saved" in result.output.lower()


# ── models ────────────────────────────────────────────────────────────────────

class TestModels:
    def test_lists_all_models(self) -> None:
        result = _invoke("models")
        assert result.exit_code == 0
        for name in ("tiny", "base", "small", "medium", "large-v3"):
            assert name in result.output

    def test_marks_active_model(self) -> None:
        result = _invoke("models")
        assert "✓" in result.output


# ── status ────────────────────────────────────────────────────────────────────

class TestStatus:
    def test_shows_config(self) -> None:
        import httpx
        with patch("httpx.get", side_effect=httpx.RequestError("offline")):
            result = _invoke("status")
        assert result.exit_code == 0
        assert "Whisper model" in result.output
        assert "no" in result.output   # Ollama offline

    def test_ollama_online(self) -> None:
        resp = MagicMock()
        resp.status_code = 200
        with patch("httpx.get", return_value=resp):
            result = _invoke("status")
        assert "yes" in result.output


# ── process ───────────────────────────────────────────────────────────────────

class TestProcess:
    def test_missing_file_exits_1(self, tmp_path: Path) -> None:
        result = _invoke("process", str(tmp_path / "missing.mp4"))
        assert result.exit_code == 1

    def test_success_prints_output_files(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        processor = MagicMock()
        processor.process.side_effect = lambda job: job.output_files.__setitem__(
            slice(None), [tmp_path / "v.srt"]
        )

        job_mock = MagicMock()
        job_mock.output_files = [tmp_path / "v.srt"]
        job_mock.error_message = None

        with patch("srt_agent.presentation.cli.app._build_processor", return_value=processor):
            with patch("srt_agent.core.models.job.ProcessingJob") as mock_job_cls:
                mock_job_cls.return_value = job_mock
                result = _invoke("process", str(video))
        assert result.exit_code == 0

    def test_failure_exits_1(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        processor = MagicMock()
        job_mock = MagicMock()
        job_mock.output_files = []
        job_mock.error_message = "extraction failed"
        processor.process.return_value = job_mock

        with patch("srt_agent.presentation.cli.app._build_processor", return_value=processor):
            with patch("srt_agent.core.models.job.ProcessingJob", return_value=job_mock):
                result = _invoke("process", str(video))
        assert result.exit_code == 1

    def test_invalid_model_exits_1(self, tmp_path: Path) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        result = _invoke("process", str(video), "--model", "nonexistent-model")
        assert result.exit_code == 1


# ── batch ─────────────────────────────────────────────────────────────────────

class TestBatch:
    def test_not_a_directory_exits_1(self, tmp_path: Path) -> None:
        result = _invoke("batch", str(tmp_path / "nope"))
        assert result.exit_code == 1

    def test_empty_dir_exits_cleanly(self, tmp_path: Path) -> None:
        result = _invoke("batch", str(tmp_path))
        assert result.exit_code == 0
        assert "No supported" in result.output

    def test_processes_videos(self, tmp_path: Path) -> None:
        (tmp_path / "a.mp4").write_bytes(b"\x00")
        (tmp_path / "b.mkv").write_bytes(b"\x00")

        job_mock = MagicMock()
        job_mock.output_files = [tmp_path / "a.srt"]
        job_mock.error_message = None

        processor = MagicMock()
        processor.process.return_value = job_mock

        with patch("srt_agent.presentation.cli.app._build_processor", return_value=processor):
            with patch("srt_agent.core.models.job.ProcessingJob", return_value=job_mock):
                result = _invoke("batch", str(tmp_path))
        assert processor.process.call_count == 2

    def test_failed_jobs_exit_1(self, tmp_path: Path) -> None:
        (tmp_path / "a.mp4").write_bytes(b"\x00")

        job_mock = MagicMock()
        job_mock.output_files = []
        job_mock.error_message = "err"

        processor = MagicMock()
        processor.process.return_value = job_mock

        with patch("srt_agent.presentation.cli.app._build_processor", return_value=processor):
            with patch("srt_agent.core.models.job.ProcessingJob", return_value=job_mock):
                result = _invoke("batch", str(tmp_path))
        assert result.exit_code == 1


# ── translate ─────────────────────────────────────────────────────────────────

class TestTranslate:
    def test_missing_file_exits_1(self, tmp_path: Path) -> None:
        result = _invoke("translate", str(tmp_path / "missing.srt"))
        assert result.exit_code == 1

    def test_ollama_offline_exits_1(self, tmp_path: Path) -> None:
        srt = tmp_path / "test.srt"
        srt.write_text("1\n00:00:01,000 --> 00:00:03,000\nHello\n")
        with patch("srt_agent.infrastructure.ollama_service.OllamaService.is_available", return_value=False):
            result = _invoke("translate", str(srt))
        assert result.exit_code == 1

    def test_success_writes_file(self, tmp_path: Path) -> None:
        srt = tmp_path / "test.srt"
        srt.write_text("1\n00:00:01,000 --> 00:00:03,000\nHello\n")
        out = tmp_path / "test.en.srt"

        with patch("srt_agent.infrastructure.ollama_service.OllamaService.is_available", return_value=True):
            with patch("srt_agent.infrastructure.ollama_service.OllamaService.enhance", side_effect=lambda t: t):
                with patch("srt_agent.core.services.subtitle_serialiser.SubtitleSerialiser.write", return_value=[out]):
                    result = _invoke("translate", str(srt), "--to", "en", "--output", str(out))
        assert result.exit_code == 0


# ── clean ─────────────────────────────────────────────────────────────────────

class TestClean:
    def test_no_flags_prints_hint(self) -> None:
        result = _invoke("clean")
        assert result.exit_code == 0
        assert "--temp" in result.output

    def test_cleans_temp_with_yes(self, tmp_path: Path) -> None:
        temp_dir = tmp_path / "temp"
        temp_dir.mkdir()
        (temp_dir / "audio.wav").write_bytes(b"\x00")

        with patch("srt_agent.config.get_settings") as mock_gs:
            s = MagicMock()
            s.paths.temp_dir = temp_dir
            s.paths.logs_dir = tmp_path / "logs"
            mock_gs.return_value = s
            result = _invoke("clean", "--temp", "--yes")
        assert result.exit_code == 0
        assert "Cleared" in result.output


# ── logs ──────────────────────────────────────────────────────────────────────

class TestLogs:
    def test_no_log_file(self, tmp_path: Path) -> None:
        with patch("srt_agent.config.get_settings") as mock_gs:
            s = MagicMock()
            s.paths.logs_dir = tmp_path
            mock_gs.return_value = s
            result = _invoke("logs")
        assert result.exit_code == 0
        assert "No log file" in result.output

    def test_tail_lines(self, tmp_path: Path) -> None:
        from srt_agent.constants import LOG_FILENAME
        log_file = tmp_path / LOG_FILENAME
        log_file.write_text("\n".join(f"line {i}" for i in range(100)))

        with patch("srt_agent.config.get_settings") as mock_gs:
            s = MagicMock()
            s.paths.logs_dir = tmp_path
            mock_gs.return_value = s
            result = _invoke("logs", "--lines", "10")
        assert result.exit_code == 0
        assert "line 99" in result.output
        assert "line 0" not in result.output


# ── helpers ───────────────────────────────────────────────────────────────────

class TestHelpers:
    def test_parse_whisper_model_valid(self) -> None:
        from srt_agent.enums import WhisperModel
        assert _parse_whisper_model("small") == WhisperModel.SMALL

    def test_parse_whisper_model_invalid_exits(self) -> None:
        import click
        with pytest.raises(click.exceptions.Exit):
            _parse_whisper_model("not-a-model")

    def test_build_processor_returns_job_processor(self) -> None:
        from srt_agent.config import get_settings
        from srt_agent.core.business_logic.job_processor import JobProcessor
        with patch("srt_agent.infrastructure.file_system.ffmpeg_service.FFmpegService.__init__", return_value=None):
            with patch("srt_agent.infrastructure.whisper_service.WhisperService.__init__", return_value=None):
                proc = _build_processor(get_settings())
        assert isinstance(proc, JobProcessor)
