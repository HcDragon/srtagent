"""Application-wide constants."""

from pathlib import Path

# ── Application identity ────────────────────────────────────────────────────
APP_NAME = "SRT Agent"
APP_SLUG = "srt-agent"
APP_VERSION = "1.0.0"
ORGANIZATION = "SRTAgent"

# ── Subtitle formatting ─────────────────────────────────────────────────────
MAX_LINE_LENGTH: int = 42          # characters per subtitle line
MAX_LINES: int = 2                 # maximum lines per subtitle block
MIN_SEGMENT_DURATION_MS: int = 800 # merge segments shorter than this (ms)
GAP_MERGE_MS: int = 100            # merge if gap between segments < this (ms)
MAX_SUBTITLE_DURATION_MS: int = 7_000  # split if longer than this

# ── SRT / VTT / ASS headers ────────────────────────────────────────────────
VTT_HEADER = "WEBVTT\n\n"

ASS_HEADER = """\
[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,48,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,1,2,10,10,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

# ── FFmpeg ──────────────────────────────────────────────────────────────────
FFMPEG_AUDIO_CODEC = "pcm_s16le"
FFMPEG_SAMPLE_RATE = 16_000        # Hz — required by Whisper
FFMPEG_CHANNELS = 1                # mono
FFMPEG_AUDIO_EXT = "wav"
FFMPEG_TIMEOUT_SECONDS = 600       # 10 minutes max for audio extraction

# ── Whisper ─────────────────────────────────────────────────────────────────
WHISPER_SUPPORTED_AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}
WHISPER_DEFAULT_BEAM_SIZE = 5
WHISPER_DEFAULT_CHUNK_LENGTH = 30  # seconds

# ── Ollama ──────────────────────────────────────────────────────────────────
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_DEFAULT_MODEL = "qwen3:8b"
OLLAMA_HEALTH_ENDPOINT = "/api/tags"
OLLAMA_GENERATE_ENDPOINT = "/api/chat"
OLLAMA_DEFAULT_TIMEOUT = 120       # seconds
OLLAMA_MIN_BATCH = 20
OLLAMA_MAX_BATCH = 50
OLLAMA_DEFAULT_BATCH = 30

# ── File watching ───────────────────────────────────────────────────────────
SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
WATCHER_DEBOUNCE_SECONDS = 3.0
WATCHER_POLL_INTERVAL = 2.0

# ── Database ────────────────────────────────────────────────────────────────
DB_FILENAME = "srt_agent.db"
DB_MIGRATIONS_DIR = Path(__file__).parent / "infrastructure" / "database" / "migrations"

# ── Logging ─────────────────────────────────────────────────────────────────
LOG_FILENAME = "srt_agent.log"
LOG_MAX_BYTES = 10 * 1024 * 1024   # 10 MB
LOG_BACKUP_COUNT = 5
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-35s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# ── Processing ──────────────────────────────────────────────────────────────
MAX_CONCURRENT_JOBS = 2
RETRY_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5
MIN_FREE_DISK_MB = 500             # refuse to process if disk < 500 MB free

# ── Translation language display names ─────────────────────────────────────
LANGUAGE_DISPLAY_NAMES: dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "mr": "Marathi",
    "gu": "Gujarati",
    "ta": "Tamil",
    "te": "Telugu",
    "ml": "Malayalam",
    "kn": "Kannada",
    "pa": "Punjabi",
    "bn": "Bengali",
    "ja": "Japanese",
    "ko": "Korean",
    "zh-cn": "Chinese (Simplified)",
    "zh-tw": "Chinese (Traditional)",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "ar": "Arabic",
    "ru": "Russian",
    "it": "Italian",
    "tr": "Turkish",
    "nl": "Dutch",
    "pl": "Polish",
    "sv": "Swedish",
    "no": "Norwegian",
    "da": "Danish",
    "fi": "Finnish",
    "uk": "Ukrainian",
    "vi": "Vietnamese",
    "th": "Thai",
    "id": "Indonesian",
    "ms": "Malay",
    "sw": "Swahili",
}

# ── Whisper model display info ──────────────────────────────────────────────
WHISPER_MODEL_INFO: dict[str, dict[str, str]] = {
    "tiny":           {"params": "39M",  "speed": "~32x", "vram": "~1 GB"},
    "base":           {"params": "74M",  "speed": "~16x", "vram": "~1 GB"},
    "small":          {"params": "244M", "speed": "~6x",  "vram": "~2 GB"},
    "medium":         {"params": "769M", "speed": "~2x",  "vram": "~5 GB"},
    "large-v3":       {"params": "1.5B", "speed": "~1x",  "vram": "~10 GB"},
    "large-v3-turbo": {"params": "809M", "speed": "~8x",  "vram": "~6 GB"},
}
