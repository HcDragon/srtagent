"""
Central application settings.

Resolution order (highest to lowest priority):
  1. Environment variables prefixed with SRT_AGENT__
  2. User config file  (~/.config/srt-agent/settings.toml on macOS/Linux)
  3. Default config file (bundled config/default.toml)
  4. Hard-coded Pydantic defaults
"""

from __future__ import annotations

import os
import platform
from functools import lru_cache
from pathlib import Path
from typing import Any

import tomli
import tomli_w
from platformdirs import user_config_dir, user_data_dir, user_log_dir
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from srt_agent.constants import (
    APP_SLUG,
    OLLAMA_BASE_URL,
    OLLAMA_DEFAULT_BATCH,
    OLLAMA_DEFAULT_MODEL,
    OLLAMA_DEFAULT_TIMEOUT,
    ORGANIZATION,
)
from srt_agent.enums import AppTheme, ComputeDevice, ComputeType, LogLevel, WhisperModel

# ── Platform-aware default paths ────────────────────────────────────────────

def _default_data_dir() -> Path:
    return Path(user_data_dir(APP_SLUG, ORGANIZATION))


def _default_config_dir() -> Path:
    return Path(user_config_dir(APP_SLUG, ORGANIZATION))


def _default_log_dir() -> Path:
    return Path(user_log_dir(APP_SLUG, ORGANIZATION))


# ── Sub-settings groups ──────────────────────────────────────────────────────

class PathSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SRT_AGENT__PATHS__", extra="ignore")

    input_dir: Path = Field(default_factory=lambda: _default_data_dir() / "input")
    output_dir: Path = Field(default_factory=lambda: _default_data_dir() / "output")
    temp_dir: Path = Field(default_factory=lambda: _default_data_dir() / "temp")
    models_dir: Path = Field(default_factory=lambda: _default_data_dir() / "models")
    database_path: Path = Field(
        default_factory=lambda: _default_data_dir() / "srt_agent.db"
    )
    logs_dir: Path = Field(default_factory=_default_log_dir)


class TranscriptionSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__TRANSCRIPTION__", extra="ignore"
    )

    model: WhisperModel = WhisperModel.BASE
    device: ComputeDevice = ComputeDevice.AUTO
    compute_type: ComputeType = ComputeType.AUTO
    language: str = ""             # empty → auto-detect
    beam_size: int = Field(default=5, ge=1, le=20)
    vad_filter: bool = True
    vad_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    word_timestamps: bool = True
    threads: int = Field(default=4, ge=1, le=64)
    chunk_length: int = Field(default=30, ge=5, le=300)


class SubtitleSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__SUBTITLE__", extra="ignore"
    )

    max_line_length: int = Field(default=42, ge=20, le=80)
    max_lines: int = Field(default=2, ge=1, le=3)
    min_duration_ms: int = Field(default=800, ge=0, le=5000)
    gap_merge_ms: int = Field(default=100, ge=0, le=1000)
    formats: list[str] = Field(default_factory=lambda: ["srt", "vtt", "ass"])
    encoding: str = "utf-8"
    include_confidence: bool = False


class OllamaSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__OLLAMA__", extra="ignore"
    )

    enabled: bool = True
    base_url: str = OLLAMA_BASE_URL
    model: str = OLLAMA_DEFAULT_MODEL
    timeout_seconds: int = Field(default=OLLAMA_DEFAULT_TIMEOUT, ge=10, le=600)
    batch_size: int = Field(default=OLLAMA_DEFAULT_BATCH, ge=20, le=50)
    max_retries: int = Field(default=3, ge=0, le=10)
    grammar_correction: bool = True
    punctuation: bool = True
    filler_word_removal: bool = True


class TranslationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__TRANSLATION__", extra="ignore"
    )

    enabled: bool = False
    target_language: str = "en"
    batch_size: int = Field(default=30, ge=20, le=50)
    preserve_formatting: bool = True


class WatcherSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__WATCHER__", extra="ignore"
    )

    enabled: bool = True
    recursive: bool = False
    poll_interval_seconds: float = Field(default=2.0, ge=0.5, le=60.0)
    video_extensions: list[str] = Field(
        default_factory=lambda: ["mp4", "mov", "mkv", "avi", "webm"]
    )
    debounce_seconds: float = Field(default=3.0, ge=0.5, le=30.0)


class ProcessingSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__PROCESSING__", extra="ignore"
    )

    max_concurrent_jobs: int = Field(default=2, ge=1, le=8)
    retry_attempts: int = Field(default=3, ge=0, le=10)
    retry_delay_seconds: int = Field(default=5, ge=1, le=60)
    auto_retry_on_failure: bool = True
    delete_temp_on_success: bool = True
    skip_existing: bool = True


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__APP__", extra="ignore"
    )

    name: str = "SRT Agent"
    version: str = "1.0.0"
    theme: AppTheme = AppTheme.DARK
    log_level: LogLevel = LogLevel.INFO
    log_to_file: bool = True
    max_log_size_mb: int = Field(default=10, ge=1, le=100)
    log_backup_count: int = Field(default=5, ge=1, le=20)


# ── Root Settings ────────────────────────────────────────────────────────────

class Settings(BaseSettings):
    """
    Root settings object.

    Loaded once via `get_settings()` and cached for the process lifetime.
    Call `get_settings.cache_clear()` then `get_settings()` to reload.
    """

    model_config = SettingsConfigDict(
        env_prefix="SRT_AGENT__",
        env_nested_delimiter="__",
        extra="ignore",
    )

    app: AppSettings = Field(default_factory=AppSettings)
    paths: PathSettings = Field(default_factory=PathSettings)
    transcription: TranscriptionSettings = Field(
        default_factory=TranscriptionSettings
    )
    subtitle: SubtitleSettings = Field(default_factory=SubtitleSettings)
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    translation: TranslationSettings = Field(default_factory=TranslationSettings)
    watcher: WatcherSettings = Field(default_factory=WatcherSettings)
    processing: ProcessingSettings = Field(default_factory=ProcessingSettings)

    @model_validator(mode="after")
    def _resolve_auto_device(self) -> "Settings":
        """Resolve 'auto' compute device based on platform."""
        if self.transcription.device == ComputeDevice.AUTO:
            if platform.system() == "Darwin" and platform.machine() == "arm64":
                self.transcription.device = ComputeDevice.CPU  # faster-whisper uses CPU on MPS
            elif _cuda_available():
                self.transcription.device = ComputeDevice.CUDA
            else:
                self.transcription.device = ComputeDevice.CPU
        if self.transcription.compute_type == ComputeType.AUTO:
            if self.transcription.device == ComputeDevice.CUDA:
                self.transcription.compute_type = ComputeType.FLOAT16
            else:
                self.transcription.compute_type = ComputeType.INT8
        return self

    def ensure_directories(self) -> None:
        """Create all required directories if they do not exist."""
        dirs = [
            self.paths.input_dir,
            self.paths.output_dir,
            self.paths.temp_dir,
            self.paths.models_dir,
            self.paths.logs_dir,
            self.paths.database_path.parent,
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)

    def save_user_config(self) -> Path:
        """Persist current settings to the user config file."""
        config_path = _default_config_dir() / "settings.toml"
        config_path.parent.mkdir(parents=True, exist_ok=True)
        data = self.model_dump(mode="json")
        config_path.write_bytes(tomli_w.dumps(data).encode())
        return config_path


def _cuda_available() -> bool:
    try:
        import ctypes
        ctypes.CDLL("libcuda.so")
        return True
    except OSError:
        return False


def _load_toml_file(path: Path) -> dict[str, Any]:
    if path.exists():
        with open(path, "rb") as f:
            return tomli.load(f)
    return {}


def _build_settings_from_toml() -> Settings:
    """Merge default.toml + user settings.toml, then overlay env vars."""
    bundle_default = Path(__file__).parent.parent.parent / "config" / "default.toml"
    user_config = _default_config_dir() / "settings.toml"

    defaults = _load_toml_file(bundle_default)
    user_overrides = _load_toml_file(user_config)

    # Deep-merge: user overrides win over defaults
    merged = _deep_merge(defaults, user_overrides)

    # Flatten to env-var style for pydantic-settings
    flat_env = _flatten_to_env(merged, prefix="SRT_AGENT")
    # Temporarily inject into os.environ so pydantic-settings picks them up
    original = {k: os.environ.get(k) for k in flat_env}
    os.environ.update(flat_env)
    try:
        settings = Settings()
    finally:
        for k, v in original.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return settings


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = base.copy()
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def _flatten_to_env(
    d: dict[str, Any], prefix: str = "", sep: str = "__"
) -> dict[str, str]:
    """Flatten nested dict to uppercase env-var style keys."""
    items: dict[str, str] = {}
    for k, v in d.items():
        full_key = f"{prefix}{sep}{k.upper()}" if prefix else k.upper()
        if isinstance(v, dict):
            items.update(_flatten_to_env(v, prefix=full_key, sep=sep))
        elif isinstance(v, list):
            # pydantic-settings reads lists as JSON strings
            import json
            items[full_key] = json.dumps(v)
        else:
            items[full_key] = str(v)
    return items


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings singleton."""
    return _build_settings_from_toml()


def reload_settings() -> Settings:
    """Clear the cache and reload settings. Useful after env changes in tests."""
    get_settings.cache_clear()
    return get_settings()
