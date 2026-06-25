"""
Ollama LLM enhancement service.

Sends batches of subtitle blocks to a local Ollama model for grammar,
punctuation, and filler-word cleanup. Falls back gracefully when Ollama
is unavailable — returning the original track unchanged.
"""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING

import httpx

from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.exceptions import (
    OllamaInvalidResponseError,
    OllamaTimeoutError,
    OllamaUnavailableError,
)
from srt_agent.infrastructure.logging import get_logger

if TYPE_CHECKING:
    from srt_agent.config import OllamaSettings

log = get_logger(__name__)

_SYSTEM_PROMPT = (
    "You are a professional subtitle editor. "
    "Fix grammar, punctuation, and capitalisation in the subtitle text. "
    "Remove filler words (um, uh, like, you know) only when instructed. "
    "Never change meaning, add content, or alter timing markers. "
    "Return ONLY a JSON array of objects with 'index' and 'text' fields."
)


class OllamaService:
    """
    Enhances a :class:`SubtitleTrack` using a local Ollama LLM.

    Args:
        settings: :class:`OllamaSettings` from the app config.
    """

    def __init__(self, settings: OllamaSettings) -> None:
        self._cfg = settings

    # ── Public API ───────────────────────────────────────────────────────────

    def is_available(self) -> bool:
        """Return True if Ollama health endpoint responds successfully."""
        try:
            resp = httpx.get(
                f"{self._cfg.base_url}/api/tags",
                timeout=5.0,
            )
            return resp.status_code == 200
        except Exception:
            return False

    def enhance(self, track: SubtitleTrack) -> SubtitleTrack:
        """
        Enhance subtitle text in *track* via the configured Ollama model.

        Processes blocks in batches of ``settings.batch_size``. Any batch
        that fails after ``settings.max_retries`` is skipped and the
        original text is kept.

        Args:
            track: The subtitle track to enhance (mutated in-place).

        Returns:
            The same track with enhanced text where enhancement succeeded.
        """
        if not track.blocks:
            return track

        if not self._cfg.enabled:
            log.debug("Ollama enhancement disabled — skipping.")
            return track

        if not self.is_available():
            log.warning(
                "Ollama not reachable at %s — skipping enhancement.",
                self._cfg.base_url,
            )
            return track

        batches = _make_batches(track.blocks, self._cfg.batch_size)
        total = len(batches)
        log.info(
            "Enhancing %d blocks in %d batch(es) via %s …",
            len(track.blocks),
            total,
            self._cfg.model,
        )

        for i, batch in enumerate(batches, start=1):
            log.debug("Batch %d/%d (%d blocks)", i, total, len(batch))
            self._enhance_batch(batch)

        return track

    # ── Internal ─────────────────────────────────────────────────────────────

    def _enhance_batch(self, blocks: list[SubtitleBlock]) -> None:
        """Send one batch to Ollama and apply results back to the blocks."""
        user_msg = self._build_user_message(blocks)

        for attempt in range(1, self._cfg.max_retries + 2):
            try:
                response_text = self._call_ollama(user_msg)
                self._apply_response(blocks, response_text)
                return
            except (OllamaTimeoutError, OllamaInvalidResponseError) as exc:
                if attempt > self._cfg.max_retries:
                    log.warning(
                        "Batch enhancement failed after %d attempts: %s — keeping originals.",
                        self._cfg.max_retries + 1,
                        exc,
                    )
                    return
                log.debug("Retry %d/%d after: %s", attempt, self._cfg.max_retries, exc)
                time.sleep(min(2 ** attempt, 8))
            except OllamaUnavailableError:
                log.warning("Ollama became unavailable mid-batch — keeping originals.")
                return

    def _call_ollama(self, user_message: str) -> str:
        """POST to Ollama chat endpoint and return the assistant content."""
        payload = {
            "model": self._cfg.model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            "stream": False,
            "options": {"temperature": 0},
        }

        try:
            resp = httpx.post(
                f"{self._cfg.base_url}/api/chat",
                json=payload,
                timeout=float(self._cfg.timeout_seconds),
            )
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError() from exc
        except httpx.RequestError as exc:
            raise OllamaUnavailableError(self._cfg.base_url) from exc

        if resp.status_code != 200:
            raise OllamaUnavailableError(self._cfg.base_url)

        try:
            data = resp.json()
            return data["message"]["content"]
        except (KeyError, ValueError) as exc:
            raise OllamaInvalidResponseError(str(exc)) from exc

    def _build_user_message(self, blocks: list[SubtitleBlock]) -> str:
        instructions: list[str] = []
        if self._cfg.grammar_correction:
            instructions.append("Fix grammar and capitalisation.")
        if self._cfg.punctuation:
            instructions.append("Fix punctuation.")
        if self._cfg.filler_word_removal:
            instructions.append("Remove filler words (um, uh, like, you know).")

        instr = " ".join(instructions) or "Improve subtitle text quality."
        items = [{"index": b.index, "text": b.text} for b in blocks]
        return f"{instr}\n\n{json.dumps(items, ensure_ascii=False)}"

    @staticmethod
    def _apply_response(blocks: list[SubtitleBlock], response_text: str) -> None:
        """Parse LLM JSON response and update matching blocks."""
        # Strip markdown fences if present
        text = response_text.strip()
        if text.startswith("```"):
            text = "\n".join(text.splitlines()[1:])
            text = text.rstrip("`").strip()

        try:
            items = json.loads(text)
            if not isinstance(items, list):
                raise ValueError("Expected a JSON array")
        except (json.JSONDecodeError, ValueError) as exc:
            raise OllamaInvalidResponseError(f"JSON parse error: {exc}") from exc

        index_map = {b.index: b for b in blocks}
        for item in items:
            try:
                idx = int(item["index"])
                new_text = str(item["text"]).strip()
            except (KeyError, TypeError, ValueError):
                continue
            if idx in index_map and new_text:
                index_map[idx].text = new_text


def _make_batches(blocks: list[SubtitleBlock], size: int) -> list[list[SubtitleBlock]]:
    return [blocks[i : i + size] for i in range(0, len(blocks), size)]
