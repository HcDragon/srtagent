"""
Subtitle validator.

Validates a :class:`SubtitleTrack` against professional subtitle standards
and returns a list of human-readable issues (empty list = valid).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from srt_agent.core.models.subtitle import SubtitleTrack
from srt_agent.infrastructure.logging import get_logger

log = get_logger(__name__)


@dataclass
class ValidationIssue:
    """A single subtitle validation finding."""

    block_index: int
    message: str
    severity: str = "error"   # "error" | "warning"

    def __str__(self) -> str:
        return f"[{self.severity.upper()}] Block {self.block_index}: {self.message}"


@dataclass
class ValidationReport:
    """Aggregated results of a subtitle validation run."""

    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "warning"]

    def __str__(self) -> str:
        if not self.issues:
            return "Validation passed with no issues."
        return "\n".join(str(i) for i in self.issues)


class SubtitleValidator:
    """
    Validates a :class:`SubtitleTrack` for correctness and formatting.

    Args:
        max_line_length: Maximum allowed characters per line.
        max_lines: Maximum lines per block.
        min_duration_ms: Minimum acceptable block duration.
        max_duration_ms: Maximum acceptable block duration.
    """

    def __init__(
        self,
        max_line_length: int = 42,
        max_lines: int = 2,
        min_duration_ms: int = 200,
        max_duration_ms: int = 10_000,
    ) -> None:
        self.max_line_length = max_line_length
        self.max_lines = max_lines
        self.min_duration_ms = min_duration_ms
        self.max_duration_ms = max_duration_ms

    def validate(self, track: SubtitleTrack) -> ValidationReport:
        """
        Run all validation checks on *track*.

        Args:
            track: The subtitle track to validate.

        Returns:
            A :class:`ValidationReport` with any issues found.
        """
        report = ValidationReport()

        if not track.blocks:
            report.issues.append(
                ValidationIssue(0, "Track has no subtitle blocks.", "error")
            )
            return report

        prev_end_ms = -1

        for block in track.blocks:
            idx = block.index

            # Empty text
            if not block.text.strip():
                report.issues.append(
                    ValidationIssue(idx, "Empty subtitle text.", "error")
                )

            # Timing sanity
            if block.end_ms <= block.start_ms:
                report.issues.append(
                    ValidationIssue(
                        idx,
                        f"end_ms ({block.end_ms}) ≤ start_ms ({block.start_ms}).",
                        "error",
                    )
                )

            # Overlap with previous block
            if block.start_ms < prev_end_ms:
                report.issues.append(
                    ValidationIssue(
                        idx,
                        f"Overlaps previous block (starts at {block.start_ms} ms, "
                        f"previous ends at {prev_end_ms} ms).",
                        "warning",
                    )
                )

            # Duration too short
            if block.duration_ms < self.min_duration_ms:
                report.issues.append(
                    ValidationIssue(
                        idx,
                        f"Duration {block.duration_ms} ms is below minimum {self.min_duration_ms} ms.",
                        "warning",
                    )
                )

            # Duration too long
            if block.duration_ms > self.max_duration_ms:
                report.issues.append(
                    ValidationIssue(
                        idx,
                        f"Duration {block.duration_ms} ms exceeds maximum {self.max_duration_ms} ms.",
                        "warning",
                    )
                )

            # Line count
            if block.line_count > self.max_lines:
                report.issues.append(
                    ValidationIssue(
                        idx,
                        f"Has {block.line_count} lines (max {self.max_lines}).",
                        "warning",
                    )
                )

            # Line length
            for line in block.lines:
                if len(line) > self.max_line_length:
                    report.issues.append(
                        ValidationIssue(
                            idx,
                            f"Line too long ({len(line)} chars): {line[:30]!r}…",
                            "warning",
                        )
                    )

            prev_end_ms = block.end_ms

        errors = len(report.errors)
        warnings = len(report.warnings)
        log.debug(
            "Validation: %d blocks, %d errors, %d warnings",
            len(track.blocks),
            errors,
            warnings,
        )
        return report
