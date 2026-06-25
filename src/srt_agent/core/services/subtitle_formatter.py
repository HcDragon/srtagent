"""
Subtitle formatter.

Responsibilities:
  - Split long text into at most MAX_LINES lines of at most MAX_LINE_LENGTH chars
  - Merge subtitle segments that are too short (< min_duration_ms)
  - Merge adjacent segments whose gap is smaller than gap_merge_ms
  - Apply both operations to a full SubtitleTrack
"""

from __future__ import annotations

import textwrap

from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.infrastructure.logging import get_logger

log = get_logger(__name__)


class SubtitleFormatter:
    """
    Formats a :class:`SubtitleTrack` to meet professional subtitle standards.

    Args:
        max_line_length: Maximum characters per line (default 42).
        max_lines: Maximum lines per subtitle block (default 2).
        min_duration_ms: Merge blocks shorter than this (default 800 ms).
        gap_merge_ms: Merge adjacent blocks with gap smaller than this (default 100 ms).
    """

    def __init__(
        self,
        max_line_length: int = 42,
        max_lines: int = 2,
        min_duration_ms: int = 800,
        gap_merge_ms: int = 100,
    ) -> None:
        self.max_line_length = max_line_length
        self.max_lines = max_lines
        self.min_duration_ms = min_duration_ms
        self.gap_merge_ms = gap_merge_ms

    def format_track(self, track: SubtitleTrack) -> SubtitleTrack:
        """
        Apply full formatting pipeline to *track* and return it (mutated in-place).

        Pipeline:
          1. Merge tiny / close segments
          2. Split long lines on each block
          3. Renumber

        Args:
            track: The subtitle track to format.

        Returns:
            The same track object, formatted and reindexed.
        """
        if not track.blocks:
            return track

        track.blocks = self._merge_segments(track.blocks)
        for block in track.blocks:
            block.text = self.split_lines(block.text)
        track.reindex()
        log.debug("Formatted track: %d blocks", len(track.blocks))
        return track

    def split_lines(self, text: str) -> str:
        """
        Wrap *text* to fit within max_line_length × max_lines.

        Strategy:
          - If text fits on one line → return as-is
          - Otherwise wrap at word boundaries, keeping at most max_lines lines
          - Prefer a balanced split (roughly equal line lengths)

        Args:
            text: Raw subtitle text (may already contain newlines).

        Returns:
            Formatted text with ``\\n`` line separators.
        """
        # Normalise existing newlines to spaces for re-wrapping
        flat = " ".join(text.splitlines()).strip()

        if len(flat) <= self.max_line_length:
            return flat

        # textwrap to max_line_length
        wrapped = textwrap.wrap(
            flat,
            width=self.max_line_length,
            break_long_words=True,
            break_on_hyphens=True,
        )

        if len(wrapped) <= self.max_lines:
            return "\n".join(wrapped)

        # More than max_lines — keep first (max_lines - 1) and
        # concatenate remainder into the last line, truncated
        lines = wrapped[: self.max_lines - 1]
        remainder = " ".join(wrapped[self.max_lines - 1 :])
        if len(remainder) > self.max_line_length:
            remainder = remainder[: self.max_line_length - 1] + "…"
        lines.append(remainder)
        return "\n".join(lines)

    def _merge_segments(self, blocks: list[SubtitleBlock]) -> list[SubtitleBlock]:
        """
        Merge blocks that are too short or too close together.

        Two passes:
          Pass 1 — gap merge: if gap between block[i] and block[i+1] < gap_merge_ms,
                              append block[i+1] text to block[i] and extend end_ms.
          Pass 2 — duration merge: if block[i].duration_ms < min_duration_ms,
                              merge it forward into block[i+1] (or backward if last).
        """
        blocks = self._gap_merge(blocks)
        blocks = self._duration_merge(blocks)
        return blocks

    def _gap_merge(self, blocks: list[SubtitleBlock]) -> list[SubtitleBlock]:
        if not blocks:
            return blocks
        merged: list[SubtitleBlock] = [blocks[0].model_copy()]
        for cur in blocks[1:]:
            prev = merged[-1]
            gap = cur.start_ms - prev.end_ms
            if gap < self.gap_merge_ms:
                prev.text = prev.text.rstrip() + " " + cur.text.lstrip()
                prev.end_ms = cur.end_ms
                prev.confidence = min(prev.confidence, cur.confidence)
            else:
                merged.append(cur.model_copy())
        return merged

    def _duration_merge(self, blocks: list[SubtitleBlock]) -> list[SubtitleBlock]:
        if not blocks:
            return blocks
        result: list[SubtitleBlock] = []
        i = 0
        while i < len(blocks):
            block = blocks[i].model_copy()
            # Merge forward while current block is too short and a next exists
            while block.duration_ms < self.min_duration_ms and i + 1 < len(blocks):
                i += 1
                nxt = blocks[i]
                block.text = block.text.rstrip() + " " + nxt.text.lstrip()
                block.end_ms = nxt.end_ms
                block.confidence = min(block.confidence, nxt.confidence)
            result.append(block)
            i += 1
        return result
