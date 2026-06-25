"""
System dependency checker (doctor).

Verifies that all required external tools and libraries are available
and reports their status. Used both by the CLI `doctor` command and the
GUI startup screen.
"""

from __future__ import annotations

import platform
import shutil
import sys
from dataclasses import dataclass, field
from enum import Enum, auto
from importlib import import_module
from typing import Callable


class CheckStatus(Enum):
    OK = auto()
    WARNING = auto()
    ERROR = auto()


@dataclass
class CheckResult:
    name: str
    status: CheckStatus
    message: str
    fix_hint: str = ""


@dataclass
class DoctorReport:
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(c.status == CheckStatus.ERROR for c in self.checks)

    @property
    def has_warnings(self) -> bool:
        return any(c.status == CheckStatus.WARNING for c in self.checks)

    @property
    def all_ok(self) -> bool:
        return not self.has_errors and not self.has_warnings


def _check_python_version() -> CheckResult:
    ver = sys.version_info
    if ver >= (3, 12):
        return CheckResult("Python ≥ 3.12", CheckStatus.OK, f"{ver.major}.{ver.minor}.{ver.micro}")
    return CheckResult(
        "Python ≥ 3.12",
        CheckStatus.ERROR,
        f"Python {ver.major}.{ver.minor} found — 3.12+ required.",
        "Install Python 3.12+: https://python.org",
    )


def _check_ffmpeg() -> CheckResult:
    path = shutil.which("ffmpeg")
    if path:
        return CheckResult("FFmpeg", CheckStatus.OK, f"Found at {path}")
    return CheckResult(
        "FFmpeg",
        CheckStatus.ERROR,
        "FFmpeg not found on PATH.",
        "macOS: brew install ffmpeg | Linux: apt install ffmpeg | Windows: https://ffmpeg.org/download.html",
    )


def _check_import(
    module: str,
    display: str,
    warning_only: bool = False,
    fix: str = "",
) -> CheckResult:
    try:
        import_module(module)
        return CheckResult(display, CheckStatus.OK, f"Module '{module}' available.")
    except ImportError as exc:
        status = CheckStatus.WARNING if warning_only else CheckStatus.ERROR
        return CheckResult(display, status, str(exc), fix or f"pip install {module}")


def _check_pyside6() -> CheckResult:
    try:
        from PySide6 import __version__ as ver  # type: ignore[attr-defined]
        return CheckResult("PySide6", CheckStatus.OK, f"v{ver}")
    except ImportError as exc:
        return CheckResult(
            "PySide6",
            CheckStatus.ERROR,
            str(exc),
            "pip install PySide6",
        )


def _check_faster_whisper() -> CheckResult:
    try:
        from faster_whisper import __version__ as ver  # type: ignore[attr-defined]
        return CheckResult("faster-whisper", CheckStatus.OK, f"v{ver}")
    except ImportError as exc:
        return CheckResult(
            "faster-whisper",
            CheckStatus.ERROR,
            str(exc),
            "pip install faster-whisper",
        )


def _check_ollama_connectivity() -> CheckResult:
    """Non-blocking connectivity check — failure is a warning, not an error."""
    try:
        import httpx
        resp = httpx.get("http://localhost:11434/api/tags", timeout=3.0)
        if resp.status_code == 200:
            return CheckResult("Ollama", CheckStatus.OK, "Reachable at http://localhost:11434")
        return CheckResult(
            "Ollama",
            CheckStatus.WARNING,
            f"Ollama responded with HTTP {resp.status_code}.",
            "Start Ollama: ollama serve",
        )
    except Exception:
        return CheckResult(
            "Ollama",
            CheckStatus.WARNING,
            "Not reachable at http://localhost:11434 (enhancement disabled).",
            "Start Ollama: ollama serve",
        )


def _check_platform() -> CheckResult:
    sys_name = platform.system()
    machine = platform.machine()
    detail = f"{sys_name} {platform.release()} ({machine})"
    if sys_name == "Darwin" and machine == "arm64":
        return CheckResult("Platform", CheckStatus.OK, f"{detail} — Apple Silicon ✓")
    return CheckResult("Platform", CheckStatus.OK, detail)


def _check_disk_space() -> CheckResult:
    import shutil as _shutil
    from pathlib import Path
    stat = _shutil.disk_usage(Path.home())
    free_gb = stat.free / (1024 ** 3)
    if free_gb >= 5:
        return CheckResult("Disk Space", CheckStatus.OK, f"{free_gb:.1f} GB free")
    if free_gb >= 1:
        return CheckResult(
            "Disk Space",
            CheckStatus.WARNING,
            f"Only {free_gb:.1f} GB free — large model downloads may fail.",
        )
    return CheckResult(
        "Disk Space",
        CheckStatus.ERROR,
        f"Critical: only {free_gb:.2f} GB free.",
        "Free up disk space before processing.",
    )


def _check_sqlalchemy() -> CheckResult:
    return _check_import("sqlalchemy", "SQLAlchemy")


def _check_watchdog() -> CheckResult:
    return _check_import("watchdog", "Watchdog")


def _check_httpx() -> CheckResult:
    return _check_import("httpx", "httpx")


def _check_typer() -> CheckResult:
    return _check_import("typer", "Typer")


def _check_rich() -> CheckResult:
    return _check_import("rich", "Rich")


_CHECKS: list[Callable[[], CheckResult]] = [
    _check_python_version,
    _check_platform,
    _check_ffmpeg,
    _check_pyside6,
    _check_faster_whisper,
    _check_sqlalchemy,
    _check_watchdog,
    _check_httpx,
    _check_typer,
    _check_rich,
    _check_ollama_connectivity,
    _check_disk_space,
]


def run_doctor(include_network: bool = True) -> DoctorReport:
    """
    Execute all system checks and return a :class:`DoctorReport`.

    Args:
        include_network: If False, skip Ollama connectivity check
                         (useful in CI or offline environments).

    Returns:
        A :class:`DoctorReport` with all check results.
    """
    report = DoctorReport()
    for check_fn in _CHECKS:
        if not include_network and check_fn is _check_ollama_connectivity:
            continue
        result = check_fn()
        report.checks.append(result)
    return report
