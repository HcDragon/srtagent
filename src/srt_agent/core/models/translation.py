"""Translation domain models."""

from __future__ import annotations

from pydantic import BaseModel, Field

from srt_agent.core.models.subtitle import SubtitleBlock


class TranslationRequest(BaseModel):
    """A batch of subtitle blocks to be translated."""

    model_config = {"frozen": True}

    blocks: tuple[SubtitleBlock, ...]
    source_language: str = ""
    target_language: str = "en"
    preserve_formatting: bool = True

    @property
    def block_count(self) -> int:
        return len(self.blocks)


class TranslationResult(BaseModel):
    """Translated subtitle blocks returned from the translation engine."""

    model_config = {"frozen": False}

    blocks: list[SubtitleBlock] = Field(default_factory=list)
    source_language: str = ""
    target_language: str = ""
    success: bool = True
    error_message: str | None = None

    @property
    def block_count(self) -> int:
        return len(self.blocks)
