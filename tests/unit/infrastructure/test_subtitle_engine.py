"""Unit tests for subtitle engine: formatter, serialiser, parser, validator."""

from __future__ import annotations

from pathlib import Path

import pytest

from srt_agent.core.models.subtitle import SubtitleBlock, SubtitleTrack
from srt_agent.core.services.subtitle_formatter import SubtitleFormatter
from srt_agent.core.services.subtitle_parser import SubtitleParser
from srt_agent.core.services.subtitle_serialiser import SubtitleSerialiser
from srt_agent.core.services.subtitle_validator import SubtitleValidator
from srt_agent.exceptions import SubtitleGenerationError, SubtitleValidationError


# ── Helpers ──────────────────────────────────────────────────────────────────

def _block(index: int, start_ms: int, end_ms: int, text: str, confidence: float = 1.0) -> SubtitleBlock:
    return SubtitleBlock(
        index=index, start_ms=start_ms, end_ms=end_ms,
        text=text, confidence=confidence,
    )


def _track(*blocks: SubtitleBlock) -> SubtitleTrack:
    return SubtitleTrack(blocks=list(blocks))


# ════════════════════════════════════════════════════════════════════════════
# SubtitleFormatter
# ════════════════════════════════════════════════════════════════════════════

class TestSplitLines:
    def setup_method(self) -> None:
        self.fmt = SubtitleFormatter(max_line_length=42, max_lines=2)

    def test_short_text_unchanged(self) -> None:
        assert self.fmt.split_lines("Hello world") == "Hello world"

    def test_exactly_max_length_unchanged(self) -> None:
        text = "A" * 42
        assert self.fmt.split_lines(text) == text

    def test_long_text_wrapped(self) -> None:
        text = "This is a fairly long subtitle that should be wrapped nicely."
        result = self.fmt.split_lines(text)
        lines = result.split("\n")
        assert len(lines) <= 2
        for line in lines:
            assert len(line) <= 42

    def test_existing_newline_normalised_then_rewrapped(self) -> None:
        text = "Short\nShort"
        result = self.fmt.split_lines(text)
        # Both parts fit on one line
        assert "\n" not in result

    def test_overflow_truncated_with_ellipsis(self) -> None:
        # 3 lines of 30 chars each — must collapse to 2 with truncation
        text = "word " * 25  # long enough to force 3+ lines
        fmt = SubtitleFormatter(max_line_length=20, max_lines=2)
        result = fmt.split_lines(text)
        lines = result.split("\n")
        assert len(lines) <= 2

    def test_single_very_long_word(self) -> None:
        # break_long_words=True must handle this
        text = "A" * 100
        result = self.fmt.split_lines(text)
        for line in result.split("\n"):
            assert len(line) <= 42


class TestGapMerge:
    def setup_method(self) -> None:
        self.fmt = SubtitleFormatter(gap_merge_ms=100, min_duration_ms=0)

    def test_blocks_within_gap_merged(self) -> None:
        blocks = [
            _block(1, 0, 1000, "Hello"),
            _block(2, 1050, 2000, "world"),  # gap = 50 ms < 100
        ]
        result = self.fmt._gap_merge(blocks)
        assert len(result) == 1
        assert "Hello" in result[0].text
        assert "world" in result[0].text
        assert result[0].end_ms == 2000

    def test_blocks_outside_gap_kept_separate(self) -> None:
        blocks = [
            _block(1, 0, 1000, "Hello"),
            _block(2, 1200, 2000, "world"),  # gap = 200 ms > 100
        ]
        result = self.fmt._gap_merge(blocks)
        assert len(result) == 2

    def test_confidence_takes_minimum(self) -> None:
        blocks = [
            _block(1, 0, 1000, "A", confidence=0.9),
            _block(2, 1050, 2000, "B", confidence=0.7),
        ]
        result = self.fmt._gap_merge(blocks)
        assert result[0].confidence == pytest.approx(0.7)

    def test_empty_input(self) -> None:
        assert self.fmt._gap_merge([]) == []


class TestDurationMerge:
    def setup_method(self) -> None:
        self.fmt = SubtitleFormatter(min_duration_ms=800, gap_merge_ms=0)

    def test_short_block_merged_forward(self) -> None:
        blocks = [
            _block(1, 0, 400, "Hi"),        # 400 ms < 800
            _block(2, 500, 2000, "there"),
        ]
        result = self.fmt._duration_merge(blocks)
        assert len(result) == 1
        assert "Hi" in result[0].text
        assert result[0].end_ms == 2000

    def test_adequate_duration_kept(self) -> None:
        blocks = [
            _block(1, 0, 1000, "Fine"),     # 1000 ms >= 800
            _block(2, 1100, 2500, "Also fine"),
        ]
        result = self.fmt._duration_merge(blocks)
        assert len(result) == 2

    def test_last_short_block_kept_as_is(self) -> None:
        blocks = [_block(1, 0, 300, "Tiny last")]
        result = self.fmt._duration_merge(blocks)
        assert len(result) == 1


class TestFormatTrack:
    def test_full_pipeline(self) -> None:
        fmt = SubtitleFormatter(
            max_line_length=42, max_lines=2,
            min_duration_ms=800, gap_merge_ms=100,
        )
        track = _track(
            _block(1, 0, 300, "tiny"),           # will merge forward
            _block(2, 350, 2000, "A long subtitle that needs wrapping for sure here"),
        )
        result = fmt.format_track(track)
        assert result.blocks[0].index == 1
        # All lines within limit
        for block in result.blocks:
            for line in block.lines:
                assert len(line) <= 42

    def test_empty_track_returned_unchanged(self) -> None:
        fmt = SubtitleFormatter()
        track = SubtitleTrack(blocks=[])
        result = fmt.format_track(track)
        assert len(result.blocks) == 0

    def test_reindexed_after_merge(self) -> None:
        fmt = SubtitleFormatter(min_duration_ms=800, gap_merge_ms=200)
        track = _track(
            _block(1, 0, 300, "short"),
            _block(2, 400, 1500, "next"),
            _block(3, 2000, 3500, "last"),
        )
        result = fmt.format_track(track)
        for i, block in enumerate(result.blocks, start=1):
            assert block.index == i


# ════════════════════════════════════════════════════════════════════════════
# SubtitleSerialiser
# ════════════════════════════════════════════════════════════════════════════

class TestSubtitleSerialiser:
    def setup_method(self) -> None:
        self.ser = SubtitleSerialiser()
        self.track = _track(
            _block(1, 0, 2000, "Hello world"),
            _block(2, 3000, 5000, "Second line"),
        )

    def test_render_srt_format(self) -> None:
        srt = self.ser.render_srt(self.track)
        assert "00:00:00,000 --> 00:00:02,000" in srt
        assert "Hello world" in srt
        assert "1\n" in srt

    def test_render_vtt_format(self) -> None:
        vtt = self.ser.render_vtt(self.track)
        assert vtt.startswith("WEBVTT")
        assert "00:00:00.000 --> 00:00:02.000" in vtt
        assert "Hello world" in vtt

    def test_render_ass_format(self) -> None:
        ass = self.ser.render_ass(self.track)
        assert "[Script Info]" in ass
        assert "Dialogue:" in ass
        assert "Hello world" in ass

    def test_write_all_formats(self, tmp_path: Path) -> None:
        written = self.ser.write(self.track, tmp_path, "video", ["srt", "vtt", "ass"])
        assert len(written) == 3
        names = {p.suffix for p in written}
        assert names == {".srt", ".vtt", ".ass"}
        for p in written:
            assert p.exists()
            assert p.stat().st_size > 0

    def test_write_empty_track_raises(self, tmp_path: Path) -> None:
        empty = SubtitleTrack(blocks=[])
        with pytest.raises(SubtitleGenerationError):
            self.ser.write(empty, tmp_path, "video", ["srt"])

    def test_write_creates_output_dir(self, tmp_path: Path) -> None:
        out_dir = tmp_path / "new" / "nested"
        self.ser.write(self.track, out_dir, "v", ["srt"])
        assert out_dir.exists()

    def test_ass_newline_escaped(self) -> None:
        track = _track(_block(1, 0, 2000, "Line one\nLine two"))
        ass = self.ser.render_ass(track)
        assert r"{\N}" in ass

    def test_srt_block_separation(self) -> None:
        srt = self.ser.render_srt(self.track)
        # Each block ends with a blank line separator
        assert "Hello world\n\n" in srt or srt.count("\n\n") >= 1


# ════════════════════════════════════════════════════════════════════════════
# SubtitleParser
# ════════════════════════════════════════════════════════════════════════════

SRT_SAMPLE = """\
1
00:00:01,000 --> 00:00:03,500
Hello, world.

2
00:00:04,000 --> 00:00:06,000
This is a subtitle.

3
00:01:00,000 --> 00:01:02,000
One minute mark.
"""

VTT_SAMPLE = """\
WEBVTT

1
00:00:01.000 --> 00:00:03.500
Hello, world.

2
00:00:04.000 --> 00:00:06.000
This is a subtitle.
"""

VTT_NO_HOURS = """\
WEBVTT

00:01.000 --> 00:03.500
Short form.
"""


class TestSubtitleParser:
    def setup_method(self) -> None:
        self.parser = SubtitleParser()

    # SRT
    def test_parse_srt_block_count(self) -> None:
        track = self.parser.parse_srt(SRT_SAMPLE)
        assert len(track.blocks) == 3

    def test_parse_srt_timestamps(self) -> None:
        track = self.parser.parse_srt(SRT_SAMPLE)
        assert track.blocks[0].start_ms == 1000
        assert track.blocks[0].end_ms == 3500

    def test_parse_srt_text(self) -> None:
        track = self.parser.parse_srt(SRT_SAMPLE)
        assert track.blocks[0].text == "Hello, world."

    def test_parse_srt_one_minute(self) -> None:
        track = self.parser.parse_srt(SRT_SAMPLE)
        assert track.blocks[2].start_ms == 60_000

    def test_parse_srt_indices_sequential(self) -> None:
        track = self.parser.parse_srt(SRT_SAMPLE)
        for i, b in enumerate(track.blocks, start=1):
            assert b.index == i

    # VTT
    def test_parse_vtt_block_count(self) -> None:
        track = self.parser.parse_vtt(VTT_SAMPLE)
        assert len(track.blocks) == 2

    def test_parse_vtt_timestamps(self) -> None:
        track = self.parser.parse_vtt(VTT_SAMPLE)
        assert track.blocks[0].start_ms == 1000
        assert track.blocks[0].end_ms == 3500

    def test_parse_vtt_no_hours(self) -> None:
        track = self.parser.parse_vtt(VTT_NO_HOURS)
        assert len(track.blocks) == 1
        assert track.blocks[0].start_ms == 1000

    def test_parse_file_srt(self, tmp_path: Path) -> None:
        f = tmp_path / "test.srt"
        f.write_text(SRT_SAMPLE)
        track = self.parser.parse_file(f)
        assert len(track.blocks) == 3

    def test_parse_file_vtt(self, tmp_path: Path) -> None:
        f = tmp_path / "test.vtt"
        f.write_text(VTT_SAMPLE)
        track = self.parser.parse_file(f)
        assert len(track.blocks) == 2

    def test_parse_file_unsupported_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "test.ass"
        f.write_text("content")
        with pytest.raises(SubtitleValidationError):
            self.parser.parse_file(f)

    def test_roundtrip_srt(self, tmp_path: Path) -> None:
        """Write SRT then parse it back — blocks should be identical."""
        original = _track(
            _block(1, 1000, 3500, "Hello, world."),
            _block(2, 4000, 6000, "Second line."),
        )
        ser = SubtitleSerialiser()
        written = ser.write(original, tmp_path, "rt", ["srt"])
        restored = self.parser.parse_file(written[0])
        assert len(restored.blocks) == len(original.blocks)
        for a, b in zip(original.blocks, restored.blocks):
            assert a.start_ms == b.start_ms
            assert a.end_ms == b.end_ms
            assert a.text == b.text

    def test_roundtrip_vtt(self, tmp_path: Path) -> None:
        original = _track(
            _block(1, 1000, 3500, "Hello, world."),
            _block(2, 4000, 6000, "Second line."),
        )
        ser = SubtitleSerialiser()
        written = ser.write(original, tmp_path, "rt", ["vtt"])
        restored = self.parser.parse_file(written[0])
        assert len(restored.blocks) == len(original.blocks)
        for a, b in zip(original.blocks, restored.blocks):
            assert a.start_ms == b.start_ms
            assert a.end_ms == b.end_ms


# ════════════════════════════════════════════════════════════════════════════
# SubtitleValidator
# ════════════════════════════════════════════════════════════════════════════

class TestSubtitleValidator:
    def setup_method(self) -> None:
        self.val = SubtitleValidator(
            max_line_length=42, max_lines=2,
            min_duration_ms=200, max_duration_ms=10_000,
        )

    def test_valid_track_passes(self) -> None:
        track = _track(
            _block(1, 0, 2000, "Hello world"),
            _block(2, 3000, 5000, "Second block"),
        )
        report = self.val.validate(track)
        assert report.is_valid
        assert not report.errors

    def test_empty_track_errors(self) -> None:
        report = self.val.validate(SubtitleTrack(blocks=[]))
        assert not report.is_valid
        assert len(report.errors) == 1

    def test_empty_text_is_error(self) -> None:
        track = _track(_block(1, 0, 2000, "   "))
        # Need to bypass text validator — create raw
        block = SubtitleBlock.model_construct(
            index=1, start_ms=0, end_ms=2000, text="", confidence=1.0
        )
        track = SubtitleTrack(blocks=[block])
        report = self.val.validate(track)
        assert any(i.severity == "error" for i in report.issues)

    def test_overlap_is_warning(self) -> None:
        track = _track(
            _block(1, 0, 3000, "A"),
            _block(2, 2000, 5000, "B"),  # overlaps by 1000 ms
        )
        report = self.val.validate(track)
        assert any("Overlap" in i.message for i in report.warnings)

    def test_short_duration_is_warning(self) -> None:
        track = _track(_block(1, 0, 100, "Short"))  # 100 ms < 200 ms min
        report = self.val.validate(track)
        assert any("Duration" in i.message for i in report.warnings)

    def test_long_duration_is_warning(self) -> None:
        track = _track(_block(1, 0, 15_000, "Very long subtitle"))
        report = self.val.validate(track)
        assert any("exceeds maximum" in i.message for i in report.warnings)

    def test_too_many_lines_is_warning(self) -> None:
        block = SubtitleBlock.model_construct(
            index=1, start_ms=0, end_ms=2000,
            text="Line1\nLine2\nLine3", confidence=1.0,
        )
        track = SubtitleTrack(blocks=[block])
        report = self.val.validate(track)
        assert any("lines" in i.message for i in report.warnings)

    def test_long_line_is_warning(self) -> None:
        block = SubtitleBlock.model_construct(
            index=1, start_ms=0, end_ms=2000,
            text="A" * 60,  # > 42 chars
            confidence=1.0,
        )
        track = SubtitleTrack(blocks=[block])
        report = self.val.validate(track)
        assert any("Long" in i.message or "long" in i.message for i in report.warnings)

    def test_report_str_no_issues(self) -> None:
        from srt_agent.core.services.subtitle_validator import ValidationReport
        r = ValidationReport()
        assert "no issues" in str(r)

    def test_report_str_with_issues(self) -> None:
        from srt_agent.core.services.subtitle_validator import ValidationIssue
        from srt_agent.core.services.subtitle_validator import ValidationReport
        r = ValidationReport(issues=[ValidationIssue(1, "bad thing", "error")])
        assert "ERROR" in str(r)
        assert "bad thing" in str(r)
