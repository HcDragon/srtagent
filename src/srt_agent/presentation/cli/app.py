"""SRT Agent command-line interface."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich import print as rprint

from srt_agent.utils.doctor import CheckStatus, run_doctor

cli = typer.Typer(
    name="srt-agent",
    help="[bold green]SRT Agent[/] — offline AI subtitle generation.",
    rich_markup_mode="rich",
    no_args_is_help=True,
)

console = Console()
err_console = Console(stderr=True, style="bold red")


# ── version ───────────────────────────────────────────────────────────────────

@cli.command()
def version() -> None:
    """Show the application version and exit."""
    from srt_agent import __version__
    rprint(f"[bold green]SRT Agent[/] v{__version__}")


# ── doctor ────────────────────────────────────────────────────────────────────

@cli.command()
def doctor(
    no_network: Annotated[
        bool, typer.Option("--no-network", help="Skip Ollama connectivity check.")
    ] = False,
) -> None:
    """Run system dependency checks and display a health report."""
    report = run_doctor(include_network=not no_network)

    table = Table(title="SRT Agent — System Health", show_lines=True)
    table.add_column("Check", style="bold cyan", no_wrap=True)
    table.add_column("Status", justify="center")
    table.add_column("Details")
    table.add_column("Fix", style="dim")

    status_styles = {
        CheckStatus.OK:      "[bold green]✓  OK[/]",
        CheckStatus.WARNING: "[bold yellow]⚠  WARN[/]",
        CheckStatus.ERROR:   "[bold red]✗  ERROR[/]",
    }
    for r in report.checks:
        table.add_row(r.name, status_styles[r.status], r.message, r.fix_hint)

    console.print(table)
    if report.has_errors:
        err_console.print("\n[ERROR] One or more critical checks failed.")
        raise typer.Exit(code=1)
    elif report.has_warnings:
        console.print("\n[yellow]Some warnings detected — non-critical.[/yellow]")


# ── config ────────────────────────────────────────────────────────────────────

@cli.command()
def config(
    show:     Annotated[bool, typer.Option("--show",     help="Print current configuration.")] = False,
    save:     Annotated[bool, typer.Option("--save",     help="Save defaults to user config file.")] = False,
    open_dir: Annotated[bool, typer.Option("--open-dir", help="Open the config directory.")] = False,
) -> None:
    """Inspect or manage the application configuration."""
    import json
    from srt_agent.config import get_settings
    settings = get_settings()

    if show:
        rprint(json.dumps(settings.model_dump(mode="json"), indent=2, default=str))
    elif save:
        rprint(f"[green]Configuration saved to:[/] {settings.save_user_config()}")
    elif open_dir:
        from platformdirs import user_config_dir
        from srt_agent.constants import APP_SLUG, ORGANIZATION
        d = Path(user_config_dir(APP_SLUG, ORGANIZATION))
        d.mkdir(parents=True, exist_ok=True)
        _open_in_file_manager(d)
        rprint(f"[green]Opened:[/] {d}")
    else:
        rprint("[yellow]Use --show, --save, or --open-dir.[/yellow]")


# ── process ───────────────────────────────────────────────────────────────────

@cli.command()
def process(
    video: Annotated[Path, typer.Argument(help="Video file to process.")],
    output: Annotated[Optional[Path], typer.Option("--output", "-o", help="Output directory.")] = None,
    model:  Annotated[Optional[str],  typer.Option("--model",  "-m", help="Whisper model size.")] = None,
    lang:   Annotated[Optional[str],  typer.Option("--lang",   "-l", help="Source language (BCP-47).")] = None,
    no_enhance: Annotated[bool, typer.Option("--no-enhance", help="Skip Ollama enhancement.")] = False,
    reveal: Annotated[bool, typer.Option("--reveal", help="Open output folder in Finder/Explorer when done.")] = False,
) -> None:
    """Process a single video file and generate subtitles."""
    from srt_agent.config import get_settings
    from srt_agent.core.models.job import ProcessingJob
    from srt_agent.core.business_logic.job_processor import JobProcessor

    if not video.exists():
        err_console.print(f"File not found: {video}")
        raise typer.Exit(code=1)

    settings = get_settings()
    if model:
        settings.transcription.model = _parse_whisper_model(model)
    if lang:
        settings.transcription.language = lang
    out_dir = output or settings.paths.output_dir

    job = ProcessingJob(
        video_path=video.resolve(),
        output_dir=out_dir,
        enable_enhancement=not no_enhance,
    )

    processor = _build_processor(settings)

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), TimeElapsedColumn()) as progress:
        task = progress.add_task(f"Processing [cyan]{video.name}[/]…", total=None)
        processor.process(job)
        progress.update(task, completed=True)

    if not job.output_files:
        err_console.print(f"[ERROR] {job.error_message}")
        raise typer.Exit(code=1)

    console.print()
    console.rule("[bold green]Subtitle files ready")
    srt_files = [f for f in job.output_files if f.suffix == ".srt"]
    for f in job.output_files:
        label = "[bold cyan]→ SRT[/]" if f.suffix == ".srt" else f"[dim]{f.suffix.upper()}[/]"
        console.print(f"  {label}  {f}")
    console.rule()

    if srt_files:
        console.print(f"\n[bold]DaVinci Resolve:[/] File → Import Subtitle → select the SRT above")

    if reveal:
        _open_in_file_manager(job.output_files[0].parent)


# ── batch ─────────────────────────────────────────────────────────────────────

@cli.command()
def batch(
    input_dir: Annotated[Path, typer.Argument(help="Directory containing video files.")],
    output:    Annotated[Optional[Path], typer.Option("--output", "-o")] = None,
    model:     Annotated[Optional[str],  typer.Option("--model",  "-m")] = None,
    lang:      Annotated[Optional[str],  typer.Option("--lang",   "-l")] = None,
    recursive: Annotated[bool, typer.Option("--recursive", "-r", help="Search subdirectories.")] = False,
    no_enhance: Annotated[bool, typer.Option("--no-enhance")] = False,
) -> None:
    """Process all video files in a directory."""
    from srt_agent.config import get_settings
    from srt_agent.constants import SUPPORTED_VIDEO_EXTENSIONS
    from srt_agent.core.models.job import ProcessingJob
    from srt_agent.core.business_logic.job_processor import JobProcessor

    if not input_dir.is_dir():
        err_console.print(f"Not a directory: {input_dir}")
        raise typer.Exit(code=1)

    settings = get_settings()
    if model:
        settings.transcription.model = _parse_whisper_model(model)
    if lang:
        settings.transcription.language = lang
    out_dir = output or settings.paths.output_dir

    glob = input_dir.rglob("*") if recursive else input_dir.glob("*")
    videos = [p for p in glob if p.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS]

    if not videos:
        rprint("[yellow]No supported video files found.[/yellow]")
        raise typer.Exit()

    rprint(f"Found [cyan]{len(videos)}[/] video(s) in [dim]{input_dir}[/]")
    processor = _build_processor(settings)
    passed = failed = 0

    with Progress(
        SpinnerColumn(),
        TextColumn("{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
    ) as progress:
        task = progress.add_task("Batch processing…", total=len(videos))
        for video in videos:
            job = ProcessingJob(
                video_path=video.resolve(),
                output_dir=out_dir,
                enable_enhancement=not no_enhance,
            )
            processor.process(job)
            if job.output_files:
                passed += 1
            else:
                failed += 1
                console.print(f"  [red]✗[/] {video.name}: {job.error_message}")
            progress.advance(task)

    rprint(f"\n[green]✓ {passed} succeeded[/]  [red]✗ {failed} failed[/]")
    if failed:
        raise typer.Exit(code=1)


# ── watch ─────────────────────────────────────────────────────────────────────

@cli.command()
def watch(
    directory: Annotated[Optional[Path], typer.Argument(help="Directory to watch.")] = None,
    output:    Annotated[Optional[Path], typer.Option("--output", "-o")] = None,
    recursive: Annotated[bool, typer.Option("--recursive", "-r")] = False,
    no_enhance: Annotated[bool, typer.Option("--no-enhance")] = False,
) -> None:
    """Watch a directory and auto-process new video files."""
    from srt_agent.config import get_settings
    from srt_agent.constants import SUPPORTED_VIDEO_EXTENSIONS
    from srt_agent.core.models.job import ProcessingJob
    from srt_agent.core.business_logic.job_processor import JobProcessor
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileCreatedEvent

    settings = get_settings()
    watch_dir = (directory or settings.paths.input_dir).resolve()
    out_dir   = output or settings.paths.output_dir
    watch_dir.mkdir(parents=True, exist_ok=True)

    processor = _build_processor(settings)

    class _Handler(FileSystemEventHandler):
        def on_created(self, event: FileCreatedEvent) -> None:  # type: ignore[override]
            if event.is_directory:
                return
            path = Path(str(event.src_path))
            if path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
                return
            rprint(f"[cyan]Detected:[/] {path.name}")
            job = ProcessingJob(
                video_path=path,
                output_dir=out_dir,
                enable_enhancement=not no_enhance,
            )
            processor.process(job)
            if job.output_files:
                rprint(f"[green]✓[/] {path.name} → {len(job.output_files)} file(s)")
            else:
                rprint(f"[red]✗[/] {path.name}: {job.error_message}")

    observer = Observer()
    observer.schedule(_Handler(), str(watch_dir), recursive=recursive)
    observer.start()
    rprint(f"[green]Watching[/] [dim]{watch_dir}[/]  (Ctrl+C to stop)")
    try:
        while observer.is_alive():
            observer.join(timeout=1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
    rprint("\n[yellow]Watcher stopped.[/yellow]")


# ── translate ─────────────────────────────────────────────────────────────────

@cli.command()
def translate(
    subtitle: Annotated[Path, typer.Argument(help="SRT or VTT file to translate.")],
    target:   Annotated[str,  typer.Option("--to", "-t", help="Target language code.")] = "en",
    output:   Annotated[Optional[Path], typer.Option("--output", "-o")] = None,
) -> None:
    """Translate an existing subtitle file via Ollama."""
    from srt_agent.config import get_settings
    from srt_agent.core.services.subtitle_parser import SubtitleParser
    from srt_agent.core.services.subtitle_serialiser import SubtitleSerialiser
    from srt_agent.infrastructure.ollama_service import OllamaService

    if not subtitle.exists():
        err_console.print(f"File not found: {subtitle}")
        raise typer.Exit(code=1)

    settings = get_settings()
    parser = SubtitleParser()
    track  = parser.parse_file(subtitle)

    settings.ollama.grammar_correction  = False
    settings.ollama.punctuation         = False
    settings.ollama.filler_word_removal = False
    settings.translation.target_language = target

    ollama = OllamaService(settings.ollama)
    if not ollama.is_available():
        err_console.print("Ollama is not reachable. Start Ollama first.")
        raise typer.Exit(code=1)

    rprint(f"Translating [cyan]{subtitle.name}[/] → [bold]{target}[/]…")
    track = ollama.enhance(track)

    out_path = output or subtitle.with_stem(f"{subtitle.stem}.{target}")
    SubtitleSerialiser().write(track, out_path.parent, out_path.stem, [subtitle.suffix.lstrip(".")])
    rprint(f"[green]✓[/] Written: [dim]{out_path}[/]")


# ── models ────────────────────────────────────────────────────────────────────

@cli.command()
def models() -> None:
    """List available Whisper models and their properties."""
    from srt_agent.constants import WHISPER_MODEL_INFO
    from srt_agent.config import get_settings
    current = get_settings().transcription.model.value

    table = Table(title="Whisper Models", show_lines=True)
    table.add_column("Model",  style="cyan",  no_wrap=True)
    table.add_column("Params", justify="right")
    table.add_column("Speed",  justify="right")
    table.add_column("VRAM",   justify="right")
    table.add_column("Active", justify="center")

    for name, info in WHISPER_MODEL_INFO.items():
        active = "[bold green]✓[/]" if name == current else ""
        table.add_row(name, info["params"], info["speed"], info["vram"], active)

    console.print(table)


# ── status ────────────────────────────────────────────────────────────────────

@cli.command()
def status() -> None:
    """Show current configuration summary and service status."""
    from srt_agent.config import get_settings
    import httpx

    s = get_settings()

    table = Table(title="SRT Agent Status", show_lines=False, box=None)
    table.add_column("Setting", style="bold cyan")
    table.add_column("Value")

    table.add_row("Whisper model",  s.transcription.model.value)
    table.add_row("Device",         s.transcription.device.value)
    table.add_row("Compute type",   s.transcription.compute_type.value)
    table.add_row("Output dir",     str(s.paths.output_dir))
    table.add_row("Ollama enabled", str(s.ollama.enabled))
    table.add_row("Ollama model",   s.ollama.model)

    try:
        resp = httpx.get(f"{s.ollama.base_url}/api/tags", timeout=3.0)
        ollama_ok = resp.status_code == 200
    except Exception:
        ollama_ok = False

    table.add_row("Ollama reachable", "[green]yes[/]" if ollama_ok else "[red]no[/]")
    console.print(table)


# ── clean ─────────────────────────────────────────────────────────────────────

@cli.command()
def clean(
    temp:  Annotated[bool, typer.Option("--temp",  help="Remove temp audio files.")] = False,
    logs:  Annotated[bool, typer.Option("--logs",  help="Remove log files.")] = False,
    all_:  Annotated[bool, typer.Option("--all",   help="Remove temp and logs.")] = False,
    yes:   Annotated[bool, typer.Option("--yes", "-y", help="Skip confirmation.")] = False,
) -> None:
    """Remove temporary files and/or logs."""
    from srt_agent.config import get_settings
    s = get_settings()

    targets: list[tuple[str, Path]] = []
    if temp or all_:
        targets.append(("temp audio", s.paths.temp_dir))
    if logs or all_:
        targets.append(("logs", s.paths.logs_dir))

    if not targets:
        rprint("[yellow]Specify --temp, --logs, or --all.[/yellow]")
        raise typer.Exit()

    for label, path in targets:
        rprint(f"Will delete [cyan]{label}[/]: [dim]{path}[/]")

    if not yes and not typer.confirm("Proceed?"):
        raise typer.Exit()

    import shutil
    for label, path in targets:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
            path.mkdir(parents=True, exist_ok=True)
            rprint(f"[green]✓[/] Cleared {label}")
        else:
            rprint(f"[dim]  {label} directory not found, skipping.[/dim]")


# ── logs ──────────────────────────────────────────────────────────────────────

@cli.command(name="logs")
def show_logs(
    lines: Annotated[int,  typer.Option("--lines", "-n", help="Number of lines to show.")] = 50,
    follow: Annotated[bool, typer.Option("--follow", "-f", help="Stream new log lines.")] = False,
) -> None:
    """Display or stream the application log file."""
    from srt_agent.config import get_settings
    from srt_agent.constants import LOG_FILENAME
    log_file = get_settings().paths.logs_dir / LOG_FILENAME

    if not log_file.exists():
        rprint("[yellow]No log file found yet.[/yellow]")
        raise typer.Exit()

    if follow:
        import time
        with open(log_file, encoding="utf-8", errors="replace") as fh:
            fh.seek(0, 2)  # seek to end
            rprint(f"[dim]Streaming {log_file} (Ctrl+C to stop)[/dim]")
            try:
                while True:
                    line = fh.readline()
                    if line:
                        console.print(line, end="")
                    else:
                        time.sleep(0.2)
            except KeyboardInterrupt:
                pass
    else:
        text = log_file.read_text(encoding="utf-8", errors="replace")
        tail = text.splitlines()[-lines:]
        for line in tail:
            console.print(line)


# ── Shared helpers ────────────────────────────────────────────────────────────

def _build_processor(settings: object) -> object:
    from srt_agent.config import Settings
    from srt_agent.core.business_logic.job_processor import JobProcessor
    from srt_agent.infrastructure.file_system.ffmpeg_service import FFmpegService
    from srt_agent.infrastructure.ollama_service import OllamaService
    from srt_agent.infrastructure.whisper_service import WhisperService
    assert isinstance(settings, Settings)
    ffmpeg  = FFmpegService()
    whisper = WhisperService(settings.transcription)
    ollama  = OllamaService(settings.ollama) if settings.ollama.enabled else None
    return JobProcessor(settings, ffmpeg, whisper, ollama)


def _parse_whisper_model(name: str) -> object:
    from srt_agent.enums import WhisperModel
    try:
        return WhisperModel(name)
    except ValueError:
        err_console.print(f"Unknown model '{name}'. Valid: {[m.value for m in WhisperModel]}")
        raise typer.Exit(code=1)


def _open_in_file_manager(path: Path) -> None:
    import subprocess, platform
    cmd = {"Darwin": "open", "Windows": "explorer"}.get(platform.system(), "xdg-open")
    subprocess.Popen([cmd, str(path)])
