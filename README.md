# SRT Agent

Enterprise-grade offline AI subtitle generation agent for macOS (Apple Silicon), Windows, and Linux.

Transcribes video audio with [faster-whisper](https://github.com/SYSTRAN/faster-whisper), optionally enhances subtitles via a local [Ollama](https://ollama.com) LLM, and exports SRT / VTT / ASS files — **no cloud, no API keys, fully private**.

---

## Features

- **Offline transcription** — faster-whisper (Whisper large-v3 / turbo) runs entirely on-device
- **LLM enhancement** — grammar, punctuation, and filler-word cleanup via Ollama
- **Three output formats** — SRT, WebVTT, ASS with full subtitle formatting pipeline
- **Desktop GUI** — PySide6 drag-and-drop interface with live progress and subtitle preview
- **CLI** — full-featured command line for scripting and automation
- **Folder watcher** — auto-processes videos dropped into a watched directory
- **Multi-platform** — macOS (Apple Silicon & Intel), Windows, Linux

---

## Quick Start

```bash
# 1. Create and activate a virtual environment
python -m venv .venv && source .venv/bin/activate   # macOS/Linux
python -m venv .venv && .venv\Scripts\activate       # Windows

# 2. Install
pip install -e ".[dev]"

# 3. Verify dependencies
srt-agent doctor

# 4. Launch GUI
srt-agent-gui

# 5. Or process a video from the CLI
srt-agent process my_video.mp4
```

### Prerequisites

| Dependency | Install |
|---|---|
| Python 3.12+ | [python.org](https://www.python.org) |
| FFmpeg | `brew install ffmpeg` / `apt install ffmpeg` / [ffmpeg.org](https://ffmpeg.org) |
| Ollama (optional) | [ollama.com](https://ollama.com) — `ollama pull qwen3:8b` |

---

## Installation

```bash
# Production only
pip install -e .

# With dev/test tools
pip install -e ".[dev]"
```

---

## CLI Reference

### `srt-agent doctor`
Run system health checks (Python version, FFmpeg, PySide6, faster-whisper, Ollama, disk space).

```bash
srt-agent doctor
srt-agent doctor --no-network    # skip Ollama connectivity check
```

### `srt-agent process <video>`
Process a single video file.

```bash
srt-agent process lecture.mp4
srt-agent process lecture.mp4 --output ./subs
srt-agent process lecture.mp4 --model large-v3 --lang ja
srt-agent process lecture.mp4 --no-enhance
```

| Option | Description |
|---|---|
| `--output / -o` | Output directory (default: configured output dir) |
| `--model / -m` | Whisper model: `tiny` `base` `small` `medium` `large-v3` `large-v3-turbo` |
| `--lang / -l` | Source language BCP-47 code (default: auto-detect) |
| `--no-enhance` | Skip Ollama enhancement |

### `srt-agent batch <dir>`
Process all videos in a directory.

```bash
srt-agent batch ./videos
srt-agent batch ./videos --output ./subs --recursive
srt-agent batch ./videos --model small --no-enhance
```

Supported video extensions: `.mp4` `.mov` `.mkv` `.avi` `.webm`

### `srt-agent watch [dir]`
Watch a directory and auto-process any new video file dropped into it.

```bash
srt-agent watch                  # watches configured input dir
srt-agent watch ~/Downloads
srt-agent watch ~/Downloads --recursive
```

Press `Ctrl+C` to stop.

### `srt-agent translate <file>`
Translate an existing subtitle file via Ollama.

```bash
srt-agent translate movie.srt --to hi
srt-agent translate movie.srt --to ja --output movie.ja.srt
```

### `srt-agent models`
List all Whisper models with parameters, speed, and VRAM requirements. Shows which model is currently active.

### `srt-agent status`
Print the current configuration and live Ollama reachability.

### `srt-agent config`

```bash
srt-agent config --show       # print full config as JSON
srt-agent config --save       # write current settings to user config file
srt-agent config --open-dir   # open config directory in Finder/Explorer
```

### `srt-agent clean`

```bash
srt-agent clean --temp        # remove temp audio files
srt-agent clean --logs        # remove log files
srt-agent clean --all --yes   # remove both without confirmation
```

### `srt-agent logs`

```bash
srt-agent logs                # tail last 50 lines
srt-agent logs -n 100         # tail last 100 lines
srt-agent logs --follow       # stream new lines (like tail -f)
```

---

## Configuration

Settings are resolved in this order (highest priority first):

1. Environment variables prefixed `SRT_AGENT__`
2. User config file: `~/.config/srt-agent/settings.toml` (macOS/Linux) or `%APPDATA%\srt-agent\settings.toml` (Windows)
3. Bundled defaults: `config/default.toml`

### Key settings

```toml
[transcription]
model = "base"          # tiny | base | small | medium | large-v3 | large-v3-turbo
device = "auto"         # auto | cpu | cuda | mps
language = ""           # "" = auto-detect

[ollama]
enabled = true
base_url = "http://localhost:11434"
model = "qwen3:8b"

[subtitle]
max_line_length = 42
max_lines = 2
formats = ["srt", "vtt", "ass"]

[processing]
max_concurrent_jobs = 2
delete_temp_on_success = true
```

Override any setting with an environment variable:

```bash
SRT_AGENT__TRANSCRIPTION__MODEL=large-v3 srt-agent process video.mp4
SRT_AGENT__OLLAMA__ENABLED=false srt-agent batch ./videos
```

---

## GUI

Launch with `srt-agent-gui` or just `srt-agent` (no arguments).

- **Drag & drop** video files onto the queue, or click **＋ Add Videos**
- Click **▶ Start** to begin processing all pending jobs
- Watch the stage pipeline and progress bar update live
- Completed jobs load their subtitle preview automatically (SRT / VTT / ASS tabs)
- **⚙ Settings** opens the full configuration dialog
- The Ollama status pill in the toolbar shows live connectivity

---

## Architecture

```
src/srt_agent/
├── core/
│   ├── business_logic/     # SubtitleEngine, JobProcessor (pipeline orchestration)
│   ├── models/             # ProcessingJob, SubtitleTrack, TranscriptionResult, VideoFile
│   └── services/           # SubtitleFormatter, SubtitleParser, SubtitleSerialiser, SubtitleValidator
├── infrastructure/
│   ├── database/           # SQLAlchemy JobRepository (SQLite job history)
│   ├── file_system/        # FFmpegService (audio extraction, video probe)
│   ├── logging/            # Rich + rotating file logging
│   ├── ollama_service.py   # LLM enhancement via Ollama HTTP API
│   └── whisper_service.py  # Transcription via faster-whisper
├── presentation/
│   ├── cli/                # Typer CLI (11 commands)
│   └── gui/                # PySide6 main window + widgets + job queue
├── config.py               # Pydantic Settings with TOML + env overlay
├── constants.py
├── enums.py
└── exceptions.py           # Typed exception hierarchy with ErrorCode
```

### Pipeline

```
Video file
    │
    ▼
FFmpegService.extract_audio()      → 16 kHz mono WAV
    │
    ▼
WhisperService.transcribe()        → TranscriptionResult (segments + language)
    │
    ▼
SubtitleEngine.build_track()
    ├── segments → SubtitleBlock list
    ├── SubtitleFormatter (merge, wrap lines)
    └── OllamaService.enhance()    → grammar / punctuation / filler cleanup
    │
    ▼
SubtitleSerialiser.write()         → .srt  .vtt  .ass
```

---

## Development

```bash
# Run tests
pytest

# Run with coverage report
pytest --cov=src/srt_agent --cov-report=term-missing

# Lint
ruff check src/ tests/

# Type check
mypy src/
```

### Test layout

```
tests/
├── unit/
│   ├── core/           # config, models, doctor, job processor
│   ├── infrastructure/ # ffmpeg, whisper, ollama, subtitle engine
│   ├── presentation/   # CLI commands
│   └── test_gaps.py    # main.py, logging, exception hierarchy
└── integration/
    └── test_database.py  # full SQLite round-trip tests
```

242 tests, 57% coverage (GUI excluded — requires a display).

---

## Whisper Models

| Model | Parameters | Speed | VRAM |
|---|---|---|---|
| tiny | 39M | ~32x | ~1 GB |
| base | 74M | ~16x | ~1 GB |
| small | 244M | ~6x | ~2 GB |
| medium | 769M | ~2x | ~5 GB |
| large-v3 | 1.5B | ~1x | ~10 GB |
| large-v3-turbo | 809M | ~8x | ~6 GB |

Speed is relative to real-time on an Apple M-series chip. Models are downloaded automatically on first use.

---

## License

MIT
