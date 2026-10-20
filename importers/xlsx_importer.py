"""
Excel-импортёр (.xlsx/.xls)

Параметр direction:
  "ct_ru" — первая колонка КТ, вторая РУ  (по умолчанию)
  "ru_ct" — первая колонка РУ, вторая КТ  (русско-крымскотатарский файл)

Автоопределение заголовков: если в файле есть явные заголовки
(«крымскотатарский», «russian», «кт» и т.д.) — direction игнорируется
и колонки берутся по названию.
"""
import openpyxl
from pathlib import Path
from typing import Union, List, Tuple, Callable, Optional


# Алиасы для автоматического определения заголовков
COLUMN_ALIASES = {
    "crimean_tatar": [
        "crimean_tatar", "крымскотатарский", "кт", "ct",
        "крым.тат.", "слово_кт", "слово кт", "кр.тат.",
    ],
    "russian": [
        "russian", "русский", "ру", "ru",
        "перевод", "слово_ру", "слово ру",
    ],
    "part_of_speech": [
        "part_of_speech", "часть_речи", "pos", "ч.р.", "часть речи",
    ],
    "definition_ct": ["definition_ct", "определение_кт", "def_ct", "определение кт"],
    "definition_ru": ["definition_ru", "определение_ру", "def_ru", "определение ру", "определение"],
    "transcription": ["transcription", "транскрипция", "транс"],
    "tags":          ["tags", "теги", "тег", "метки"],
}


def _norm(header: str) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _map_headers(headers: List[str]) -> dict:
    """Возвращает {индекс_колонки: имя_поля}."""
    mapping = {}
    normalized = [_norm(h) for h in headers]
    for field, aliases in COLUMN_ALIASES.items():
        for i, h in enumerate(normalized):
            if h in aliases:
                mapping[i] = field
                break
    return mapping


def _has_named_headers(headers: List[str]) -> bool:
    """True если в заголовках есть хоть одно известное название колонки."""
    mapping = _map_headers(headers)
    return bool(mapping)


def import_xlsx(
    filepath: Union[str, Path],
    direction: str = "ct_ru",          # "ct_ru" или "ru_ct"
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> Tuple[List[dict], List[str]]:
    """
    Парсит Excel-файл.
    direction: "ct_ru" — кол.1=КТ, кол.2=РУ; "ru_ct" — кол.1=РУ, кол.2=КТ.
    Возвращает (список_слов, список_ошибок).
    """
    path = Path(filepath)
    words: List[dict] = []
    errors: List[str] = []

    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:
        return [], [f"Не удалось открыть файл: {e}"]

    sheet = wb.active
    rows = list(sheet.iter_rows(values_only=True))
    wb.close()

    if not rows:
        return [], ["Файл пустой"]

    # ── Определяем заголовки ──────────────────────────────────────────────────
    header_row = [str(h or "").strip() for h in rows[0]]
    header_map = _map_headers(header_row)
    named_headers = _has_named_headers(header_row)

    if named_headers:
        # Заголовки найдены — используем их (direction игнорируется)
        data_rows = rows[1:]
        detected = "по заголовкам файла"
    else:
        # Заголовков нет — используем direction для назначения колонок
        if direction == "ru_ct":
            header_map = {0: "russian", 1: "crimean_tatar"}
        else:
            header_map = {0: "crimean_tatar", 1: "russian"}
        data_rows = rows        # первая строка — данные
        detected = f"авто ({direction})"

    if not header_map:
        return [], ["Не удалось определить структуру файла."]

    # ── Парсим строки ─────────────────────────────────────────────────────────
    total = len(data_rows)
    for idx, row in enumerate(data_rows):
        if progress_cb and idx % 500 == 0:
            progress_cb(idx, total)

        if not row or all(cell is None or str(cell).strip() == "" for cell in row):
            continue

        word: dict = {}
        for col_idx, field in header_map.items():
            val = row[col_idx] if col_idx < len(row) else None
            word[field] = str(val).strip() if val is not None else ""

        ct = word.get("crimean_tatar", "").strip()
        ru = word.get("russian", "").strip()

        if not ct or not ru:
            errors.append(f"Строка {idx + 2}: пропущено (кол.1='{ct}', кол.2='{ru}')")
            continue

        words.append(word)

    if progress_cb:
        progress_cb(total, total)

    return words, errors
