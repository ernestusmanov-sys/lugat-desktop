"""Словари архива для окна «Сравнить со словарём» (владелец 2026-10-20): все статьи разобранных словарей
из qirim_tilim/archive-work/phase0/parsed — без базы Qırım Tilim (Lügat — отдельный проект).

Разобранные файлы весят ~540 МБ, поэтому из них один раз собирается компактный указатель
qirim_tilim/archive-work/archive-index.json (заглавие, текст, файл, место) и дальше читается он.
Указатель пересобирается сам, если какой-то разобранный файл новее него.

Берутся последние редакции словарей; 2017-prev (черновая копия КРУ 2017), уроки, книги библиотеки и
«Культура речи» (тексты, а не словари) не берутся.
"""
import json
import re
import threading
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1] / "qirim_tilim" / "archive-work"
PARSED = ROOT / "phase0" / "parsed"
INDEX = ROOT / "archive-index.json"
VERSION = 1

# (папка или файл в parsed, название, часть: ct — заглавие крымскотатарское, ru — русское, phr — фразеология)
SOURCES = [
    ("krt-rus/2017", "КРУ 2017 (крт.-рус.)", "ct"),
    ("krt-rus/2012", "КРУ 2012 (крт.-рус.)", "ct"),
    ("orthoepic", "Орфоэпический словарь", "ct"),
    ("glossaries/speech_units.json", "Речевые единицы", "ct"),
    ("glossaries/math.json", "Математические термины", "ct"),
    ("glossaries/names.json", "Крымскотатарские имена", "ct"),
    ("glossaries/oikonyms.json", "Ойконимы Крыма", "ct"),
    ("glossaries/religion.json", "Религиозные термины", "ct"),
    ("rus-krt/2015", "Рус.-крт. словарь 2015", "ru"),
    ("rus-krt/2008-2014", "Рус.-крт. словарь 2008–2014", "ru"),
    ("terminology", "Терминологический словарь 2014", "ru"),
    ("terminology/2013", "Терминологический словарь 2013", "ru"),
    ("thematic", "Тематический словарь", "ru"),
    ("glossaries/economics.json", "Экономические термины", "ru"),
    ("phraseology/фраз-сл-2015-07.json", "Фразеологический словарь 2015", "phr"),
    ("phraseology/2012", "Рус.-крт. фразеологический 2012", "phr"),
]

LETTER = "а-яёА-ЯЁa-zA-Z"


def key(h: str) -> str:
    """Заглавие → ключ поиска: без ударений, скобок, номера омонима, «/» основы и регистра."""
    h = (h or "").replace("́", "").lower().strip()
    h = re.sub(r"\s*\(.*$", "", h)
    h = re.sub(r"\s+(i{1,3}|iv)$", "", h)
    return re.sub(r"\d+$", "", h.split(",")[0]).replace("/", "").strip()


def _files(rel: str) -> List[Path]:
    p = PARSED / rel
    if p.is_file():
        return [p]
    # Только файлы самой папки: вложенные (terminology/2013) — отдельный источник.
    return sorted(f for f in p.glob("*.json") if f.name != "front-matter.json") if p.is_dir() else []


def _entry(it: dict, part: str) -> Optional[dict]:
    if not isinstance(it, dict):
        return None
    hw = it.get("headword")
    head = (hw.get("lemma") if isinstance(hw, dict) else None) or it.get("headword_raw") or ""
    body = it.get("body_raw") or ""
    if part == "phr":
        head, body = "", body or ""
    elif "transcription" in it and not body:                     # орфоэпический: произношение, формы, перевод
        forms = ", ".join(x if isinstance(x, str) else (x.get("text") or "") for x in it.get("forms_raw") or [])
        body = "; ".join(x for x in (it.get("transcription_stressed") or it.get("transcription"),
                                     forms, it.get("gloss_ru")) if x)
    head, body = head.strip(), body.strip()
    if not body and not head:
        return None
    return {"h": head, "b": body, "f": it.get("source_file") or "", "l": it.get("location") or "",
            "d": it.get("edition_date") or ""}


def _newest_parsed() -> float:
    return max((f.stat().st_mtime for rel, _t, _p in SOURCES for f in _files(rel)), default=0)


def build() -> dict:
    """Собрать указатель из разобранных файлов и записать archive-index.json."""
    sources = []
    for rel, title, part in SOURCES:
        entries = []
        for f in _files(rel):
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
            for it in data if isinstance(data, list) else []:
                e = _entry(it, part)
                if e:
                    entries.append(e)
        sources.append({"rel": rel, "title": title, "part": part, "entries": entries})
    out = {"version": VERSION, "sources": sources}
    tmp = INDEX.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(INDEX)
    return out


class ArchiveIndex:
    """Указатель словарей архива: по заглавию и поиск слова в текстах статей."""

    def __init__(self):
        self._lock = threading.Lock()
        self._loaded = False
        self.sources: List[dict] = []
        self.by_key: Dict[str, List[tuple]] = {}      # ключ заглавия → [(№ источника, № статьи)]

    @property
    def ready(self) -> bool:
        return self._loaded

    def load(self):
        with self._lock:
            if self._loaded:
                return
            data = None
            try:
                if INDEX.exists() and INDEX.stat().st_mtime >= _newest_parsed():
                    with open(INDEX, encoding="utf-8") as fh:
                        data = json.load(fh)
                    if data.get("version") != VERSION:
                        data = None
            except (OSError, ValueError):
                data = None
            if data is None:
                data = build() if PARSED.exists() else {"sources": []}
            self.sources = data["sources"]
            by = {}
            for si, s in enumerate(self.sources):
                if s["part"] == "phr":
                    continue
                for ei, e in enumerate(s["entries"]):
                    by.setdefault(key(e["h"]), []).append((si, ei))
            self.by_key = by
            self._loaded = True

    def warm_up(self):
        threading.Thread(target=self.load, daemon=True).start()

    def _item(self, si: int, ei: int) -> dict:
        s, e = self.sources[si], self.sources[si]["entries"][ei]
        return {"title": s["title"], "part": s["part"], "head": e["h"], "body": e["b"],
                "where": " · ".join(x for x in (e["f"], e["l"]) if x), "date": e["d"]}

    def by_head(self, head: str) -> List[dict]:
        """Статьи словарей архива с таким же заглавием (в любой части)."""
        return [self._item(si, ei) for si, ei in self.by_key.get(key(head), [])]

    def mentions(self, needle: str, word_re, parts=("ct", "ru", "phr"), exclude_head: str = "",
                 limit: int = 300) -> List[dict]:
        """Статьи, в тексте которых встречается слово (needle — подстрока для быстрого отбора, word_re — точная проверка)."""
        needle, k, out = needle.lower(), key(exclude_head), []
        for si, s in enumerate(self.sources):
            if s["part"] not in parts:
                continue
            for ei, e in enumerate(s["entries"]):
                if needle in e["b"].lower() and key(e["h"]) != k and word_re.search(e["b"]):
                    out.append(self._item(si, ei))
                    if len(out) >= limit:
                        return out
        return out


_SHARED = ArchiveIndex()


def shared_archive() -> ArchiveIndex:
    return _SHARED


if __name__ == "__main__":
    import sys
    import time
    sys.stdout.reconfigure(encoding="utf-8")
    t = time.time()
    d = build()
    for s in d["sources"]:
        print(f"{len(s['entries']):>7}  {s['title']}")
    print(f"{sum(len(s['entries']) for s in d['sources'])} статей, {INDEX.stat().st_size / 1e6:.1f} МБ, {time.time() - t:.1f} с")
