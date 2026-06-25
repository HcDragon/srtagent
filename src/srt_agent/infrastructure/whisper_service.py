"""
Whisper transcription service.

Wraps faster-whisper to transcribe a WAV audio file and return a
:class:`TranscriptionResult` ready for the subtitle pipeline.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING

from srt_agent.core.models.transcription import TranscriptionResult, TranscriptionSegment
from srt_agent.exceptions import WhisperModelNotFoundError, WhisperTranscriptionError
from srt_agent.infrastructure.logging import get_logger

if TYPE_CHECKING:
    from srt_agent.config import TranscriptionSettings

log = get_logger(__name__)


class WhisperService:
    """
    Transcribes audio files using faster-whisper.

    Args:
        settings: :class:`TranscriptionSettings` from the app config.
    """

    def __init__(self, settings: TranscriptionSettings) -> None:
        self._settings = settings
        self._model = None  # lazy-loaded on first use

    # ── Public API ───────────────────────────────────────────────────────────

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        """
        Transcribe *audio_path* and return a :class:`TranscriptionResult`.

        Args:
            audio_path: Path to a 16 kHz mono WAV file.

        Returns:
            :class:`TranscriptionResult` with all segments and metadata.

        Raises:
            WhisperTranscriptionError: On any faster-whisper error.
        """
        if not audio_path.exists():
            raise WhisperTranscriptionError(f"Audio file not found: {audio_path}")

        model = self._load_model()
        cfg = self._settings

        log.info(
            "Transcribing %s  (model=%s, device=%s, lang=%r)",
            audio_path.name,
            cfg.model.value,
            cfg.device.value,
            cfg.language or "auto",
        )

        t0 = time.monotonic()
        try:
            segments_iter, info = model.transcribe(
                str(audio_path),
                language=cfg.language or None,
                beam_size=cfg.beam_size,
                vad_filter=cfg.vad_filter,
                vad_parameters={"threshold": cfg.vad_threshold},
                word_timestamps=cfg.word_timestamps,
                chunk_length=cfg.chunk_length,
            )
            segments = [
                TranscriptionSegment(
                    start=seg.start,
                    end=seg.end,
                    text=seg.text,
                    confidence=getattr(seg, "avg_logprob", 0.0),
                    words=[
                        {
                            "word": w.word,
                            "start": w.start,
                            "end": w.end,
                            "probability": w.probability,
                        }
                        for w in (seg.words or [])
                    ],
                )
                for seg in segments_iter
            ]
        except Exception as exc:
            raise WhisperTranscriptionError(str(exc)) from exc

        elapsed = time.monotonic() - t0
        log.info(
            "Transcription done: %d segments, lang=%s (%.2f), took %.1fs",
            len(segments),
            info.language,
            info.language_probability,
            elapsed,
        )

        return TranscriptionResult(
            segments=segments,
            language=info.language,
            language_probability=info.language_probability,
            model_used=cfg.model.value,
            duration_seconds=info.duration,
            processing_time_seconds=elapsed,
        )

    def unload(self) -> None:
        """Release the model from memory."""
        self._model = None

    # ── Internal ─────────────────────────────────────────────────────────────

    def _load_model(self):  # type: ignore[return]
        if self._model is not None:
            return self._model

        try:
            from faster_whisper import WhisperModel  # type: ignore[import]
        except ImportError as exc:
            raise WhisperTranscriptionError(
                "faster-whisper is not installed. Run: pip install faster-whisper"
            ) from exc

        cfg = self._settings
        log.info("Loading Whisper model '%s' on %s …", cfg.model.value, cfg.device.value)
        try:
            self._model = WhisperModel(
                cfg.model.value,
                device=cfg.device.value,
                compute_type=cfg.compute_type.value,
                cpu_threads=cfg.threads,
            )
        except Exception as exc:
            if "not found" in str(exc).lower() or "no such" in str(exc).lower():
                raise WhisperModelNotFoundError(cfg.model.value) from exc
            raise WhisperTranscriptionError(str(exc)) from exc

        log.info("Whisper model loaded.")
        return self._model
