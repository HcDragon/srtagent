# Architecture & Development Guide

## Project layout

```
srtagent/
├── config/
│   └── default.toml          # Bundled default settings
├── docs/
│   ├── architecture.md       # This file
│   └── configuration.md      # Settings reference
├── src/srt_agent/
│   ├── core/                 # Domain logic — no I/O, no frameworks
│   │   ├── business_logic/   # Pipeline orchestration
│   │   ├── models/           # Pydantic domain models
│   │   └── services/         # Subtitle formatting, parsing, serialising, validation
│   ├── infrastructure/       # All I/O and external services
│   │   ├── database/         # SQLAlchemy job history
│   │   ├── file_system/      # FFmpeg wrapper
│   │   ├── logging/          # Rich + rotating file handler
│   │   ├── ollama_service.py # Ollama HTTP client
│   │   └── whisper_service.py# faster-whisper wrapper
│   ├── presentation/
│   │   ├── cli/              # Typer commands
│   │   └── gui/              # PySide6 main window + widgets
│   ├── config.py             # Pydantic Settings (TOML + env overlay)
│   ├── constants.py
│   ├── enums.py
│   ├── exceptions.py
│   └── main.py               # Entry points: gui_main, cli_main, main
└── tests/
    ├── unit/
    └── integration/
```

---

## Core domain models

### `ProcessingJob` (`core/models/job.py`)
Represents one video-to-subtitle job. Tracks status through its lifecycle:
```
PENDING → QUEUED → EXTRACTING_AUDIO → TRANSCRIBING → ENHANCING → GENERATING_SUBTITLES → COMPLETED
                                                                                        → FAILED
                                                                                        → CANCELLED
```

Key methods: `mark_started()`, `mark_failed(code, msg)`, `mark_completed(files)`.

### `SubtitleTrack` / `SubtitleBlock` (`core/models/subtitle.py`)
`SubtitleTrack` is an ordered list of `SubtitleBlock`s. Each block has `index`, `start_ms`, `end_ms`, `text`, `confidence`. Blocks render themselves as SRT, VTT, or ASS via `as_srt()` / `as_vtt()` / `as_ass_event()`.

### `TranscriptionResult` / `TranscriptionSegment` (`core/models/transcription.py`)
Raw output from faster-whisper. `confidence` stores `avg_logprob` (≤ 0); the `SubtitleEngine` converts it to `[0, 1]` via `exp()`.

---

## Pipeline

```
JobProcessor.process(job)
    │
    ├── FFmpegService.extract_audio()     → temp WAV (16 kHz mono)
    │
    ├── WhisperService.transcribe()       → TranscriptionResult
    │
    ├── SubtitleEngine.build_track()
    │       ├── segments → SubtitleBlock list (filter empty / zero-duration)
    │       ├── SubtitleFormatter.format_track()
    │       │       ├── _gap_merge()       merge blocks with gap < gap_merge_ms
    │       │       ├── _duration_merge()  merge blocks shorter than min_duration_ms
    │       │       └── split_lines()      wrap to max_line_length × max_lines
    │       └── OllamaService.enhance()   batched LLM grammar/punctuation pass
    │
    └── SubtitleSerialiser.write()        → .srt  .vtt  .ass files
```

Errors are caught as `SRTAgentError` subclasses and stored on the job; unexpected exceptions propagate.

---

## Infrastructure services

### `FFmpegService`
- `probe(path)` → `VideoProbeResult` (duration, codecs, streams)
- `extract_audio(src, dst)` → WAV file at 16 kHz mono
- Raises typed exceptions: `VideoNotFoundError`, `FFmpegExtractionError`, `InsufficientDiskSpaceError`

### `WhisperService`
- Lazy-loads the faster-whisper model on first `transcribe()` call
- `unload()` releases model memory
- Settings: model size, device, compute type, beam size, VAD, threads

### `OllamaService`
- `is_available()` — quick HEAD check against `/api/tags`
- `enhance(track)` — batches blocks, sends to `/api/chat`, applies results in-place
- Gracefully skips on unavailability or timeout; originals are preserved

### `JobRepository` (`infrastructure/database/`)
SQLite-backed store for job history.

```python
repo = JobRepository(settings.paths.database_path)
repo.save(job)           # insert or update
repo.get(job_id)         # → ProcessingJob | None
repo.all(limit=200)      # newest first
repo.by_status(status)   # filter by JobStatus
repo.delete(job_id)      # → bool
repo.count()
```

---

## GUI architecture

```
SRTAgentApp (QMainWindow)
├── JobQueue (QObject)
│   └── QThreadPool  ─── _JobRunnable (QRunnable) × N
│                              └── JobProcessor.process()
├── VideoQueueWidget    — drag-drop table, add/remove/clear
├── ProcessingProgressPanel — stage pipeline + progress bar
├── SubtitlePreviewWidget  — SRT/VTT/ASS tabs with syntax highlighting
├── LogViewerWidget    — live log stream via Qt logging handler
├── OllamaStatusWidget — background ping, online/offline pill
└── SettingsDialog     — tabbed config editor
```

`JobQueue` submits jobs to `QThreadPool`. Each `_JobRunnable` emits `completed` when done; signals are forwarded to `SRTAgentApp` slots which update the widgets on the GUI thread.

---

## Exception hierarchy

```
SRTAgentError (base, carries ErrorCode + recoverable flag)
├── FFmpegNotFoundError          E001
├── FFmpegExtractionError        E002  recoverable
├── VideoNotFoundError           E010
├── VideoCorruptedError          E011
├── UnsupportedVideoFormatError  E012
├── WhisperModelNotFoundError    E020  recoverable
├── WhisperTranscriptionError    E021  recoverable
├── OllamaUnavailableError       E030  recoverable
├── OllamaTimeoutError           E031  recoverable
├── OllamaInvalidResponseError   E032  recoverable
├── SubtitleGenerationError      E040
├── SubtitleValidationError      E041
├── PermissionDeniedError        E050
├── InsufficientDiskSpaceError   E051
├── DuplicateFilenameError       E053
└── DatabaseError                E060
```

---

## Testing

```bash
pytest                          # all tests
pytest tests/unit/              # unit tests only
pytest tests/integration/       # integration tests only
pytest --cov=src/srt_agent --cov-report=html   # HTML coverage report
```

### Test layout

| Path | What it covers |
|---|---|
| `tests/unit/core/test_models.py` | All domain models and timestamp helpers |
| `tests/unit/core/test_config.py` | Settings, deep-merge, env overrides, exceptions |
| `tests/unit/core/test_doctor.py` | System health checks |
| `tests/unit/core/test_job_processor.py` | SubtitleEngine + JobProcessor (all mocked) |
| `tests/unit/infrastructure/test_ffmpeg_service.py` | FFmpegService (subprocess mocked) |
| `tests/unit/infrastructure/test_whisper_service.py` | WhisperService (faster-whisper mocked) |
| `tests/unit/infrastructure/test_ollama_service.py` | OllamaService (httpx mocked) |
| `tests/unit/infrastructure/test_subtitle_engine.py` | Formatter, serialiser, parser, validator |
| `tests/unit/presentation/test_cli.py` | All 11 CLI commands via CliRunner |
| `tests/unit/test_gaps.py` | main.py, logging, exception hierarchy, parser edge cases |
| `tests/integration/test_database.py` | JobRepository — full SQLite round-trips |

---

## Adding a new output format

1. Add the format to `SubtitleFormat` in `enums.py`
2. Add a render method to `SubtitleBlock` (e.g. `as_myformat()`)
3. Add a `_render_myformat()` branch in `SubtitleSerialiser._render()`
4. Update `config/default.toml` and `SubtitleSettings.formats`

## Adding a new CLI command

```python
@cli.command()
def mycommand(...) -> None:
    """One-line description shown in --help."""
    ...
```

Add it to `presentation/cli/app.py`. Tests go in `tests/unit/presentation/test_cli.py` using the shared `runner = CliRunner()`.
