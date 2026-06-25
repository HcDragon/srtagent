"""Tests for main.py entry points and infrastructure gaps."""

from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ── main.py ───────────────────────────────────────────────────────────────────

class TestMain:
    def test_cli_main_calls_cli(self) -> None:
        with patch("srt_agent.presentation.cli.app.cli") as mock_cli:
            with patch("srt_agent.infrastructure.logging.setup_logging"):
                from srt_agent.main import cli_main
                cli_main()
        mock_cli.assert_called_once()

    def test_main_with_args_calls_cli(self) -> None:
        import sys
        with patch.object(sys, "argv", ["srt-agent", "version"]):
            with patch("srt_agent.main.cli_main") as mock_cli:
                from srt_agent.main import main
                main()
        mock_cli.assert_called_once()

    def test_main_no_args_calls_gui(self) -> None:
        import sys
        with patch.object(sys, "argv", ["srt-agent"]):
            with patch("srt_agent.main.gui_main") as mock_gui:
                from srt_agent.main import main
                main()
        mock_gui.assert_called_once()

    def test_gui_main_missing_pyside6_exits(self) -> None:
        import sys
        with patch.dict("sys.modules", {"PySide6": None, "PySide6.QtWidgets": None}):
            with patch("srt_agent.infrastructure.logging.setup_logging"):
                with pytest.raises(SystemExit) as exc_info:
                    from srt_agent import main as main_mod
                    import importlib
                    importlib.reload(main_mod)
                    main_mod.gui_main()
        assert exc_info.value.code == 1


# ── whisper_service._load_model ───────────────────────────────────────────────

class TestWhisperLoadModel:
    def test_not_installed_raises(self) -> None:
        from srt_agent.config import TranscriptionSettings
        from srt_agent.exceptions import WhisperTranscriptionError
        from srt_agent.infrastructure.whisper_service import WhisperService

        svc = WhisperService(TranscriptionSettings())
        with patch.dict("sys.modules", {"faster_whisper": None}):
            with pytest.raises(WhisperTranscriptionError, match="not installed"):
                svc._load_model()

    def test_model_cached_after_load(self) -> None:
        from srt_agent.config import TranscriptionSettings
        from srt_agent.infrastructure.whisper_service import WhisperService
        import srt_agent.infrastructure.whisper_service as ws_mod

        mock_model = MagicMock()
        mock_cls = MagicMock(return_value=mock_model)

        svc = WhisperService(TranscriptionSettings())
        with patch.object(ws_mod, "WhisperModel", mock_cls, create=True):
            with patch.dict("sys.modules", {"faster_whisper": MagicMock(WhisperModel=mock_cls)}):
                svc._model = None
                m1 = svc._load_model()
                m2 = svc._load_model()  # second call must not re-construct

        assert m1 is m2
        assert mock_cls.call_count == 1


# ── ollama_service gaps ───────────────────────────────────────────────────────

class TestOllamaServiceGaps:
    def test_enhance_batch_retries_on_timeout(self) -> None:
        import httpx
        from srt_agent.config import OllamaSettings
        from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
        from srt_agent.infrastructure.ollama_service import OllamaService

        svc = OllamaService(OllamaSettings(max_retries=1))
        blocks = [SubtitleBlock(index=1, start_ms=0, end_ms=2000, text="hello")]

        with patch("httpx.post", side_effect=httpx.TimeoutException("t")):
            svc._enhance_batch(blocks)  # should not raise, just log warning

        assert blocks[0].text == "hello"  # original preserved

    def test_build_user_message_no_instructions(self) -> None:
        from srt_agent.config import OllamaSettings
        from srt_agent.core.models.subtitle import SubtitleBlock
        from srt_agent.infrastructure.ollama_service import OllamaService

        svc = OllamaService(OllamaSettings(
            grammar_correction=False,
            punctuation=False,
            filler_word_removal=False,
        ))
        block = SubtitleBlock(index=1, start_ms=0, end_ms=1000, text="test")
        msg = svc._build_user_message([block])
        assert "Improve" in msg


# ── ffmpeg_service gaps ───────────────────────────────────────────────────────

class TestFFmpegServiceGaps:
    def _svc(self) -> object:
        from srt_agent.infrastructure.file_system.ffmpeg_service import FFmpegService
        svc = FFmpegService.__new__(FFmpegService)
        svc._ffmpeg = "/usr/bin/ffmpeg"
        svc._ffprobe = "/usr/bin/ffprobe"
        return svc

    def test_probe_duration_type_error_defaults_zero(self, tmp_path: Path) -> None:
        import json
        from srt_agent.infrastructure.file_system.ffmpeg_service import FFmpegService
        from unittest.mock import MagicMock
        import subprocess

        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00")
        payload = {"format": {"duration": "not-a-number"}, "streams": []}
        svc = self._svc()

        r = MagicMock(spec=subprocess.CompletedProcess)
        r.stdout = json.dumps(payload)
        r.returncode = 0

        with patch.object(svc, "_run", return_value=r):
            result = svc.probe(video)
        assert result.duration_seconds == 0.0

    def test_check_disk_space_passes_when_sufficient(self, tmp_path: Path) -> None:
        from srt_agent.infrastructure.file_system.ffmpeg_service import FFmpegService
        import shutil

        large_free = MagicMock()
        large_free.free = 10 * 1024 * 1024 * 1024  # 10 GB

        with patch("shutil.disk_usage", return_value=large_free):
            FFmpegService._check_disk_space(tmp_path, required_mb=500)  # should not raise


# ── subtitle_parser gaps ──────────────────────────────────────────────────────

class TestSubtitleParserGaps:
    def test_vtt_skips_note_blocks(self) -> None:
        from srt_agent.core.services.subtitle_parser import SubtitleParser
        content = (
            "WEBVTT\n\n"
            "NOTE This is a comment\nsome text\n\n"
            "1\n00:00:01.000 --> 00:00:03.000\nHello\n"
        )
        track = SubtitleParser().parse_vtt(content)
        assert len(track.blocks) == 1
        assert track.blocks[0].text == "Hello"

    def test_srt_skips_invalid_chunks(self) -> None:
        from srt_agent.core.services.subtitle_parser import SubtitleParser
        content = "garbage\n\n1\n00:00:01,000 --> 00:00:02,000\nGood\n"
        track = SubtitleParser().parse_srt(content)
        assert len(track.blocks) == 1

    def test_srt_skips_zero_duration(self) -> None:
        from srt_agent.core.services.subtitle_parser import SubtitleParser
        content = "1\n00:00:01,000 --> 00:00:01,000\nZero duration\n"
        track = SubtitleParser().parse_srt(content)
        assert len(track.blocks) == 0


# ── exceptions gaps ───────────────────────────────────────────────────────────

class TestExceptionGaps:
    def test_output_dir_missing_error(self) -> None:
        from srt_agent.exceptions import SRTAgentError
        from srt_agent.enums import ErrorCode
        exc = SRTAgentError("msg", ErrorCode.OUTPUT_DIR_MISSING)
        assert exc.error_code == ErrorCode.OUTPUT_DIR_MISSING

    def test_database_error(self) -> None:
        from srt_agent.exceptions import DatabaseError
        exc = DatabaseError("conn refused")
        assert "conn refused" in str(exc)

    def test_duplicate_filename_error(self) -> None:
        from srt_agent.exceptions import DuplicateFilenameError
        exc = DuplicateFilenameError("video.mp4")
        assert "video.mp4" in str(exc)

    def test_permission_denied_error(self) -> None:
        from srt_agent.exceptions import PermissionDeniedError
        exc = PermissionDeniedError("/protected/path")
        assert "/protected/path" in str(exc)


# ── logging gaps ──────────────────────────────────────────────────────────────

class TestLoggingGaps:
    def test_setup_logging_no_file(self, tmp_path: Path) -> None:
        from srt_agent.infrastructure.logging import setup_logging
        setup_logging(level="DEBUG", log_to_file=False)
        log = logging.getLogger("srt_agent")
        assert log.level == logging.DEBUG

    def test_setup_logging_reconfigures(self, tmp_path: Path) -> None:
        from srt_agent.infrastructure.logging import setup_logging
        setup_logging(level="WARNING", log_to_file=False)
        setup_logging(level="INFO", log_to_file=False)
        log = logging.getLogger("srt_agent")
        assert log.level == logging.INFO
