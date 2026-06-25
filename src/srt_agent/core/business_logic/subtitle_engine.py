"""Converts a TranscriptionResult into a formatted SubtitleTrack."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.core.models.transcription import TranscriptionResult
from srt_agent.core.services.subtitle_formatter import SubtitleFormatter
from srt_agent.infrastructure.logging import get_logger

if TYPE_CHECKING:
    from srt_agent.config import SubtitleSettings
    from srt_agent.infrastructure.ollama_service import OllamaService

log = get_logger(__name__)


class SubtitleEngine:
    def __init__(
        self,
        subtitle_settings: SubtitleSettings,
        ollama_service: OllamaService | None = None,
    ) -> None:
        self._ollama = ollama_service
        self._formatter = SubtitleFormatter(
            max_line_length=subtitle_settings.max_line_length,
            max_lines=subtitle_settings.max_lines,
            min_duration_ms=subtitle_settings.min_duration_ms,
            gap_merge_ms=subtitle_settings.gap_merge_ms,
        )

    def build_track(
        self,
        result: TranscriptionResult,
        source_video: str = "",
        *,
        enhance: bool = True,
    ) -> SubtitleTrack:
        blocks = [
            SubtitleBlock(
                index=i,
                start_ms=seg.start_ms,
                end_ms=seg.end_ms,
                text=seg.text.strip(),
                confidence=max(0.0, min(1.0, math.exp(seg.confidence))),
            )
            for i, seg in enumerate(result.segments, start=1)
            if seg.text.strip() and seg.end_ms > seg.start_ms
        ]
        track = SubtitleTrack(blocks=blocks, language=result.language, source_video=source_video)
        track = self._formatter.format_track(track)

        if enhance and self._ollama is not None:
            track = self._ollama.enhance(track)

        log.info("Built %d subtitle blocks (lang=%s)", len(track.blocks), track.language)
        return track
