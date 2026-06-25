# Configuration Reference

All settings live in a TOML file. SRT Agent merges three layers in order:

1. `config/default.toml` (bundled, never edit this)
2. User config file (edit this)
3. Environment variables (highest priority)

## User config file location

| Platform | Path |
|---|---|
| macOS / Linux | `~/.config/srt-agent/settings.toml` |
| Windows | `%APPDATA%\srt-agent\settings.toml` |

Create or open it:

```bash
srt-agent config --open-dir   # opens the directory
srt-agent config --save        # writes current defaults to the file
```

---

## `[app]`

| Key | Default | Description |
|---|---|---|
| `theme` | `"dark"` | `"dark"` \| `"light"` \| `"system"` |
| `log_level` | `"INFO"` | `"DEBUG"` \| `"INFO"` \| `"WARNING"` \| `"ERROR"` |
| `log_to_file` | `true` | Write rotating log file to platform log dir |
| `max_log_size_mb` | `10` | Max size per log file before rotation |
| `log_backup_count` | `5` | Number of rotated backups to keep |

---

## `[paths]`

Leave any path empty to use the platform default (`~/Library/Application Support/srt-agent/…` on macOS).

| Key | Description |
|---|---|
| `input_dir` | Default input directory for `watch` and `batch` |
| `output_dir` | Default subtitle output directory |
| `temp_dir` | Temporary audio extraction directory |
| `models_dir` | Whisper model cache directory |
| `database_path` | SQLite job history database |

---

## `[transcription]`

| Key | Default | Description |
|---|---|---|
| `model` | `"base"` | Whisper model size (see [Models](../README.md#whisper-models)) |
| `device` | `"auto"` | `"auto"` \| `"cpu"` \| `"cuda"` \| `"mps"` |
| `compute_type` | `"auto"` | `"auto"` \| `"int8"` \| `"float16"` \| `"float32"` |
| `language` | `""` | BCP-47 code, empty = auto-detect |
| `beam_size` | `5` | Whisper beam search width (1–20) |
| `vad_filter` | `true` | Remove non-speech segments with VAD |
| `vad_threshold` | `0.5` | VAD sensitivity (0.0–1.0) |
| `word_timestamps` | `true` | Include per-word timestamps |
| `threads` | `4` | CPU inference threads |
| `chunk_length` | `30` | Audio chunk size in seconds |

`device = "auto"` resolves to `cpu` on Apple Silicon (faster-whisper uses CPU for MPS), `cuda` if CUDA is available, otherwise `cpu`.

---

## `[subtitle]`

| Key | Default | Description |
|---|---|---|
| `max_line_length` | `42` | Maximum characters per subtitle line |
| `max_lines` | `2` | Maximum lines per subtitle block |
| `min_duration_ms` | `800` | Merge blocks shorter than this |
| `gap_merge_ms` | `100` | Merge adjacent blocks with gap smaller than this |
| `formats` | `["srt","vtt","ass"]` | Output formats to generate |
| `encoding` | `"utf-8"` | Subtitle file encoding |

---

## `[ollama]`

| Key | Default | Description |
|---|---|---|
| `enabled` | `true` | Enable LLM enhancement |
| `base_url` | `"http://localhost:11434"` | Ollama server URL |
| `model` | `"qwen3:8b"` | Ollama model name |
| `timeout_seconds` | `120` | Request timeout |
| `batch_size` | `30` | Subtitle blocks per LLM request (20–50) |
| `max_retries` | `3` | Retries per batch on timeout |
| `grammar_correction` | `true` | Fix grammar and capitalisation |
| `punctuation` | `true` | Fix punctuation |
| `filler_word_removal` | `true` | Remove um, uh, like, you know |

Ollama is **optional** — if unavailable, processing continues without enhancement.

To pull the default model:
```bash
ollama pull qwen3:8b
```

---

## `[translation]`

| Key | Default | Description |
|---|---|---|
| `enabled` | `false` | Enable translation |
| `target_language` | `"en"` | BCP-47 target language code |
| `batch_size` | `30` | Blocks per translation request |

---

## `[watcher]`

| Key | Default | Description |
|---|---|---|
| `enabled` | `true` | Enable folder watcher in GUI |
| `recursive` | `false` | Watch subdirectories |
| `poll_interval_seconds` | `2.0` | File system poll interval |
| `debounce_seconds` | `3.0` | Wait after creation before processing |
| `video_extensions` | `["mp4","mov","mkv","avi","webm"]` | Extensions to watch for |

---

## `[processing]`

| Key | Default | Description |
|---|---|---|
| `max_concurrent_jobs` | `2` | Thread pool size |
| `retry_attempts` | `3` | Auto-retry failed jobs |
| `retry_delay_seconds` | `5` | Delay between retries |
| `delete_temp_on_success` | `true` | Remove temp WAV after completion |
| `skip_existing` | `true` | Skip if subtitle already exists |

---

## Environment variable overrides

Any setting can be overridden with an environment variable using double-underscore separators and the `SRT_AGENT__` prefix:

```bash
SRT_AGENT__TRANSCRIPTION__MODEL=large-v3
SRT_AGENT__TRANSCRIPTION__LANGUAGE=ja
SRT_AGENT__OLLAMA__ENABLED=false
SRT_AGENT__PROCESSING__MAX_CONCURRENT_JOBS=4
SRT_AGENT__APP__LOG_LEVEL=DEBUG
```
