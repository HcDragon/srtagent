"""
Application exception hierarchy.

All custom exceptions carry an `error_code` (from ``ErrorCode`` enum) so
that the presentation layer and error-handling middleware can react
programmatically without string-matching exception messages.
"""

from __future__ import annotations

from srt_agent.enums import ErrorCode


class SRTAgentError(Exception):
    """Base class for all application-specific exceptions."""

    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.UNKNOWN_ERROR,
        *,
        recoverable: bool = False,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.recoverable = recoverable

    def __str__(self) -> str:
        return f"[{self.error_code.value}] {super().__str__()}"


# ── FFmpeg ───────────────────────────────────────────────────────────────────

class FFmpegNotFoundError(SRTAgentError):
    def __init__(self) -> None:
        super().__init__(
            "FFmpeg executable not found. Install FFmpeg and ensure it is on PATH.",
            ErrorCode.FFMPEG_NOT_FOUND,
        )


class FFmpegExtractionError(SRTAgentError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            f"Audio extraction failed: {detail}",
            ErrorCode.FFMPEG_EXTRACTION_FAILED,
            recoverable=True,
        )


# ── Video ────────────────────────────────────────────────────────────────────

class VideoNotFoundError(SRTAgentError):
    def __init__(self, path: str) -> None:
        super().__init__(f"Video file not found: {path}", ErrorCode.VIDEO_NOT_FOUND)


class VideoCorruptedError(SRTAgentError):
    def __init__(self, path: str) -> None:
        super().__init__(
            f"Video file appears corrupted: {path}",
            ErrorCode.VIDEO_CORRUPTED,
        )


class UnsupportedVideoFormatError(SRTAgentError):
    def __init__(self, ext: str) -> None:
        super().__init__(
            f"Unsupported video format: '{ext}'",
            ErrorCode.VIDEO_UNSUPPORTED_FORMAT,
        )


# ── Whisper ──────────────────────────────────────────────────────────────────

class WhisperModelNotFoundError(SRTAgentError):
    def __init__(self, model: str) -> None:
        super().__init__(
            f"Whisper model '{model}' not found. It will be downloaded on first use.",
            ErrorCode.WHISPER_MODEL_NOT_FOUND,
            recoverable=True,
        )


class WhisperTranscriptionError(SRTAgentError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            f"Transcription failed: {detail}",
            ErrorCode.WHISPER_TRANSCRIPTION_FAILED,
            recoverable=True,
        )


# ── Ollama ───────────────────────────────────────────────────────────────────

class OllamaUnavailableError(SRTAgentError):
    def __init__(self, url: str) -> None:
        super().__init__(
            f"Ollama not reachable at {url}. Processing will continue without enhancement.",
            ErrorCode.OLLAMA_UNAVAILABLE,
            recoverable=True,
        )


class OllamaTimeoutError(SRTAgentError):
    def __init__(self) -> None:
        super().__init__(
            "Ollama request timed out.",
            ErrorCode.OLLAMA_TIMEOUT,
            recoverable=True,
        )


class OllamaInvalidResponseError(SRTAgentError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            f"Ollama returned an invalid response: {detail}",
            ErrorCode.OLLAMA_INVALID_RESPONSE,
            recoverable=True,
        )


# ── Subtitle ─────────────────────────────────────────────────────────────────

class SubtitleGenerationError(SRTAgentError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            f"Subtitle generation failed: {detail}",
            ErrorCode.SUBTITLE_GENERATION_FAILED,
        )


class SubtitleValidationError(SRTAgentError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            f"Subtitle validation failed: {detail}",
            ErrorCode.SUBTITLE_VALIDATION_FAILED,
        )


# ── File system ──────────────────────────────────────────────────────────────

class PermissionDeniedError(SRTAgentError):
    def __init__(self, path: str) -> None:
        super().__init__(
            f"Permission denied: {path}",
            ErrorCode.PERMISSION_DENIED,
        )


class InsufficientDiskSpaceError(SRTAgentError):
    def __init__(self, available_mb: float, required_mb: float) -> None:
        super().__init__(
            f"Insufficient disk space: {available_mb:.0f} MB available, "
            f"{required_mb:.0f} MB required.",
            ErrorCode.DISK_SPACE_INSUFFICIENT,
        )


class DuplicateFilenameError(SRTAgentError):
    def __init__(self, filename: str) -> None:
        super().__init__(
            f"Duplicate filename already in queue: {filename}",
            ErrorCode.DUPLICATE_FILENAME,
        )


# ── Database ─────────────────────────────────────────────────────────────────

class DatabaseError(SRTAgentError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"Database error: {detail}", ErrorCode.DATABASE_ERROR)
