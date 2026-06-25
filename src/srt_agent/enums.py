"""Application-wide enumerations."""

from enum import Enum, auto


class WhisperModel(str, Enum):
    """Supported Faster-Whisper model sizes."""

    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE_V3 = "large-v3"
    LARGE_V3_TURBO = "large-v3-turbo"


class ComputeDevice(str, Enum):
    """Compute device for inference."""

    AUTO = "auto"
    CPU = "cpu"
    CUDA = "cuda"
    MPS = "mps"


class ComputeType(str, Enum):
    """Quantisation / compute type."""

    AUTO = "auto"
    INT8 = "int8"
    FLOAT16 = "float16"
    FLOAT32 = "float32"


class SubtitleFormat(str, Enum):
    """Supported subtitle output formats."""

    SRT = "srt"
    VTT = "vtt"
    ASS = "ass"


class VideoExtension(str, Enum):
    """Supported video input extensions."""

    MP4 = "mp4"
    MOV = "mov"
    MKV = "mkv"
    AVI = "avi"
    WEBM = "webm"


class JobStatus(str, Enum):
    """Processing job lifecycle states."""

    PENDING = "pending"
    QUEUED = "queued"
    EXTRACTING_AUDIO = "extracting_audio"
    TRANSCRIBING = "transcribing"
    ENHANCING = "enhancing"
    TRANSLATING = "translating"
    GENERATING_SUBTITLES = "generating_subtitles"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


class LogLevel(str, Enum):
    """Logging verbosity levels."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class AppTheme(str, Enum):
    """UI theme options."""

    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"


class TranslationLanguage(str, Enum):
    """Supported translation target languages (BCP-47 codes)."""

    ENGLISH = "en"
    HINDI = "hi"
    MARATHI = "mr"
    GUJARATI = "gu"
    TAMIL = "ta"
    TELUGU = "te"
    MALAYALAM = "ml"
    KANNADA = "kn"
    PUNJABI = "pa"
    BENGALI = "bn"
    JAPANESE = "ja"
    KOREAN = "ko"
    CHINESE_SIMPLIFIED = "zh-cn"
    CHINESE_TRADITIONAL = "zh-tw"
    SPANISH = "es"
    FRENCH = "fr"
    GERMAN = "de"
    PORTUGUESE = "pt"
    ARABIC = "ar"
    RUSSIAN = "ru"
    ITALIAN = "it"
    TURKISH = "tr"
    DUTCH = "nl"
    POLISH = "pl"
    SWEDISH = "sv"
    NORWEGIAN = "no"
    DANISH = "da"
    FINNISH = "fi"
    UKRAINIAN = "uk"
    VIETNAMESE = "vi"
    THAI = "th"
    INDONESIAN = "id"
    MALAY = "ms"
    SWAHILI = "sw"


class ErrorCode(str, Enum):
    """Structured error codes for programmatic error handling."""

    # FFmpeg
    FFMPEG_NOT_FOUND = "E001"
    FFMPEG_EXTRACTION_FAILED = "E002"
    # Video
    VIDEO_NOT_FOUND = "E010"
    VIDEO_CORRUPTED = "E011"
    VIDEO_UNSUPPORTED_FORMAT = "E012"
    # Whisper
    WHISPER_MODEL_NOT_FOUND = "E020"
    WHISPER_TRANSCRIPTION_FAILED = "E021"
    # Ollama
    OLLAMA_UNAVAILABLE = "E030"
    OLLAMA_TIMEOUT = "E031"
    OLLAMA_INVALID_RESPONSE = "E032"
    # Subtitle
    SUBTITLE_GENERATION_FAILED = "E040"
    SUBTITLE_VALIDATION_FAILED = "E041"
    # File System
    PERMISSION_DENIED = "E050"
    DISK_SPACE_INSUFFICIENT = "E051"
    OUTPUT_DIR_MISSING = "E052"
    DUPLICATE_FILENAME = "E053"
    # Database
    DATABASE_ERROR = "E060"
    # General
    UNKNOWN_ERROR = "E099"


class OllamaEnhancementMode(str, Enum):
    """What the LLM should do to subtitles."""

    GRAMMAR = "grammar"
    TRANSLATION = "translation"
    BOTH = "both"


class WatcherEvent(str, Enum):
    """File system watcher event types."""

    CREATED = auto()
    MODIFIED = auto()
    DELETED = auto()
    MOVED = auto()
