"""Сверка словаря со словарями архива.

Пакет сверки (kru-compare.json) — копия в папке Lügat (qirim_tilim/archive-work/lugat-sync), снята
2026-10-20; Lügat — отдельный проект и в базу Qırım Tilim не обращается. В пакете — каких статей нет
в словаре, какие есть только в словаре и у каких общих заглавий текст разный. Здесь — чтение пакета и
добавление недостающих статей через обычный журнал импорта Lügat: каждое добавление можно откатить
во вкладке «Журнал».

Существующие статьи не меняются никогда: если заглавие уже есть (точное совпадение), статья пропускается.
"""
import json
from pathlib import Path
from typing import Dict, List, Tuple

DEFAULT_PACKAGE = Path(__file__).resolve().parents[1] / "qirim_tilim" / "archive-work" / "lugat-sync" / "kru-compare.json"

PARTS = {
    "ct": {"title": "КТ → РУ", "direction": "ct_ru", "tag": "КРУ 2017 · Qırım Tilim"},
    "ru": {"title": "РУ → КТ", "direction": "ru_ct", "tag": "Рус.-крт. · Qırım Tilim"},
}

# Виды строк по умолчанию; часть пакета может задать свои («kinds», подписи — «kind_titles»).
KIND_TITLES = {
    "missing": "Нет в словаре",
    "only_lugat": "Есть только в словаре",
    "differ": "Текст разный",
    "kt_no_back": "КТ→РУ есть, обратного в РУ→КТ нет",
    "ru_no_back": "РУ→КТ есть, в КТ→РУ нет",
    "archive": "Пара из словарей архива, в словаре нет",
    "repeat": "Один перевод в двух значениях",
}
# Виды «Сверки переводов»: в них только находки — добавлять и заменять нечего, правится статья словаря.
CROSS_KINDS = {"kt_no_back", "ru_no_back", "archive", "repeat"}


def side(part: str) -> str:
    """Часть пакета («ct», «ru:term», «cross») → часть словаря: ct (КТ→РУ) или ru (РУ→КТ)."""
    s = part.split(":")[0]
    return s if s in PARTS else "ct"


def part_title(pkg: dict, part: str) -> str:
    return (pkg.get("parts", {}).get(part) or {}).get("title") or PARTS[side(part)]["title"]


def part_kinds(pkg: dict, part: str) -> List[Tuple[str, str]]:
    p = pkg.get("parts", {}).get(part) or {}
    titles = {**KIND_TITLES, **(p.get("kind_titles") or {})}
    return [(k, titles.get(k, k)) for k in (p.get("kinds") or ["missing", "only_lugat", "differ"])]


def load_package(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        pkg = json.load(f)
    if "parts" not in pkg:
        raise ValueError("Это не пакет сверки Qırım Tilim (нет раздела parts)")
    return pkg


def to_word(part: str, item: dict) -> Dict[str, str]:
    """Статья пакета → поля таблицы words. В РУ→КТ заглавие — в russian, текст — в crimean_tatar."""
    head = (item.get("lugat_head") or item.get("head") or "").strip()
    body = (item.get("lugat_body") or item.get("body") or "").strip()
    if side(part) == "ru":
        # «аббревиатур/а» — основа через косую черту, как в рукописи; в Lügat заглавие пишется целиком.
        return {"crimean_tatar": body, "russian": head.replace("/", ""), "entry_lang": "ru"}
    return {"crimean_tatar": head, "russian": body, "entry_lang": "ct"}


def letter(item: dict) -> str:
    h = (item.get("lugat_head") or item.get("head") or "?").strip()
    return h[:1].upper() if h else "?"


def add_missing(db, part: str, items: List[dict], package_name: str, force: bool = False) -> Tuple[int, int, int]:
    """
    Добавляет статьи как новый импорт (import_log + import_snapshots 'added' — откат через «Журнал»).
    Пропускает те, чьё заглавие уже есть; force — добавить и при совпадении заглавия (отдельной статьёй).
    Возвращает (добавлено, пропущено, ошибок).
    """
    cfg = PARTS[side(part)]
    import_id = db.create_import_record(f"Qırım Tilim: {package_name} ({cfg['title']}, {part})", "qirim_tilim", direction=cfg["direction"])
    key = "russian" if side(part) == "ru" else "crimean_tatar"
    added = skipped = failed = 0
    with db._connect() as conn:
        for it in items:
            w = to_word(part, it)
            if not w["crimean_tatar"] or not w["russian"]:
                failed += 1
                continue
            if not force and conn.execute(f"SELECT 1 FROM words WHERE {key} = ? COLLATE NOCASE AND entry_lang = ?",
                                          (w[key], w["entry_lang"])).fetchone():
                skipped += 1
                continue
            cur = conn.execute(
                "INSERT INTO words (crimean_tatar, russian, tags, import_id, entry_lang, is_verified) VALUES (?,?,?,?,?,0)",
                (w["crimean_tatar"], w["russian"], "", import_id, w["entry_lang"]))
            conn.execute("INSERT INTO import_snapshots (import_id, word_id, action) VALUES (?,?,'added')", (import_id, cur.lastrowid))
            added += 1
    db.finish_import_record(import_id, added, 0, failed + skipped,
                            status="success", error=f"пропущено (заглавие уже есть): {skipped}" if skipped else "")
    db.rebuild_fts()
    return added, skipped, failed


def _ensure_snapshot_columns(conn):
    """Для удаления нужны направление статьи и примеры — добавляем столбцы в import_snapshots, если их нет."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(import_snapshots)")}
    if "prev_entry_lang" not in cols:
        conn.execute("ALTER TABLE import_snapshots ADD COLUMN prev_entry_lang TEXT")
    if "prev_examples" not in cols:
        conn.execute("ALTER TABLE import_snapshots ADD COLUMN prev_examples TEXT")


def _snapshot(conn, import_id: int, word_id: int, action: str) -> bool:
    w = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
    if not w:
        return False
    ex = conn.execute("SELECT crimean_tatar, russian FROM examples WHERE word_id = ? ORDER BY sort_order, id", (word_id,)).fetchall()
    conn.execute("""
        INSERT INTO import_snapshots
            (import_id, word_id, action, prev_crimean_tatar, prev_russian, prev_part_of_speech, prev_definition_ct,
             prev_definition_ru, prev_transcription, prev_tags, prev_is_verified, prev_entry_lang, prev_examples)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (import_id, word_id, action, w["crimean_tatar"], w["russian"], w["part_of_speech"], w["definition_ct"],
          w["definition_ru"], w["transcription"], w["tags"], w["is_verified"], w["entry_lang"],
          json.dumps([[e[0], e[1]] for e in ex], ensure_ascii=False) if ex else None))
    return True


def delete_words(db, word_ids: List[int], label: str, title: str = "") -> int:
    """Удаляет статьи словаря одной записью в журнале: откат во вкладке «Журнал» возвращает их с примерами."""
    import_id = db.create_import_record(title or f"Qırım Tilim: удаление ({label})", "qirim_tilim" if not title else "delete")
    done = 0
    with db._connect() as conn:
        _ensure_snapshot_columns(conn)
        for wid in dict.fromkeys(word_ids):
            if _snapshot(conn, import_id, wid, "deleted"):
                conn.execute("DELETE FROM words WHERE id = ?", (wid,))
                done += 1
    db.finish_import_record(import_id, 0, done, 0, status="success", error=f"удалено статей: {done}")
    db.rebuild_fts()
    return done


def replace_text(db, part: str, pairs: List[Tuple[int, dict]], package_name: str) -> int:
    """
    Текст статьи словаря → текст печатной редакции (заглавие статьи не меняется).
    pairs — (id статьи словаря, статья пакета). Снимок 'updated' — откат через «Журнал».
    """
    cfg = PARTS[side(part)]
    import_id = db.create_import_record(f"Qırım Tilim: замена текста ({cfg['title']}, {part})", "qirim_tilim", direction=cfg["direction"])
    done = 0
    with db._connect() as conn:
        _ensure_snapshot_columns(conn)
        for wid, it in pairs:
            body = to_word(part, it)["crimean_tatar" if side(part) == "ru" else "russian"]
            if not body or not _snapshot(conn, import_id, wid, "updated"):
                continue
            col = "crimean_tatar" if side(part) == "ru" else "russian"
            conn.execute(f"UPDATE words SET {col} = ?, import_id = ?, updated_at = datetime('now') WHERE id = ?", (body, import_id, wid))
            done += 1
    db.finish_import_record(import_id, 0, done, 0, status="success")
    db.rebuild_fts()
    return done


def dismissed_path(package: Path) -> Path:
    return package.with_name(package.stem + ".hidden.json")


def load_dismissed(package: Path) -> set:
    """Скрытые из списка строки (без изменений в словаре) — рядом с пакетом, чтобы не возвращались после перезапуска."""
    try:
        with open(dismissed_path(package), encoding="utf-8") as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def save_dismissed(package: Path, keys: set) -> None:
    with open(dismissed_path(package), "w", encoding="utf-8") as f:
        json.dump(sorted(keys), f, ensure_ascii=False)


def item_key(part: str, kind: str, item: dict) -> str:
    ident = item.get("source_entry_id") or item.get("id") or item.get("head")
    return f"{part}|{kind}|{ident}|{item.get('head')}|{item.get('location') or ''}"


# ── Украинский текст (КРУ: «рус. / укр.; …») ─────────────────────────────────
# Владелец 2026-10-19: «удали украинский язык везде. Он обычно после / и до ;». В источнике «;» после
# украинского перевода иногда пропущен — дальше сразу пример («… запечені в печі рамазан (или ремезан) ~си …»),
# поэтому кусок кончается и перед «~», номером значения, «<>»; а если в нём есть не украинское (ы, э, ъ, ё,
# «или» — в украинском их нет), удаляется только часть до последнего слова с і, ї, є, ґ, ’.
import re as _re

# \u041a\u043e\u043d\u0435\u0446 \u043a\u0443\u0441\u043a\u0430: \u00ab;\u00bb, \u00ab~\u00bb, \u043d\u043e\u043c\u0435\u0440 \u0437\u043d\u0430\u0447\u0435\u043d\u0438\u044f, \u00ab<>\u00bb, \u00ab\u0441\u0440.\u00bb/\u00ab\u0441\u043c.\u00bb (\u0432 \u0443\u043a\u0440\u0430\u0438\u043d\u0441\u043a\u043e\u043c \u0438\u0445 \u043d\u0435\u0442), \u00ab:\u00bb \u043f\u0435\u0440\u0435\u0434 \u043f\u0440\u0438\u043c\u0435\u0440\u043e\u043c.
_UK_CHUNK = _re.compile(r"[ \u00a0]+/(?=[ \u00a0;]|$)(.*?)(?=;|~|:|\s\d{1,2}\.\s|\s<>|(?:\u0441\u0440|\u0441\u043c)\.|$)", _re.S)
_NOT_UK = _re.compile(r"[ыэъёЫЭЪЁ]|(?<![а-яіїєґ])или(?![а-яіїєґ])")
_UK_WORD = _re.compile(r"[^\s]*[іїєґІЇЄҐ’'][^\s]*")


def strip_ukrainian(text: str) -> str:
    if not text or "/" not in text:
        return text

    def cut(m):
        chunk = m.group(1)
        if not _NOT_UK.search(chunk):
            return " "                      # весь кусок украинский (или пустой « /;»); пробел — перед «~»
        last = None
        for w in _UK_WORD.finditer(chunk):
            last = w
        if not last:
            return m.group(0)               # украинских слов нет — это не украинская часть, не трогаем
        return " " + chunk[last.end():].lstrip(" ,") if chunk[last.end():].strip(" ,") else ""
    out = _UK_CHUNK.sub(cut, text)
    return _re.sub(r"[ \u00a0]+([;:])", r"\1", _re.sub(r"[ \u00a0]{2,}", " ", out)).strip()


def strip_ukrainian_db(db, title: str = "\u0423\u0434\u0430\u043b\u0435\u043d\u0438\u0435 \u0443\u043a\u0440\u0430\u0438\u043d\u0441\u043a\u043e\u0433\u043e \u0442\u0435\u043a\u0441\u0442\u0430 \u0438\u0437 \u0441\u0442\u0430\u0442\u0435\u0439 \u041a\u0422\u2192\u0420\u0423") -> Tuple[int, int]:
    """
    \u0423\u0431\u0438\u0440\u0430\u0435\u0442 \u0443\u043a\u0440\u0430\u0438\u043d\u0441\u043a\u0438\u0439 \u0442\u0435\u043a\u0441\u0442 \u0438\u0437 \u0441\u0442\u0430\u0442\u0435\u0439 \u0441\u043b\u043e\u0432\u0430\u0440\u044f (\u041a\u0422\u2192\u0420\u0423 \u2014 words.russian; \u0444\u0440\u0430\u0437\u0435\u043e\u043b\u043e\u0433\u0438\u044f \u0438 \u0441\u043b\u043e\u0432\u043e\u0441\u043e\u0447\u0435\u0442\u0430\u043d\u0438\u044f \u2014 \u043e\u0431\u0430 \u043f\u043e\u043b\u044f).
    \u0421\u0442\u0430\u0442\u044c\u0438 \u2014 \u043e\u0434\u043d\u043e\u0439 \u0437\u0430\u043f\u0438\u0441\u044c\u044e \u0432 \u0436\u0443\u0440\u043d\u0430\u043b\u0435 \u0441\u043e \u0441\u043d\u0438\u043c\u043a\u0430\u043c\u0438: \u043e\u0442\u043a\u0430\u0442 \u0432\u043e \u0432\u043a\u043b\u0430\u0434\u043a\u0435 \u00ab\u0416\u0443\u0440\u043d\u0430\u043b\u00bb. \u0412\u043e\u0437\u0432\u0440\u0430\u0449\u0430\u0435\u0442 (\u0441\u0442\u0430\u0442\u0435\u0439, \u0444\u0440\u0430\u0437).
    """
    import_id = db.create_import_record(title, "cleanup", direction="ct_ru")
    words = phrases = 0
    with db._connect() as conn:
        _ensure_snapshot_columns(conn)
        rows = conn.execute("SELECT id, russian FROM words WHERE entry_lang = 'ct' AND russian LIKE '%/%'").fetchall()
        for wid, body in rows:
            new = strip_ukrainian(body)
            if new == body or not new:
                continue
            _snapshot(conn, import_id, wid, "updated")
            conn.execute("UPDATE words SET russian = ?, import_id = ? WHERE id = ?", (new, import_id, wid))
            words += 1
        # \u0424\u0440\u0430\u0437\u0435\u043e\u043b\u043e\u0433\u0438\u044f \u0438 \u0441\u043b\u043e\u0432\u043e\u0441\u043e\u0447\u0435\u0442\u0430\u043d\u0438\u044f \u0432 \u0436\u0443\u0440\u043d\u0430\u043b \u0438\u043c\u043f\u043e\u0440\u0442\u0430 \u043d\u0435 \u0432\u0445\u043e\u0434\u044f\u0442 (\u0443 \u043d\u0438\u0445 \u0441\u0432\u043e\u044f \u0442\u0430\u0431\u043b\u0438\u0446\u0430) \u2014 \u043a\u043e\u043f\u0438\u044f \u0441\u043b\u043e\u0432\u0430\u0440\u044f \u0435\u0441\u0442\u044c.
        for table in ("phraseology", "collocations"):
            for pid, ct, ru in conn.execute(f"SELECT id, crimean_tatar, russian FROM {table} WHERE crimean_tatar LIKE '%/%' OR russian LIKE '%/%'").fetchall():
                nct, nru = strip_ukrainian(ct), strip_ukrainian(ru)
                if (nct, nru) != (ct, ru) and nct and nru:
                    conn.execute(f"UPDATE {table} SET crimean_tatar = ?, russian = ? WHERE id = ?", (nct, nru, pid))
                    phrases += 1
    db.finish_import_record(import_id, 0, words, 0, status="success", error=f"\u0444\u0440\u0430\u0437 \u0438 \u0441\u043b\u043e\u0432\u043e\u0441\u043e\u0447\u0435\u0442\u0430\u043d\u0438\u0439: {phrases}")
    db.rebuild_fts()
    return words, phrases


# ── Тильда «~» → заглавное слово (владелец 2026-10-19: «заменим тильду и сделаем примеры полные») ──────
# КТ→РУ: «~» — лемма заглавия без номера омонима («эр1» → «эр», «хайырI» → «хайыр»); «~ы», «~лар» — лемма
# с окончанием; при чередовании, указанном в заглавии («азырлыкъ (-гъы)»), и окончании с гласной —
# «азырлыгъы». РУ→КТ (и термины): основа — из печатной редакции («алгебраическ/ий»: ru-stems.json), иначе
# по окончанию заглавия; «~» без окончания — всё слово. В начале цитаты («…) — с большой буквы.
_VOWEL = "аеёиоуыэюя"
_ALT = {"гъ": "къ", "г": "к", "б": "п", "дж": "ч", "д": "т"}   # (-гъы): лемма на «къ» → «гъ» перед гласной


def kt_head(head: str):
    """Заглавие КТ→РУ → (лемма, чередование) : «азырлыкъ (-гъы)» → («азырлыкъ», ("къ", "гъ"))."""
    h = (head or "").split(",")[0]
    gram = _re.search(r"\(-\s*(гъ|г|б|дж|д)[" + _VOWEL + r"]", head or "")
    h = _re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", h).strip()
    h = _re.sub(r"(\d+|\s*(I{1,3}|IV))$", "", h).strip()
    alt = None
    if gram and h.endswith(_ALT[gram.group(1)]):
        alt = (_ALT[gram.group(1)], gram.group(1))
    return h, alt


def _cap_in_quote(text: str, start: int, word: str) -> str:
    before = text[:start].rstrip()
    return word[:1].upper() + word[1:] if (not before or before[-1] in "«“\"„") and word else word


def expand_kt(head: str, body: str) -> str:
    if not body or "~" not in body:
        return body
    lemma, alt = kt_head(head)
    if not lemma:
        return body

    def rep(m):
        suf = m.group(1)
        w = lemma
        if suf and alt and suf[0] in _VOWEL:
            w = lemma[: -len(alt[0])] + alt[1]
        return _cap_in_quote(m.string, m.start(), w + suf)
    return _re.sub(r"~([а-яёъь]*)", rep, body)


# Окончания глагола «-ть» — только после гласной («читать», «видеть»); «-ость» — имя, у него отрезается «ь».
_RU_END = ("ться", "тись", "ий", "ый", "ой", "ая", "яя", "ое", "ее", "ые", "ие",
           "ать", "ять", "еть", "ить", "оть", "уть", "ыть", "ти", "чь", "а", "я", "о", "е", "ь", "й", "ы", "и")


def ru_stem(head: str, stems: dict) -> str:
    h = _re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", (head or "").split(",")[0]).strip().lower()
    h = _re.sub(r"\s+\d+\.?$|\d+$", "", h).strip()
    if h in stems:
        return stems[h]
    for e in _RU_END:
        if h.endswith(e) and len(h) - len(e) >= 2:
            # глагол «чита/ть»: граница перед «ть», гласная остаётся в основе
            return h[:-2] if e in ("ать", "ять", "еть", "ить", "оть", "уть", "ыть") else h[: -len(e)]
    return h


def expand_tilde_db(db, stems: dict, title: str = "Тильда «~» заменена заглавным словом") -> Tuple[int, int, int]:
    """
    «~» → заглавное слово во всех статьях (КТ→РУ — в russian, РУ→КТ — в crimean_tatar) и в терминах.
    Заодно склеивает заглавия РУ→КТ, разрезанные по косой черте при старом импорте («аббревиатур» + «а 1. …»).
    Статьи — одной записью в журнале со снимками; термины в журнал не входят (своя таблица). → (статей, склеено, терминов)
    """
    import_id = db.create_import_record(title, "cleanup")
    words = joined = terms = 0
    with db._connect() as conn:
        _ensure_snapshot_columns(conn)
        for wid, lang, ct, ru in conn.execute("SELECT id, entry_lang, crimean_tatar, russian FROM words").fetchall():
            nct, nru = ct, ru
            if lang == "ru":
                # «аббревиатур» | «а 1. аббревиатура…» → «аббревиатура» | «1. аббревиатура…»
                m = _re.match(r"^([а-яё]{1,5})(?=\s+\d+\.|\s*;|\s+[а-яё(])\s*", nct or "")
                if m and (nru + m.group(1)).lower() in stems:
                    nru, nct = nru + m.group(1), nct[m.end():]
                    joined += 1
                nct = expand_ru(nru, nct, stems)
            else:
                nru = expand_kt(nct, nru)
            if (nct, nru) == (ct, ru) or not nct or not nru:
                continue
            _snapshot(conn, import_id, wid, "updated")
            conn.execute("UPDATE words SET crimean_tatar = ?, russian = ?, import_id = ? WHERE id = ?", (nct, nru, import_id, wid))
            words += 1
        for tid, head, body in conn.execute("SELECT id, crimean_tatar, russian FROM terms WHERE russian LIKE '%~%'").fetchall():
            new = expand_ru(head, body, stems)
            if new != body:
                conn.execute("UPDATE terms SET russian = ? WHERE id = ?", (new, tid))
                terms += 1
    db.finish_import_record(import_id, 0, words, 0, status="success", error=f"склеено заглавий: {joined}; терминов: {terms}")
    db.rebuild_fts()
    return words, joined, terms


def expand_ru(head: str, body: str, stems: dict) -> str:
    if not body or "~" not in body:
        return body
    word = _re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", (head or "").split(",")[0]).strip()
    word = _re.sub(r"\s+\d+\.?$|\d+$", "", word).strip()
    stem = ru_stem(head, stems)

    def rep(m):
        suf = m.group(1)
        s = stem
        # «ночь», «аварийность»: «~ю» — «ночью», «аварийностью» (мягкий знак остаётся перед «ю»)
        if suf.startswith("ю") and word.lower().endswith("ь") and s == word.lower()[:-1]:
            s += "ь"
        w = (s + suf) if suf else word
        return _cap_in_quote(m.string, m.start(), w)
    return _re.sub(r"~([а-яё]*)", rep, body)


def load_ru_stems(path=DEFAULT_PACKAGE.with_name("ru-stems.json")) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}
