"""
Word-импортёр (.docx)

Параметр direction:
  "ct_ru" — первая колонка/часть КТ, вторая РУ
  "ru_ct" — первая колонка/часть РУ, вторая КТ

Форматы документа:
  1. Таблица с заголовками → автоопределение колонок по названию
  2. Таблица без заголовков → используем direction
  3. Абзацы «слово — перевод» → используем direction
"""
import re
from pathlib import Path
from typing import Union, List, Tuple, Callable, Optional

try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

COLUMN_ALIASES = {
    "crimean_tatar": [
        "crimean_tatar", "крымскотатарский", "кт", "ct",
        "слово_кт", "слово кт", "слово", "кр.тат.",
    ],
    "russian": [
        "russian", "русский", "ру", "ru",
        "перевод", "слово_ру", "слово ру",
    ],
    "part_of_speech": ["part_of_speech", "часть речи", "pos", "ч.р."],
    "definition_ct":  ["definition_ct", "определение кт", "def_ct"],
    "definition_ru":  ["definition_ru", "определение", "def_ru", "definition"],
    "transcription":  ["transcription", "транскрипция"],
    "tags":           ["tags", "теги"],
}

_SPLIT_RE = re.compile(r"\s*[—–\-]+\s+", re.UNICODE)


def _norm(s: str) -> str:
    return s.strip().lower().replace(" ", "_").replace("-", "_")


def _map_headers(cells: List[str]) -> dict:
    mapping = {}
    for i, cell in enumerate(cells):
        n = _norm(cell)
        for field, aliases in COLUMN_ALIASES.items():
            if n in aliases:
                mapping[i] = field
                break
    return mapping


def _parse_tables(doc, direction: str) -> Tuple[List[dict], List[str]]:
    words, errors = [], []

    for table in doc.tables:
        if not table.rows:
            continue

        header_cells = [c.text.strip() for c in table.rows[0].cells]
        col_map = _map_headers(header_cells)
        named = bool(col_map)

        if named:
            data_rows = table.rows[1:]
        else:
            # Без заголовков — назначаем по direction
            if direction == "ru_ct":
                col_map = {0: "russian", 1: "crimean_tatar"}
            else:
                col_map = {0: "crimean_tatar", 1: "russian"}
            data_rows = table.rows

        for row_idx, row in enumerate(data_rows):
            cells = [c.text.strip() for c in row.cells]
            word: dict = {}
            for col_idx, field in col_map.items():
                word[field] = cells[col_idx] if col_idx < len(cells) else ""

            ct = word.get("crimean_tatar", "").strip()
            ru = word.get("russian", "").strip()
            if not ct or not ru:
                if ct or ru:
                    errors.append(f"Таблица строка {row_idx + 1}: неполная")
                continue
            words.append(word)

    return words, errors


def _parse_paragraphs(doc, direction: str) -> Tuple[List[dict], List[str]]:
    words, errors = [], []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text or len(text) < 3:
            continue

        parts = _SPLIT_RE.split(text, maxsplit=1)
        if len(parts) == 2:
            a, b = parts[0].strip(), parts[1].strip()
            if a and b:
                if direction == "ru_ct":
                    words.append({"russian": a, "crimean_tatar": b})
                else:
                    words.append({"crimean_tatar": a, "russian": b})
        # строки без разделителя — пропускаем молча

    return words, errors


def import_docx(
    filepath: Union[str, Path],
    direction: str = "ct_ru",
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> Tuple[List[dict], List[str]]:
    if not DOCX_AVAILABLE:
        return [], ["Библиотека python-docx не установлена: pip install python-docx"]

    try:
        doc = Document(str(Path(filepath)))
    except Exception as e:
        return [], [f"Не удалось открыть документ: {e}"]

    words, errors = [], []

    table_words, table_errors = _parse_tables(doc, direction)
    words.extend(table_words)
    errors.extend(table_errors)

    if not table_words:
        para_words, para_errors = _parse_paragraphs(doc, direction)
        words.extend(para_words)
        errors.extend(para_errors)

    if progress_cb:
        progress_cb(len(words), len(words))

    # Дедупликация по КТ
    seen: set = set()
    unique = []
    for w in words:
        key = w.get("crimean_tatar", "").lower()
        if key and key not in seen:
            seen.add(key)
            unique.append(w)

    return unique, errors
