"""
Subtitle serialiser.

Converts a :class:`SubtitleTrack` to SRT, WebVTT, or ASS file content
and writes it to disk.
"""

from __future__ import annotations

from pathlib import Path

from srt_agent.constants import ASS_HEADER, VTT_HEADER
from srt_agent.core.models.subtitle import SubtitleTrack
from srt_agent.enums import SubtitleFormat
from srt_agent.exceptions import SubtitleGenerationError
from srt_agent.infrastructure.logging import get_logger

log = get_logger(__name__)


class SubtitleSerialiser:
    """Serialises a :class:`SubtitleTrack` to one or more subtitle files."""

    def write(
        self,
        track: SubtitleTrack,
        output_dir: Path,
        stem: str,
        formats: list[SubtitleFormat] | list[str],
        encoding: str = "utf-8",
    ) -> list[Path]:
        """
        Write subtitle files for every requested format.

        Args:
            track: The subtitle track to serialise.
            output_dir: Directory where files will be written.
            stem: Base filename without extension (e.g. ``"my_video"``).
            formats: List of :class:`SubtitleFormat` values or strings.
            encoding: File encoding (default UTF-8).

        Returns:
            List of :class:`Path` objects for each file written.

        Raises:
            SubtitleGenerationError: If serialisation fails.
        """
        if not track.blocks:
            raise SubtitleGenerationError("Cannot write subtitles: track has no blocks.")

        output_dir.mkdir(parents=True, exist_ok=True)
        written: list[Path] = []

        for fmt in formats:
            fmt_str = fmt.value if isinstance(fmt, SubtitleFormat) else str(fmt)
            try:
                content = self._render(track, fmt_str)
                path = output_dir / f"{stem}.{fmt_str}"
                path.write_text(content, encoding=encoding)
                written.append(path)
                log.info("Written: %s (%d blocks)", path.name, len(track.blocks))
            except Exception as exc:
                raise SubtitleGenerationError(
                    f"Failed to write {fmt_str}: {exc}"
                ) from exc

        return written

    def render_srt(self, track: SubtitleTrack) -> str:
        """Return the full SRT file content as a string."""
        return self._render(track, "srt")

    def render_vtt(self, track: SubtitleTrack) -> str:
        """Return the full WebVTT file content as a string."""
        return self._render(track, "vtt")

    def render_ass(self, track: SubtitleTrack) -> str:
        """Return the full ASS file content as a string."""
        return self._render(track, "ass")

    # ── Internal ─────────────────────────────────────────────────────────────

    def _render(self, track: SubtitleTrack, fmt: str) -> str:
        if fmt == "srt":
            return self._render_srt(track)
        if fmt == "vtt":
            return self._render_vtt(track)
        if fmt == "ass":
            return self._render_ass(track)
        raise SubtitleGenerationError(f"Unknown subtitle format: '{fmt}'")

    @staticmethod
    def _render_srt(track: SubtitleTrack) -> str:
        parts = [block.as_srt() for block in track.blocks]
        return "\n".join(parts)

    @staticmethod
    def _render_vtt(track: SubtitleTrack) -> str:
        parts = [block.as_vtt() for block in track.blocks]
        return VTT_HEADER + "\n".join(parts)

    @staticmethod
    def _render_ass(track: SubtitleTrack) -> str:
        events = "\n".join(block.as_ass_event() for block in track.blocks)
        return ASS_HEADER + events + "\n"
