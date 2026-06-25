"""
Subtitle parser.

Parses SRT and WebVTT files into a :class:`SubtitleTrack`.
Used for re-loading existing subtitles (e.g. for translation or re-export).
"""

from __future__ import annotations

import re
from pathlib import Path

from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.exceptions import SubtitleValidationError
from srt_agent.infrastructure.logging import get_logger

log = get_logger(__name__)

# SRT timestamp:  00:00:01,234
_SRT_TS = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2}),(\d{3})"
)
# VTT timestamp:  00:00:01.234  (hours optional)
_VTT_TS = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{3})"
)


class SubtitleParser:
    """Parses SRT / WebVTT content into :class:`SubtitleTrack` objects."""

    def parse_file(self, path: Path, encoding: str = "utf-8") -> SubtitleTrack:
        """
        Parse a subtitle file by detecting its format from the extension.

        Args:
            path: Path to the .srt or .vtt file.
            encoding: File encoding (default UTF-8).

        Returns:
            Populated :class:`SubtitleTrack`.

        Raises:
            SubtitleValidationError: Unsupported format or parse failure.
        """
        ext = path.suffix.lower()
        text = path.read_text(encoding=encoding, errors="replace")
        if ext == ".srt":
            track = self.parse_srt(text)
        elif ext == ".vtt":
            track = self.parse_vtt(text)
        else:
            raise SubtitleValidationError(
                f"Cannot parse subtitle format: '{ext}'. Supported: .srt, .vtt"
            )
        track.source_video = path.stem
        log.debug("Parsed %s: %d blocks", path.name, len(track.blocks))
        return track

    def parse_srt(self, content: str) -> SubtitleTrack:
        """
        Parse raw SRT content.

        Args:
            content: Full .srt file content as a string.

        Returns:
            :class:`SubtitleTrack` with all parsed blocks.
        """
        blocks: list[SubtitleBlock] = []
        # Split on blank-line boundaries
        for chunk in re.split(r"\n\s*\n", content.strip()):
            lines = chunk.strip().splitlines()
            if len(lines) < 2:
                continue
            # Line 0: index (optional, we ignore and reindex)
            # Line 1: timestamp
            # Lines 2+: text
            ts_line_idx = 0
            for i, line in enumerate(lines):
                if _SRT_TS.search(line):
                    ts_line_idx = i
                    break
            m = _SRT_TS.search(lines[ts_line_idx])
            if not m:
                continue
            start_ms = _srt_groups_to_ms(m.group(1), m.group(2), m.group(3), m.group(4))
            end_ms = _srt_groups_to_ms(m.group(5), m.group(6), m.group(7), m.group(8))
            text = "\n".join(lines[ts_line_idx + 1 :]).strip()
            if not text or end_ms <= start_ms:
                continue
            blocks.append(
                SubtitleBlock(
                    index=len(blocks) + 1,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=text,
                )
            )
        return SubtitleTrack(blocks=blocks)

    def parse_vtt(self, content: str) -> SubtitleTrack:
        """
        Parse raw WebVTT content.

        Args:
            content: Full .vtt file content as a string.

        Returns:
            :class:`SubtitleTrack` with all parsed blocks.
        """
        blocks: list[SubtitleBlock] = []
        # Strip WEBVTT header and NOTE blocks
        body = re.sub(r"^WEBVTT.*?\n", "", content, count=1).strip()
        body = re.sub(r"NOTE[^\n]*\n.*?(?=\n\n|\Z)", "", body, flags=re.DOTALL)

        for chunk in re.split(r"\n\s*\n", body.strip()):
            lines = chunk.strip().splitlines()
            if not lines:
                continue
            # Find the timestamp line
            ts_line_idx = None
            for i, line in enumerate(lines):
                if _VTT_TS.search(line):
                    ts_line_idx = i
                    break
            if ts_line_idx is None:
                continue
            m = _VTT_TS.search(lines[ts_line_idx])
            if not m:
                continue
            start_ms = _vtt_groups_to_ms(m.group(1), m.group(2), m.group(3), m.group(4))
            end_ms = _vtt_groups_to_ms(m.group(5), m.group(6), m.group(7), m.group(8))
            text = "\n".join(lines[ts_line_idx + 1 :]).strip()
            if not text or end_ms <= start_ms:
                continue
            blocks.append(
                SubtitleBlock(
                    index=len(blocks) + 1,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=text,
                )
            )
        return SubtitleTrack(blocks=blocks)


# ── Timestamp conversion helpers ─────────────────────────────────────────────

def _srt_groups_to_ms(h: str, m: str, s: str, ms: str) -> int:
    return int(h) * 3_600_000 + int(m) * 60_000 + int(s) * 1_000 + int(ms)


def _vtt_groups_to_ms(h: str | None, m: str, s: str, ms: str) -> int:
    return (int(h) if h else 0) * 3_600_000 + int(m) * 60_000 + int(s) * 1_000 + int(ms)
