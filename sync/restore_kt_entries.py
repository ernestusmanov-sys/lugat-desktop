"""Восстановление статей КТ→РУ, испорченных импортами РУ→КТ 13.04.2026.

Баг (исправлен в DatabaseManager.bulk_insert): РУ→КТ импорт искал дубль по полю russian без учёта направления,
находил статью КТ→РУ, где это слово — перевод, и превращал её в РУ→КТ. Статья пропадала из части КТ→РУ.

Испорченная статья — сейчас РУ→КТ, её обновлял РУ→КТ импорт, а была она КТ→РУ: из базовой части словаря
(id < 32945 — до журнала импортов; там были только КТ→РУ статьи) или добавлена импортом КТ→РУ.
Восстановление — одна запись в журнале импортов (откат во вкладке «Журнал»):
  • статья с тем же id возвращается к виду до первого РУ→КТ импорта (снимок в import_snapshots), направление КТ→РУ;
  • её нынешний РУ→КТ вид добавляется отдельной статьёй — то, что принёс импорт, не пропадает
    (если такой РУ→КТ статьи в словаре ещё нет).

  py -3.14 sync/restore_kt_entries.py <dictionary.db> [--apply]
Без --apply — только отчёт.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from database.db_manager import DatabaseManager  # noqa: E402

BASE_MAX_ID = 32945  # первая статья, добавленная импортом (import_snapshots 'added', import_log 1)

FIND = f"""
WITH first_ru AS (
    SELECT s.word_id, min(s.id) AS sid FROM import_snapshots s JOIN import_log l ON l.id = s.import_id
    WHERE s.action = 'updated' AND l.direction = 'ru_ct' AND l.status != 'rolled_back' GROUP BY s.word_id),
ct_added AS (
    SELECT DISTINCT s.word_id FROM import_snapshots s JOIN import_log l ON l.id = s.import_id
    WHERE s.action = 'added' AND l.direction = 'ct_ru')
SELECT w.*, s.prev_crimean_tatar, s.prev_russian, s.prev_part_of_speech, s.prev_definition_ct,
       s.prev_definition_ru, s.prev_transcription, s.prev_tags, s.prev_is_verified
FROM words w JOIN first_ru f ON f.word_id = w.id JOIN import_snapshots s ON s.id = f.sid
WHERE w.entry_lang = 'ru' AND (w.id < {BASE_MAX_ID} OR w.id IN (SELECT word_id FROM ct_added))
ORDER BY w.id
"""


def main(path: str, apply: bool):
    db = DatabaseManager(Path(path))
    with db._connect() as conn:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_word ON import_snapshots(word_id)")
    with db._connect() as conn:
        rows = conn.execute(FIND).fetchall()
    print(f"{path}: испорченных статей {len(rows)}")
    for r in rows[:8]:
        print(f"  #{r['id']}: было КТ→РУ «{r['prev_crimean_tatar']}» — {r['prev_russian'][:50]!r}; "
              f"сейчас РУ→КТ «{r['russian']}» — {r['crimean_tatar'][:40]!r}")
    if not apply or not rows:
        return
    import_id = db.create_import_record("Восстановление статей КТ→РУ, испорченных импортами РУ→КТ 13.04.2026", "restore",
                                        direction="ct_ru")
    restored = added = same = 0
    with db._connect() as conn:
        for r in rows:
            # 1. Нынешний РУ→КТ вид — отдельной статьёй, если такой ещё нет.
            dup = conn.execute("SELECT 1 FROM words WHERE entry_lang = 'ru' AND id != ? AND russian = ? AND crimean_tatar = ?",
                               (r["id"], r["russian"], r["crimean_tatar"])).fetchone()
            if dup:
                same += 1
            else:
                cur = conn.execute("""
                    INSERT INTO words (crimean_tatar, russian, part_of_speech, definition_ct, definition_ru,
                                       transcription, tags, is_verified, import_id, entry_lang)
                    VALUES (?,?,?,?,?,?,?,?,?, 'ru')""",
                    (r["crimean_tatar"], r["russian"], r["part_of_speech"], r["definition_ct"], r["definition_ru"],
                     r["transcription"], r["tags"], r["is_verified"], import_id))
                conn.execute("INSERT INTO import_snapshots (import_id, word_id, action) VALUES (?,?,'added')", (import_id, cur.lastrowid))
                added += 1
            # 2. Статья с тем же id — как до РУ→КТ импорта, КТ→РУ. Снимок нынешнего вида — для отката.
            conn.execute("""
                INSERT INTO import_snapshots (import_id, word_id, action, prev_crimean_tatar, prev_russian, prev_part_of_speech,
                    prev_definition_ct, prev_definition_ru, prev_transcription, prev_tags, prev_is_verified, prev_entry_lang)
                VALUES (?,?,'updated',?,?,?,?,?,?,?,?,'ru')""",
                (import_id, r["id"], r["crimean_tatar"], r["russian"], r["part_of_speech"], r["definition_ct"],
                 r["definition_ru"], r["transcription"], r["tags"], r["is_verified"]))
            conn.execute("""
                UPDATE words SET crimean_tatar=?, russian=?, part_of_speech=?, definition_ct=?, definition_ru=?,
                                 transcription=?, tags=?, is_verified=?, import_id=?, entry_lang='ct'
                WHERE id=?""",
                (r["prev_crimean_tatar"], r["prev_russian"], r["prev_part_of_speech"] or "", r["prev_definition_ct"] or "",
                 r["prev_definition_ru"] or "", r["prev_transcription"] or "", r["prev_tags"] or "",
                 r["prev_is_verified"] or 0, import_id, r["id"]))
            restored += 1
    db.finish_import_record(import_id, added, restored, 0, status="success",
                            error=f"РУ→КТ статья уже была: {same}" if same else "")
    db.rebuild_fts()
    with db._connect() as conn:
        print("после:", conn.execute("SELECT entry_lang, count(*) FROM words GROUP BY 1").fetchall())
    print(f"восстановлено КТ→РУ: {restored}; РУ→КТ добавлено отдельно: {added}; РУ→КТ уже было: {same}; журнал #{import_id}")


if __name__ == "__main__":
    main(sys.argv[1], "--apply" in sys.argv)
