"""Проверка текста статьи при вводе (владелец 2026-10-20): латиница среди кириллицы, незакрытые скобки и
кавычки, отсылки «см. X» на несуществующее слово, украинские буквы, оставшаяся тильда. Только предупреждает."""
import re
from typing import List, Tuple

_MIXED = re.compile(r"[A-Za-z]*[А-Яа-яЁё]+[A-Za-z]+[А-Яа-яЁё]*|[A-Za-z]+[А-Яа-яЁё]+[A-Za-z]*")
_UK = re.compile(r"[іїєґІЇЄҐ]")
_REF = re.compile(r"(?:^|[\s(;,])(см\.|ср\.|срн\.|см\. также)\s+([^\s,;.()]+)", re.I)
# Предупреждение «серьёзное» — сохранение переспросит.
SERIOUS = {"latin", "brackets"}


def check_text(head: str, body: str, index=None) -> List[Tuple[str, str]]:
    """[(вид, текст предупреждения)]. index — database.similar.SimilarIndex: для проверки отсылок."""
    out = []
    for where, text in (("заглавии", head or ""), ("переводе", body or "")):
        mixed = sorted({m.group(0) for m in _MIXED.finditer(text)})
        if mixed:
            out.append(("latin", f"Латинские буквы среди кириллицы в {where}: {', '.join(mixed[:6])}"))
    if re.search(r"[А-Яа-яЁё][IVX]+$", (head or "").strip()):
        out.append(("latin", "Номер омонима римской цифрой слит со словом — напишите «слово2» или «слово II»"))
    for a, b, name in (("(", ")", "скобки ( )"), ("[", "]", "скобки [ ]"), ("«", "»", "кавычки « »")):
        n_open, n_close = (body or "").count(a), (body or "").count(b)
        if n_open != n_close:
            out.append(("brackets", f"{name}: открыто {n_open}, закрыто {n_close}"))
    if (body or "").count('"') % 2:
        out.append(("brackets", "кавычки \" \": нечётное число"))
    if _UK.search(body or ""):
        out.append(("uk", "Украинские буквы (і, ї, є, ґ) — украинский текст убран из словаря"))
    if "~" in (body or ""):
        out.append(("tilde", "Осталась тильда «~» — напишите слово полностью"))
    if index is not None and index.ready:
        missing = []
        for _label, target in _REF.findall(body or ""):
            t = target.strip("«»\"'").lower()
            t = re.sub(r"\d+$", "", t)
            if t and not index.heads("ct", t) and not index.heads("ru", t):
                missing.append(target)
        if missing:
            out.append(("ref", f"Отсылка на слово, которого нет в словаре: {', '.join(sorted(set(missing))[:6])}"))
    return out
