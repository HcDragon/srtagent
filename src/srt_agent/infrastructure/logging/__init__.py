"""
Logging infrastructure.

Sets up:
  - Rich console handler (coloured, formatted)
  - RotatingFileHandler (optional, platform log dir)
  - A root `srt_agent` logger that all sub-modules use via getLogger(__name__)
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler

_console = Console(stderr=True)
_configured = False


def setup_logging(
    level: str = "INFO",
    log_to_file: bool = True,
    logs_dir: Path | None = None,
    max_bytes: int = 10 * 1024 * 1024,
    backup_count: int = 5,
) -> None:
    """
    Configure the root `srt_agent` logger.

    Safe to call multiple times — reconfigures on each call.

    Args:
        level: Logging level string (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_to_file: Whether to write logs to a rotating file.
        logs_dir: Directory for log files. Defaults to platform log dir.
        max_bytes: Maximum size per log file before rotation.
        backup_count: Number of rotated backup files to keep.
    """
    global _configured

    numeric_level = getattr(logging, level.upper(), logging.INFO)

    root_logger = logging.getLogger("srt_agent")
    root_logger.setLevel(numeric_level)

    # Remove stale handlers from previous calls
    for h in root_logger.handlers[:]:
        root_logger.removeHandler(h)
        h.close()

    # Rich console handler
    rich_handler = RichHandler(
        console=_console,
        show_time=True,
        show_level=True,
        show_path=False,
        rich_tracebacks=True,
        tracebacks_show_locals=False,
        markup=True,
    )
    rich_handler.setLevel(numeric_level)
    root_logger.addHandler(rich_handler)

    # Rotating file handler
    if log_to_file:
        if logs_dir is None:
            from platformdirs import user_log_dir
            from srt_agent.constants import APP_SLUG, ORGANIZATION, LOG_FILENAME
            logs_dir = Path(user_log_dir(APP_SLUG, ORGANIZATION))

        logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = logs_dir / "srt_agent.log"

        file_handler = logging.handlers.RotatingFileHandler(
            log_path,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(numeric_level)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)-40s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    # Silence noisy third-party loggers
    for noisy in ("httpx", "httpcore", "watchdog", "alembic.runtime"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    root_logger.propagate = False
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """
    Return a child logger under the `srt_agent` namespace.

    Args:
        name: Typically ``__name__`` of the calling module.

    Returns:
        A configured :class:`logging.Logger` instance.
    """
    if not _configured:
        setup_logging()
    return logging.getLogger(name)
