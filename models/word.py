from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Example:
    id: int = 0
    word_id: int = 0
    crimean_tatar: str = ""
    russian: str = ""
    sort_order: int = 0


@dataclass
class Word:
    id: int = 0
    crimean_tatar: str = ""
    russian: str = ""
    part_of_speech: str = ""
    definition_ct: str = ""
    definition_ru: str = ""
    transcription: str = ""
    tags: str = ""
    is_verified: bool = False
    created_at: str = ""
    updated_at: str = ""
    examples: List[Example] = field(default_factory=list)
    is_favorite: bool = False
    entry_lang: str = "ct"      # "ct" = заголовок КТ, "ru" = заголовок РУ

    @property
    def headword(self) -> str:
        """Слово-заголовок карточки (зависит от направления словаря)."""
        return self.russian if self.entry_lang == "ru" else self.crimean_tatar

    @property
    def translation(self) -> str:
        """Перевод (противоположное заголовку)."""
        return self.crimean_tatar if self.entry_lang == "ru" else self.russian

    @property
    def translation_label(self) -> str:
        return "Крымскотатарский" if self.entry_lang == "ru" else "Перевод"

    @property
    def tags_list(self) -> List[str]:
        if not self.tags:
            return []
        return [t.strip() for t in self.tags.split(",") if t.strip()]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "crimean_tatar": self.crimean_tatar,
            "russian": self.russian,
            "part_of_speech": self.part_of_speech,
            "definition_ct": self.definition_ct,
            "definition_ru": self.definition_ru,
            "transcription": self.transcription,
            "tags": self.tags,
            "is_verified": int(self.is_verified),
        }


PARTS_OF_SPEECH = [
    "",
    "существительное",
    "глагол",
    "прилагательное",
    "наречие",
    "местоимение",
    "числительное",
    "предлог",
    "союз",
    "частица",
    "междометие",
    "послелог",
]

SEARCH_DIRECTIONS = {
    "ct_ru": "КТ → РУ",
    "ru_ct": "РУ → КТ",
    "both":  "Оба направления",
}
