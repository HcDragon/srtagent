"""
FFmpeg service.

Responsibilities:
  - Locate the ffmpeg / ffprobe binaries (cross-platform)
  - Probe a video file for duration, streams, and codec info
  - Extract a 16 kHz mono WAV audio track for Whisper
  - Guard against insufficient disk space before extraction
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from srt_agent.constants import (
    FFMPEG_AUDIO_CODEC,
    FFMPEG_AUDIO_EXT,
    FFMPEG_CHANNELS,
    FFMPEG_SAMPLE_RATE,
    FFMPEG_TIMEOUT_SECONDS,
    MIN_FREE_DISK_MB,
)
from srt_agent.exceptions import (
    FFmpegExtractionError,
    FFmpegNotFoundError,
    InsufficientDiskSpaceError,
    VideoCorruptedError,
    VideoNotFoundError,
)
from srt_agent.infrastructure.logging import get_logger

log = get_logger(__name__)


@dataclass
class VideoProbeResult:
    """Metadata extracted from a video file by ffprobe."""

    duration_seconds: float
    width: int = 0
    height: int = 0
    video_codec: str = ""
    audio_codec: str = ""
    audio_sample_rate: int = 0
    audio_channels: int = 0
    size_bytes: int = 0
    streams: list[dict[str, object]] = field(default_factory=list)

    @property
    def has_audio(self) -> bool:
        return bool(self.audio_codec)

    @property
    def has_video(self) -> bool:
        return bool(self.video_codec)


class FFmpegService:
    """
    Wraps FFmpeg / FFprobe for all media operations.

    All methods raise typed exceptions from ``srt_agent.exceptions`` —
    callers never need to handle raw ``subprocess`` errors.
    """

    def __init__(
        self,
        ffmpeg_path: str | None = None,
        ffprobe_path: str | None = None,
    ) -> None:
        self._ffmpeg = ffmpeg_path or self._find_binary("ffmpeg")
        self._ffprobe = ffprobe_path or self._find_binary("ffprobe")

    # ── Public API ───────────────────────────────────────────────────────────

    def probe(self, video_path: Path) -> VideoProbeResult:
        """
        Run ffprobe on *video_path* and return structured metadata.

        Args:
            video_path: Absolute path to the video file.

        Returns:
            :class:`VideoProbeResult` with duration, codec, and stream info.

        Raises:
            VideoNotFoundError: File does not exist.
            VideoCorruptedError: ffprobe cannot read the file.
            FFmpegNotFoundError: ffprobe binary missing.
        """
        if not video_path.exists():
            raise VideoNotFoundError(str(video_path))

        cmd = [
            self._ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]

        log.debug("Probing: %s", video_path.name)
        result = self._run(cmd, timeout=30)

        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise VideoCorruptedError(str(video_path)) from exc

        return self._parse_probe(data, video_path)

    def extract_audio(
        self,
        video_path: Path,
        output_path: Path,
        *,
        sample_rate: int = FFMPEG_SAMPLE_RATE,
        channels: int = FFMPEG_CHANNELS,
    ) -> Path:
        """
        Extract audio from *video_path* as a PCM WAV file at *output_path*.

        Args:
            video_path: Source video file.
            output_path: Destination .wav file path.
            sample_rate: Target sample rate in Hz (default 16000).
            channels: Number of audio channels (default 1 = mono).

        Returns:
            The resolved *output_path* after successful extraction.

        Raises:
            VideoNotFoundError: Source file does not exist.
            InsufficientDiskSpaceError: Not enough free space in output dir.
            FFmpegExtractionError: ffmpeg exits with a non-zero code.
        """
        if not video_path.exists():
            raise VideoNotFoundError(str(video_path))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._check_disk_space(output_path.parent, required_mb=MIN_FREE_DISK_MB)

        cmd = [
            self._ffmpeg,
            "-y",                        # overwrite without asking
            "-i", str(video_path),
            "-vn",                       # drop video stream
            "-acodec", FFMPEG_AUDIO_CODEC,
            "-ar", str(sample_rate),
            "-ac", str(channels),
            str(output_path),
        ]

        log.info("Extracting audio: %s → %s", video_path.name, output_path.name)
        self._run(cmd, timeout=FFMPEG_TIMEOUT_SECONDS)
        size_mb = output_path.stat().st_size / 1_048_576 if output_path.exists() else 0.0
        log.info("Audio extracted: %s (%.1f MB)", output_path.name, size_mb)
        return output_path

    def audio_output_path(self, video_path: Path, temp_dir: Path) -> Path:
        """Return the canonical temp WAV path for a given video."""
        return temp_dir / f"{video_path.stem}.{FFMPEG_AUDIO_EXT}"

    @staticmethod
    def is_available() -> bool:
        """Return True if ffmpeg is found on PATH."""
        return shutil.which("ffmpeg") is not None

    # ── Internal helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _find_binary(name: str) -> str:
        path = shutil.which(name)
        if path is None:
            raise FFmpegNotFoundError()
        return path

    def _run(self, cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except FileNotFoundError:
            raise FFmpegNotFoundError()
        except subprocess.TimeoutExpired as exc:
            raise FFmpegExtractionError(f"Process timed out after {timeout}s") from exc

        if result.returncode != 0:
            stderr = result.stderr.strip()
            # Surface the last meaningful line from ffmpeg stderr
            detail = next(
                (l for l in reversed(stderr.splitlines()) if l.strip()),
                stderr[:200],
            )
            raise FFmpegExtractionError(detail)

        return result

    @staticmethod
    def _parse_probe(data: dict[str, object], path: Path) -> VideoProbeResult:
        fmt = data.get("format", {})  # type: ignore[union-attr]
        streams = data.get("streams", [])  # type: ignore[union-attr]

        duration = 0.0
        try:
            duration = float(fmt.get("duration", 0))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            pass

        size = 0
        try:
            size = int(fmt.get("size", 0))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            pass

        video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})  # type: ignore[union-attr]
        audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})  # type: ignore[union-attr]

        return VideoProbeResult(
            duration_seconds=duration,
            width=int(video_stream.get("width", 0)),  # type: ignore[arg-type]
            height=int(video_stream.get("height", 0)),  # type: ignore[arg-type]
            video_codec=str(video_stream.get("codec_name", "")),
            audio_codec=str(audio_stream.get("codec_name", "")),
            audio_sample_rate=int(audio_stream.get("sample_rate", 0) or 0),  # type: ignore[arg-type]
            audio_channels=int(audio_stream.get("channels", 0)),  # type: ignore[arg-type]
            size_bytes=size,
            streams=list(streams),  # type: ignore[arg-type]
        )

    @staticmethod
    def _check_disk_space(directory: Path, required_mb: float) -> None:
        stat = shutil.disk_usage(directory)
        available_mb = stat.free / (1024 * 1024)
        if available_mb < required_mb:
            raise InsufficientDiskSpaceError(available_mb, required_mb)
