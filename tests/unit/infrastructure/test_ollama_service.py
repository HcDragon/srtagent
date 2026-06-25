"""Unit tests for OllamaService — all HTTP calls are mocked."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from srt_agent.config import OllamaSettings
from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.exceptions import OllamaInvalidResponseError, OllamaTimeoutError
from srt_agent.infrastructure.ollama_service import OllamaService, _make_batches


# ── Helpers ──────────────────────────────────────────────────────────────────

def _settings(**kwargs: object) -> OllamaSettings:
    return OllamaSettings(**kwargs)  # type: ignore[arg-type]


def _block(index: int, text: str) -> SubtitleBlock:
    return SubtitleBlock(index=index, start_ms=(index - 1) * 2000, end_ms=index * 2000, text=text)


def _track(*texts: str) -> SubtitleTrack:
    return SubtitleTrack(blocks=[_block(i + 1, t) for i, t in enumerate(texts)])


def _ok_response(items: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"message": {"content": json.dumps(items)}}
    return resp


# ── is_available() ────────────────────────────────────────────────────────────

class TestIsAvailable:
    def test_true_when_200(self) -> None:
        svc = OllamaService(_settings())
        with patch("httpx.get", return_value=MagicMock(status_code=200)):
            assert svc.is_available() is True

    def test_false_when_connection_error(self) -> None:
        import httpx as _httpx
        svc = OllamaService(_settings())
        with patch("httpx.get", side_effect=_httpx.RequestError("refused")):
            assert svc.is_available() is False

    def test_false_when_non_200(self) -> None:
        svc = OllamaService(_settings())
        with patch("httpx.get", return_value=MagicMock(status_code=503)):
            assert svc.is_available() is False


# ── enhance() ────────────────────────────────────────────────────────────────

class TestEnhance:
    def test_disabled_returns_track_unchanged(self) -> None:
        svc = OllamaService(_settings(enabled=False))
        track = _track("hello world")
        result = svc.enhance(track)
        assert result.blocks[0].text == "hello world"

    def test_empty_track_returned_unchanged(self) -> None:
        svc = OllamaService(_settings())
        track = SubtitleTrack(blocks=[])
        with patch.object(svc, "is_available", return_value=True):
            result = svc.enhance(track)
        assert len(result.blocks) == 0

    def test_unavailable_skips_enhancement(self) -> None:
        svc = OllamaService(_settings())
        track = _track("uh hello world")
        with patch.object(svc, "is_available", return_value=False):
            result = svc.enhance(track)
        assert result.blocks[0].text == "uh hello world"

    def test_text_updated_from_response(self) -> None:
        svc = OllamaService(_settings())
        track = _track("uh hello world")
        response = _ok_response([{"index": 1, "text": "Hello world."}])
        with patch.object(svc, "is_available", return_value=True):
            with patch("httpx.post", return_value=response):
                svc.enhance(track)
        assert track.blocks[0].text == "Hello world."

    def test_multiple_blocks_updated(self) -> None:
        svc = OllamaService(_settings())
        track = _track("um hi", "yeah ok")
        response = _ok_response([
            {"index": 1, "text": "Hi."},
            {"index": 2, "text": "Okay."},
        ])
        with patch.object(svc, "is_available", return_value=True):
            with patch("httpx.post", return_value=response):
                svc.enhance(track)
        assert track.blocks[0].text == "Hi."
        assert track.blocks[1].text == "Okay."

    def test_missing_index_in_response_ignored(self) -> None:
        svc = OllamaService(_settings())
        track = _track("hello")
        response = _ok_response([{"index": 99, "text": "Other"}])
        with patch.object(svc, "is_available", return_value=True):
            with patch("httpx.post", return_value=response):
                svc.enhance(track)
        assert track.blocks[0].text == "hello"  # unchanged

    def test_batch_failure_keeps_original(self) -> None:
        svc = OllamaService(_settings(max_retries=0))
        track = _track("hello world")
        import httpx as _httpx
        with patch.object(svc, "is_available", return_value=True):
            with patch("httpx.post", side_effect=_httpx.TimeoutException("timeout")):
                svc.enhance(track)
        assert track.blocks[0].text == "hello world"


# ── _apply_response() ─────────────────────────────────────────────────────────

class TestApplyResponse:
    def test_basic_replacement(self) -> None:
        blocks = [_block(1, "uh hello")]
        OllamaService._apply_response(blocks, json.dumps([{"index": 1, "text": "Hello."}]))
        assert blocks[0].text == "Hello."

    def test_markdown_fences_stripped(self) -> None:
        blocks = [_block(1, "test")]
        raw = "```json\n" + json.dumps([{"index": 1, "text": "Test."}]) + "\n```"
        OllamaService._apply_response(blocks, raw)
        assert blocks[0].text == "Test."

    def test_invalid_json_raises(self) -> None:
        with pytest.raises(OllamaInvalidResponseError):
            OllamaService._apply_response([_block(1, "x")], "not json")

    def test_non_array_raises(self) -> None:
        with pytest.raises(OllamaInvalidResponseError):
            OllamaService._apply_response([_block(1, "x")], '{"index": 1}')

    def test_empty_text_not_applied(self) -> None:
        blocks = [_block(1, "original")]
        OllamaService._apply_response(blocks, json.dumps([{"index": 1, "text": ""}]))
        assert blocks[0].text == "original"

    def test_malformed_item_skipped(self) -> None:
        blocks = [_block(1, "original")]
        OllamaService._apply_response(blocks, json.dumps([{"bad": "data"}, {"index": 1, "text": "Fixed."}]))
        assert blocks[0].text == "Fixed."


# ── _call_ollama() ────────────────────────────────────────────────────────────

class TestCallOllama:
    def test_timeout_raises(self) -> None:
        import httpx as _httpx
        svc = OllamaService(_settings())
        with patch("httpx.post", side_effect=_httpx.TimeoutException("t")):
            with pytest.raises(OllamaTimeoutError):
                svc._call_ollama("test")

    def test_non_200_raises(self) -> None:
        from srt_agent.exceptions import OllamaUnavailableError
        svc = OllamaService(_settings())
        with patch("httpx.post", return_value=MagicMock(status_code=500)):
            with pytest.raises(OllamaUnavailableError):
                svc._call_ollama("test")

    def test_missing_content_key_raises(self) -> None:
        svc = OllamaService(_settings())
        resp = MagicMock(status_code=200)
        resp.json.return_value = {"wrong": "structure"}
        with patch("httpx.post", return_value=resp):
            with pytest.raises(OllamaInvalidResponseError):
                svc._call_ollama("test")


# ── _make_batches() ───────────────────────────────────────────────────────────

class TestMakeBatches:
    def test_single_batch(self) -> None:
        blocks = [_block(i, "x") for i in range(1, 6)]
        batches = _make_batches(blocks, 10)
        assert len(batches) == 1
        assert len(batches[0]) == 5

    def test_exact_multiple(self) -> None:
        blocks = [_block(i, "x") for i in range(1, 7)]
        batches = _make_batches(blocks, 3)
        assert len(batches) == 2

    def test_remainder_batch(self) -> None:
        blocks = [_block(i, "x") for i in range(1, 8)]
        batches = _make_batches(blocks, 3)
        assert len(batches) == 3
        assert len(batches[-1]) == 1

    def test_empty_input(self) -> None:
        assert _make_batches([], 10) == []
