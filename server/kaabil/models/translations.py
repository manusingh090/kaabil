from datetime import datetime
from typing import ClassVar

from pydantic import Field

from kaabil.models.base import Document
from kaabil.shared.common import Lang, utcnow


class TextTranslation(Document):
    """One English text shown to a reader (catalogue, agent or Proof Checker words) in one language,
    translated once with Sarvam and kept, so the next reader gets it at once. `_id` is
    "{lang}:{fingerprint of the English}"."""

    collection: ClassVar[str] = "text_translations"

    id: str = Field(alias="_id", max_length=80)
    lang: Lang
    source: str = Field(max_length=2000, description="The English text")
    text: str = Field(max_length=4000)
    created_at: datetime = Field(default_factory=utcnow)
