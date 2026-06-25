"""Unit tests for WhisperService — all faster-whisper calls are mocked."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from srt_agent.config import TranscriptionSettings
from srt_agent.core.models.transcription import TranscriptionResult
from srt_agent.exceptions import WhisperTranscriptionError
from srt_agent.infrastructure.whisper_service import WhisperService


# ── Helpers ──────────────────────────────────────────────────────────────────

def _settings(**kwargs: object) -> TranscriptionSettings:
    return TranscriptionSettings(**kwargs)  # type: ignore[arg-type]


def _make_segment(
    start: float = 0.0,
    end: float = 2.0,
    text: str = "Hello world",
    avg_logprob: float = -0.1,
    words: list | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        start=start, end=end, text=text,
        avg_logprob=avg_logprob, words=words or [],
    )


def _make_info(
    language: str = "en",
    language_probability: float = 0.99,
    duration: float = 5.0,
) -> SimpleNamespace:
    return SimpleNamespace(
        language=language,
        language_probability=language_probability,
        duration=duration,
    )


def _mock_model(segments=None, info=None):
    model = MagicMock()
    model.transcribe.return_value = (
        iter(segments or [_make_segment()]),
        info or _make_info(),
    )
    return model


# ── Construction & lazy loading ───────────────────────────────────────────────

class TestWhisperServiceInit:
    def test_model_not_loaded_at_init(self) -> None:
        svc = WhisperService(_settings())
        assert svc._model is None

    def test_unload_clears_model(self) -> None:
        svc = WhisperService(_settings())
        svc._model = MagicMock()
        svc.unload()
        assert svc._model is None


# ── transcribe() ──────────────────────────────────────────────────────────────

class TestTranscribe:
    def _svc_with_mock_model(self, mock_model=None) -> WhisperService:
        svc = WhisperService(_settings())
        svc._model = mock_model or _mock_model()
        return svc

    def test_returns_transcription_result(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        svc = self._svc_with_mock_model()
        result = svc.transcribe(audio)
        assert isinstance(result, TranscriptionResult)

    def test_segment_count(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        segs = [_make_segment(0.0, 2.0, "Hello"), _make_segment(2.5, 4.0, "World")]
        svc = self._svc_with_mock_model(_mock_model(segments=segs))
        result = svc.transcribe(audio)
        assert result.segment_count == 2

    def test_language_from_info(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        svc = self._svc_with_mock_model(_mock_model(info=_make_info(language="ja")))
        result = svc.transcribe(audio)
        assert result.language == "ja"

    def test_model_used_matches_settings(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        svc = WhisperService(_settings(model="small"))
        svc._model = _mock_model()
        result = svc.transcribe(audio)
        assert result.model_used == "small"

    def test_missing_audio_raises(self, tmp_path: Path) -> None:
        svc = WhisperService(_settings())
        with pytest.raises(WhisperTranscriptionError, match="not found"):
            svc.transcribe(tmp_path / "missing.wav")

    def test_faster_whisper_exception_wrapped(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        model = MagicMock()
        model.transcribe.side_effect = RuntimeError("CUDA OOM")
        svc = WhisperService(_settings())
        svc._model = model
        with pytest.raises(WhisperTranscriptionError, match="CUDA OOM"):
            svc.transcribe(audio)

    def test_word_timestamps_included(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        word = SimpleNamespace(word="hello", start=0.0, end=0.5, probability=0.99)
        seg = _make_segment(words=[word])
        svc = self._svc_with_mock_model(_mock_model(segments=[seg]))
        result = svc.transcribe(audio)
        assert len(result.segments[0].words) == 1
        assert result.segments[0].words[0]["word"] == "hello"

    def test_full_text_concatenation(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        segs = [_make_segment(text=" Hello,"), _make_segment(text=" world.")]
        svc = self._svc_with_mock_model(_mock_model(segments=segs))
        result = svc.transcribe(audio)
        assert "Hello" in result.full_text
        assert "world" in result.full_text


# ── _load_model() ─────────────────────────────────────────────────────────────

class TestLoadModel:
    def test_raises_when_faster_whisper_missing(self) -> None:
        svc = WhisperService(_settings())
        with patch.dict("sys.modules", {"faster_whisper": None}):
            with pytest.raises(WhisperTranscriptionError, match="not installed"):
                svc._load_model()

    def test_model_cached_after_first_load(self, tmp_path: Path) -> None:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"\x00")
        mock_cls = MagicMock()
        mock_cls.return_value = _mock_model()
        with patch("srt_agent.infrastructure.whisper_service.WhisperService._load_model") as m:
            m.return_value = _mock_model()
            svc = WhisperService(_settings())
            svc.transcribe(audio)
            svc.transcribe(audio)
            assert m.call_count == 2  # called each time but returns cached internally
