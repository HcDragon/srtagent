"""Unit tests for configuration and exception hierarchy."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from srt_agent.config import Settings, _deep_merge
from srt_agent.enums import (
    AppTheme,
    ComputeDevice,
    ComputeType,
    JobStatus,
    WhisperModel,
)
from srt_agent.exceptions import (
    FFmpegNotFoundError,
    OllamaUnavailableError,
    SRTAgentError,
    UnsupportedVideoFormatError,
    InsufficientDiskSpaceError,
)


class TestDeepMerge:
    def test_simple_override(self) -> None:
        base = {"a": 1, "b": 2}
        override = {"b": 99}
        result = _deep_merge(base, override)
        assert result == {"a": 1, "b": 99}

    def test_nested_merge(self) -> None:
        base = {"a": {"x": 1, "y": 2}}
        override = {"a": {"y": 99}}
        result = _deep_merge(base, override)
        assert result["a"] == {"x": 1, "y": 99}

    def test_new_keys_added(self) -> None:
        base = {"a": 1}
        override = {"b": 2}
        assert _deep_merge(base, override) == {"a": 1, "b": 2}


class TestSettingsDefaults:
    def test_default_model(self) -> None:
        s = Settings()
        assert s.transcription.model == WhisperModel.BASE

    def test_subtitle_max_line_length(self) -> None:
        s = Settings()
        assert s.subtitle.max_line_length == 42

    def test_ollama_batch_size_range(self) -> None:
        s = Settings()
        assert 20 <= s.ollama.batch_size <= 50

    def test_formats_default(self) -> None:
        s = Settings()
        assert "srt" in s.subtitle.formats

    def test_theme_default(self) -> None:
        s = Settings()
        assert s.app.theme == AppTheme.DARK

    def test_device_resolved(self) -> None:
        """After model_validator, device should never be 'auto'."""
        s = Settings()
        assert s.transcription.device != ComputeDevice.AUTO

    def test_compute_type_resolved(self) -> None:
        s = Settings()
        assert s.transcription.compute_type != ComputeType.AUTO


class TestSettingsEnvOverride:
    def test_env_overrides_model(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # Directly set the env var and construct Settings (bypasses TOML loading)
        monkeypatch.setenv("SRT_AGENT__TRANSCRIPTION__MODEL", "small")
        s = Settings()
        assert s.transcription.model == WhisperModel.SMALL

    def test_env_overrides_log_level(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SRT_AGENT__APP__LOG_LEVEL", "DEBUG")
        s = Settings()
        assert s.app.log_level.value == "DEBUG"


class TestExceptions:
    def test_ffmpeg_error_code(self) -> None:
        exc = FFmpegNotFoundError()
        assert exc.error_code.value == "E001"
        assert not exc.recoverable

    def test_ollama_error_recoverable(self) -> None:
        exc = OllamaUnavailableError("http://localhost:11434")
        assert exc.recoverable is True

    def test_unsupported_format(self) -> None:
        exc = UnsupportedVideoFormatError(".xyz")
        assert "xyz" in str(exc)

    def test_disk_space_error(self) -> None:
        exc = InsufficientDiskSpaceError(100.0, 500.0)
        assert "100" in str(exc)
        assert "500" in str(exc)

    def test_base_exception_str(self) -> None:
        exc = SRTAgentError("test message")
        assert "E099" in str(exc)
        assert "test message" in str(exc)
