"""Unit tests for the system doctor utility."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from srt_agent.utils.doctor import (
    CheckStatus,
    DoctorReport,
    run_doctor,
    _check_python_version,
    _check_ffmpeg,
    _check_disk_space,
)


class TestDoctorReport:
    def test_all_ok(self) -> None:
        from srt_agent.utils.doctor import CheckResult
        report = DoctorReport(
            checks=[
                CheckResult("A", CheckStatus.OK, "fine"),
                CheckResult("B", CheckStatus.OK, "fine"),
            ]
        )
        assert report.all_ok is True
        assert not report.has_errors
        assert not report.has_warnings

    def test_has_error(self) -> None:
        from srt_agent.utils.doctor import CheckResult
        report = DoctorReport(
            checks=[CheckResult("X", CheckStatus.ERROR, "broken")]
        )
        assert report.has_errors is True
        assert report.all_ok is False

    def test_has_warning(self) -> None:
        from srt_agent.utils.doctor import CheckResult
        report = DoctorReport(
            checks=[CheckResult("X", CheckStatus.WARNING, "meh")]
        )
        assert report.has_warnings is True
        assert not report.has_errors


class TestIndividualChecks:
    def test_python_version_ok(self) -> None:
        result = _check_python_version()
        assert result.status == CheckStatus.OK

    def test_ffmpeg_missing(self) -> None:
        with patch("shutil.which", return_value=None):
            result = _check_ffmpeg()
        assert result.status == CheckStatus.ERROR
        assert "FFmpeg" in result.name

    def test_ffmpeg_found(self) -> None:
        with patch("shutil.which", return_value="/usr/local/bin/ffmpeg"):
            result = _check_ffmpeg()
        assert result.status == CheckStatus.OK

    def test_disk_space_check_runs(self) -> None:
        result = _check_disk_space()
        assert result.status in (CheckStatus.OK, CheckStatus.WARNING, CheckStatus.ERROR)


class TestRunDoctor:
    def test_run_without_network(self) -> None:
        report = run_doctor(include_network=False)
        assert len(report.checks) > 0
        # All checks have valid statuses
        for c in report.checks:
            assert c.status in CheckStatus

    def test_run_with_network_skips_gracefully(self) -> None:
        # Ollama is likely not running in CI — should be a WARNING, not ERROR
        report = run_doctor(include_network=True)
        ollama_check = next(
            (c for c in report.checks if c.name == "Ollama"), None
        )
        assert ollama_check is not None
        # Regardless of whether Ollama is up, the check should not ERROR
        assert ollama_check.status in (CheckStatus.OK, CheckStatus.WARNING)
