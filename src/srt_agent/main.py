"""
Application entry points.

``gui_main()``  — launches the PySide6 desktop GUI
``cli_main()``  — delegates to the Typer CLI (defined in presentation/cli/)
``main()``      — auto-selects GUI when no CLI arguments are given
"""

from __future__ import annotations

import sys


def gui_main() -> None:
    """Bootstrap and launch the PySide6 GUI application."""
    # Import here to keep CLI startup fast
    from srt_agent.config import get_settings
    from srt_agent.infrastructure.logging import setup_logging

    settings = get_settings()
    settings.ensure_directories()

    setup_logging(
        level=settings.app.log_level.value,
        log_to_file=settings.app.log_to_file,
        logs_dir=settings.paths.logs_dir,
        max_bytes=settings.app.max_log_size_mb * 1024 * 1024,
        backup_count=settings.app.log_backup_count,
    )

    from srt_agent.infrastructure.logging import get_logger

    log = get_logger(__name__)
    log.info("Starting SRT Agent GUI v%s", settings.app.version)

    try:
        from PySide6.QtWidgets import QApplication  # type: ignore[import]
        from srt_agent.presentation.gui.app import SRTAgentApp
    except ImportError as exc:
        print(f"[ERROR] PySide6 is required for the GUI: {exc}", file=sys.stderr)
        print("Install it with:  pip install PySide6", file=sys.stderr)
        sys.exit(1)

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName(settings.app.name)
    qt_app.setApplicationVersion(settings.app.version)

    window = SRTAgentApp(settings=settings)
    window.show()

    sys.exit(qt_app.exec())


def cli_main() -> None:
    """Bootstrap and launch the Typer CLI application."""
    from srt_agent.config import get_settings
    from srt_agent.infrastructure.logging import setup_logging

    settings = get_settings()
    settings.ensure_directories()

    setup_logging(
        level=settings.app.log_level.value,
        log_to_file=settings.app.log_to_file,
        logs_dir=settings.paths.logs_dir,
        max_bytes=settings.app.max_log_size_mb * 1024 * 1024,
        backup_count=settings.app.log_backup_count,
    )

    from srt_agent.presentation.cli.app import cli

    cli()


def main() -> None:
    """
    Smart entry point:
      - With no arguments → launch GUI
      - With arguments   → delegate to CLI
    """
    if len(sys.argv) > 1:
        cli_main()
    else:
        gui_main()


if __name__ == "__main__":
    main()
