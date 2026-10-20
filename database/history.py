"""Журнал ручных правок и связанная правка обеих частей словаря (владелец 2026-10-20).

Каждое сохранение карточки — отдельная запись в import_log со снимком статьи «как было» (import_snapshots):
во вкладке «Журнал» её можно отменить, в карточке по снимкам видна история статьи. Связанная правка —
дописать слово в статью другой части («къайыкъ» в «лодку»), тоже одной записью журнала с откатом.
"""
import re
from typing import List, Tuple

from database.similar import translations_of

LETTER = "а-яёА-ЯЁa-zA-Z"


def _cols(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(import_snapshots)")}
    if "prev_entry_lang" not in cols:
        conn.execute("ALTER TABLE import_snapshots ADD COLUMN prev_entry_lang TEXT")
    if "prev_examples" not in cols:
        conn.execute("ALTER TABLE import_snapshots ADD COLUMN prev_examples TEXT")


def _snapshot(conn, import_id: int, word_id: int, action: str) -> bool:
    import json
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
          json.dumps([[e[0], e[1]] for e in ex], ensure_ascii=False)))   # [] — примеров не было (откат их уберёт)
    return True


def head_of(word) -> str:
    return word.russian if getattr(word, "entry_lang", "ct") == "ru" else word.crimean_tatar


def save_edit(db, word, is_new: bool) -> int:
    """Сохранить статью из карточки одной записью журнала. Возвращает id статьи."""
    direction = "ru_ct" if getattr(word, "entry_lang", "ct") == "ru" else "ct_ru"
    title = f"{'Добавлено' if is_new else 'Правка'} в карточке: «{head_of(word)}»"
    import_id = db.create_import_record(title, "edit", direction=direction)
    if is_new:
        wid = db.add_word(word)
        with db._connect() as conn:
            _cols(conn)
            conn.execute("UPDATE words SET import_id = ? WHERE id = ?", (import_id, wid))
            conn.execute("INSERT INTO import_snapshots (import_id, word_id, action) VALUES (?,?,'added')", (import_id, wid))
        db.finish_import_record(import_id, 1, 0, 0, status="success")
    else:
        wid = word.id
        with db._connect() as conn:
            _cols(conn)
            _snapshot(conn, import_id, wid, "updated")
        db.update_word(word)
        db.finish_import_record(import_id, 0, 1, 0, status="success")
    return wid


def history(db, word_id: int) -> List[dict]:
    """Снимки статьи «как было до изменения», новые сверху: [{when, title, action, crimean_tatar, russian, …}]."""
    with db._connect() as conn:
        rows = conn.execute("""
            SELECT s.id, s.action, s.prev_crimean_tatar, s.prev_russian, s.prev_part_of_speech, s.prev_transcription,
                   s.prev_tags, s.prev_definition_ct, s.prev_definition_ru, l.imported_at, l.filename, l.status
            FROM import_snapshots s JOIN import_log l ON l.id = s.import_id
            WHERE s.word_id = ? ORDER BY s.id DESC""", (word_id,)).fetchall()
    return [{"id": r[0], "action": r[1], "crimean_tatar": r[2], "russian": r[3], "part_of_speech": r[4],
             "transcription": r[5], "tags": r[6], "definition_ct": r[7], "definition_ru": r[8],
             "when": r[9], "title": r[10], "status": r[11]} for r in rows]


# ── Связанная правка обеих частей ───────────────────────────────────────────

def mentions(text: str, w: str) -> bool:
    return bool(re.search(rf"(^|[^{LETTER}]){re.escape(w.lower())}($|[^{LETTER}])", (text or "").lower()))


def linked_suggestions(db, index, side: str, head: str, old_body: str, new_body: str) -> List[dict]:
    """
    Новые переводы статьи → что поправить в другой части:
      {"kind": "append", "id", "target", "add"} — дописать заглавие в статью с заглавием-переводом;
      {"kind": "create", "target", "add"}        — такой статьи нет: создать.
    side — часть правимой статьи (ct / ru), head — её заглавие.
    """
    other = "ru" if side == "ct" else "ct"
    word = re.sub(r"\s*\(.*$", "", head).strip()
    word = re.sub(r"\d+$", "", word).strip()
    if not word:
        return []
    old = set(translations_of(old_body or ""))
    out = []
    with db._connect() as conn:
        for y in translations_of(new_body or ""):
            if y in old:
                continue
            ids = index.heads(other, y)
            if not ids:
                if len(y.split()) == 1:
                    out.append({"kind": "create", "target": y, "add": word})
                continue
            for wid in ids:
                r = conn.execute("SELECT crimean_tatar, russian, entry_lang FROM words WHERE id = ?", (wid,)).fetchone()
                if not r:
                    continue
                body = r[0] if r[2] == "ru" else r[1]
                if not mentions(body, word):
                    out.append({"kind": "append", "id": wid, "target": r[1] if r[2] == "ru" else r[0], "add": word})
    return out


def apply_linked(db, side_of_targets: str, items: List[dict], title: str) -> Tuple[int, int]:
    """
    Дописать / создать статьи другой части одной записью журнала (откат — во вкладке «Журнал»).
    side_of_targets — часть, в которой правятся статьи (ct / ru). Возвращает (дописано, создано).
    """
    if not items:
        return 0, 0
    direction = "ru_ct" if side_of_targets == "ru" else "ct_ru"
    import_id = db.create_import_record(title, "edit", direction=direction)
    appended = created = 0
    col = "crimean_tatar" if side_of_targets == "ru" else "russian"      # где в статье этой части перевод
    with db._connect() as conn:
        _cols(conn)
        for it in items:
            if it["kind"] == "append":
                r = conn.execute(f"SELECT {col} FROM words WHERE id = ?", (it["id"],)).fetchone()
                if not r or mentions(r[0], it["add"]) or not _snapshot(conn, import_id, it["id"], "updated"):
                    continue
                body = (r[0] or "").rstrip(" ;.")
                conn.execute(f"UPDATE words SET {col} = ?, import_id = ?, updated_at = datetime('now') WHERE id = ?",
                             (f"{body}; {it['add']}" if body else it["add"], import_id, it["id"]))
                appended += 1
            else:
                kt, ru = (it["add"], it["target"]) if side_of_targets == "ru" else (it["target"], it["add"])
                cur = conn.execute("INSERT INTO words (crimean_tatar, russian, tags, import_id, entry_lang, is_verified) "
                                   "VALUES (?,?,?,?,?,0)", (kt, ru, "", import_id, side_of_targets))
                conn.execute("INSERT INTO import_snapshots (import_id, word_id, action) VALUES (?,?,'added')", (import_id, cur.lastrowid))
                created += 1
    db.finish_import_record(import_id, created, appended, 0, status="success")
    db.rebuild_fts()
    return appended, created
