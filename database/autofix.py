"""Автоматические исправления находок «Проверки базы» (владелец 2026-10-21: «исправь автоматически всё что можно»).

Только механические правки, где решение однозначно; остальное — вручную во вкладке «Проверка базы».
Статьи — одной записью «Журнала» со снимками (откат одной кнопкой, примеры тоже).
Строки фразеологии, сочетаний, терминов в журнал не входят: удалённые сохраняются в
data/autofix-removed-<дата>.json, плюс копия базы перед запуском.
Запуск: py -3.14 -m database.autofix [--apply]
"""
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from database.audit import UK, W, _norm, head_key, homonym_no

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "dictionary.db"
LAT2CYR = str.maketrans("aceopxyACEOPXYTHKMB", "асеорхуАСЕОРХУТНКМВ")
SENSE_START = re.compile(r"^\s*(\d+\.|\d+\)|[а-д]\))\s")


def split_top(body: str):
    out, depth, cur = [], 0, []
    for ch in body:
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth:
            depth -= 1
        if ch == ";" and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def fix_head(h: str) -> str:
    h2 = re.sub(r"\s{2,}", " ", (h or "").strip())
    h2 = re.sub(r"\s*[;:]+$", "", h2)
    # латинские двойники внутри кириллического слова; «хайырI» — римский номер омонима, прилипший к слову
    h2 = re.sub(r"(?<=[А-Яа-яЁё])(III|II|I)\b", lambda m: str(len(m.group(1))), h2)
    h2 = re.sub(r"\b\w*[А-Яа-яЁё]\w*\b", lambda m: m.group(0).translate(LAT2CYR), h2)
    return h2


def fix_punct(body: str) -> str:
    b = re.sub(r";\s*;+", ";", body)
    b = re.sub(r"^\s*[;,]\s*", "", b)
    b = re.sub(r"\s*[;,]\s*$", "", b)
    b = re.sub(r";\s*<>\s*$", "", b)
    b = re.sub(r"\s*<>\s*$", "", b)
    return b.strip()


def dedupe_translations(body: str) -> str:
    main, sep, tail = body.partition("<>")
    segs, seen, keep = split_top(main), set(), []
    for s in segs:
        n = _norm(s)
        if n and len(n) > 2 and n in seen and not SENSE_START.match(s) and not re.match(r"\s*(см|ср)\.", s):
            continue
        seen.add(n)
        keep.append(s)
    new = ";".join(keep)
    return f"{new}{sep}{tail}" if sep else new


def move_after_phras(body: str, side: str, lm) -> str:
    """Одиночные переводы после «<>» (1–2 слова на языке перевода) — в конец основной части, перед «<>»."""
    if "<>" not in body or lm is None:
        return body
    main, _sep, tail = body.partition("<>")
    segs = split_top(tail)
    moved, keep = [], []
    for s in segs:
        ws = [x for x in W.findall(s) if len(x) > 1]
        if 1 <= len(ws) <= 2 and not re.match(r"\s*[а-д]\)", s):
            sc = sum(lm.score(x) for x in ws) / len(ws)
            if (side == "ct" and sc < -2) or (side == "ru" and sc > 2):
                moved.append(s.strip())
                continue
        keep.append(s)
    if not moved:
        return body
    rest = ";".join(keep).strip(" ;")
    main = main.rstrip(" ;")
    new = f"{main}; {'; '.join(moved)}"
    return f"{new}; <> {rest}" if rest else new


def fix_slash_stem(text: str, head: str) -> str:
    """«акъ/макъып» → «акъып», «акъ/макъ» без окончания → «акъмакъ» (заглавие с основой через «/»)."""
    m = re.match(r"\s*([А-Яа-яЁё\-]+)/([А-Яа-яЁё]+)", head or "")
    if not m:
        return text
    stem, rest = m.group(1), m.group(2)

    def rep(x):
        suf = x.group(1)
        return stem + suf if suf else stem + rest
    return re.sub(rf"(?i){re.escape(stem)}/{re.escape(rest)}([а-яёъь]*)", rep, text)


def plan_and_apply(apply: bool):
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        from sync.extract_examples import train
        lm = train()
    except Exception:
        lm = None
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    words = conn.execute("SELECT * FROM words").fetchall()
    ex_by = defaultdict(list)
    for e in conn.execute("SELECT * FROM examples ORDER BY word_id, sort_order, id"):
        ex_by[e["word_id"]].append(e)

    stat = Counter()
    samples = defaultdict(list)
    changes = {}         # word_id → {"head":…, "body":…, "examples":[(kt, ru)]}
    deletes = {}         # word_id → id статьи, в которую перенесены примеры

    def note(kind, before, after):
        stat[kind] += 1
        if len(samples[kind]) < 5:
            samples[kind].append(f"{before[:90]}  →  {after[:90]}")

    # Одинаковые статьи: вторая удаляется, её примеры — в первую
    groups = defaultdict(list)
    for w in words:
        side = "ru" if (w["entry_lang"] or "ct") == "ru" else "ct"
        head = w["russian"] if side == "ru" else w["crimean_tatar"]
        body = w["crimean_tatar"] if side == "ru" else w["russian"]
        groups[(side, head_key(head), _norm(body))].append(w)
    for (side, k, b), ws in groups.items():
        if k and b and len(ws) > 1:
            for w in ws[1:]:
                deletes[w["id"]] = ws[0]["id"]
                note("одинаковые статьи: удалена копия", w["russian"] if side == "ru" else w["crimean_tatar"],
                     f"остаётся ID {ws[0]['id']}")

    left = Counter()
    for w in words:
        if w["id"] not in deletes:
            sd = "ru" if (w["entry_lang"] or "ct") == "ru" else "ct"
            left[(sd, head_key(w["russian"] if sd == "ru" else w["crimean_tatar"]))] += 1
    kept_after_dup = set(deletes.values())

    for w in words:
        if w["id"] in deletes:
            continue
        side = "ru" if (w["entry_lang"] or "ct") == "ru" else "ct"
        head = w["russian"] if side == "ru" else w["crimean_tatar"]
        body = (w["crimean_tatar"] if side == "ru" else w["russian"]) or ""
        exs = [(e["crimean_tatar"], e["russian"]) for e in ex_by.get(w["id"], [])]
        # примеры удаляемых копий
        for dup, keep in deletes.items():
            if keep == w["id"]:
                exs += [(e["crimean_tatar"], e["russian"]) for e in ex_by.get(dup, [])]
        new_head, new_body, new_exs = head, body, list(exs)

        h = fix_head(head)
        if w["id"] in kept_after_dup and left[(side, head_key(head))] == 1 and homonym_no(h):
            h = re.sub(r"\s*(\d+|I{1,3}|IV)(?=\s*(\(|,|$))", "", h, count=1)   # «мутлакъ1» → «мутлакъ»
        if h != head:
            note("заглавие: пробелы, знаки, латиница", head, h)
            new_head = h
        b = dedupe_translations(new_body)
        if b != new_body:
            note("повтор перевода убран", new_body, b)
            new_body = b
        b = move_after_phras(new_body, side, lm)
        if b != new_body:
            note("переводы перенесены перед «<>»", new_body[-90:], b[-90:])
            new_body = b
        b = fix_punct(new_body)
        if b != new_body and _norm(b) == _norm(new_body):
            note("лишние «;» и пустые куски", new_body[-60:], b[-60:])
            new_body = b
        # остатки украинского: одиночное «і»/«й» между «;» и куски целиком на украинском (не первый кусок)
        main, sep, tail = new_body.partition("<>")
        segs = split_top(main)
        def ukr(s_):
            ws_ = W.findall(s_)
            return (UK.search(s_) and not SENSE_START.match(s_) and not re.search(r"[ыэъё]", s_) and len(ws_) <= 6
                    and not (lm and any(lm.score(x) > 2 for x in ws_ if not UK.search(x))))
        keep = [segs[0]] + [s_ for s_ in segs[1:] if not ukr(s_)]
        cleaned = ";".join(keep)
        cleaned = re.sub(r"\s+[іi]\s*(?=;|$)", "", cleaned)
        cleaned = f"{cleaned}{sep}{tail}" if sep else cleaned
        if cleaned != new_body:
            note("остатки украинского убраны", new_body[:90], cleaned[:90])
            new_body = cleaned
        # примеры: дробь из заглавия, перепутанные стороны, повторы
        fixed, seen = [], set()
        for kt, ru in new_exs:
            k2, r2 = fix_slash_stem(kt, head), fix_slash_stem(ru, head)
            if (k2, r2) != (kt, ru):
                note("пример: «акъ/макъып» → «акъып»", kt, k2)
            if lm and len(W.findall(k2)) >= 2 and len(W.findall(r2)) >= 2:
                sk = sum(lm.score(x) for x in W.findall(k2)) / len(W.findall(k2))
                sr = sum(lm.score(x) for x in W.findall(r2)) / len(W.findall(r2))
                if sk < -2 and sr > 2:
                    note("пример: стороны переставлены", f"{k2} | {r2}", f"{r2} | {k2}")
                    k2, r2 = r2, k2
            key = (_norm(k2), _norm(r2))
            if key in seen:
                note("повтор примера убран", f"{k2} — {r2}", "—")
                continue
            seen.add(key)
            fixed.append((k2, r2))
        b = fix_slash_stem(new_body, head)
        if b != new_body:
            note("текст: «акъ/макъып» → «акъып»", new_body[:90], b[:90])
            new_body = b
        if (new_head, new_body, fixed) != (head, body, exs) or any(d for d, k_ in deletes.items() if k_ == w["id"]):
            changes[w["id"]] = (w, side, new_head, new_body, fixed)

    # Фразеология, сочетания, термины: одинаковые строки в одной части
    extra_del = []
    for table in ("phraseology", "collocations", "terms"):
        lang = "coalesce(entry_lang,'ct')" if table != "terms" else "'ct'"
        g = defaultdict(list)
        for r in conn.execute(f"SELECT *, {lang} AS _lang FROM {table} ORDER BY id"):
            g[(r["_lang"], _norm(r["crimean_tatar"]), _norm(r["russian"]))].append(r)
        for (_l, k, _r), rows in g.items():
            if k and len(rows) > 1:
                best = max(rows, key=lambda r: len((r["crimean_tatar"] or "") + (r["russian"] or "")))
                for r in rows:
                    if r["id"] != best["id"]:
                        extra_del.append((table, dict(r)))
                        note(f"{table}: повтор удалён", r["crimean_tatar"], f"остаётся ID {best['id']}")

    print(f"Статей изменить: {len(changes)}, удалить копий: {len(deletes)}, строк фразеологии/сочетаний/терминов удалить: {len(extra_del)}")
    for k, v in stat.most_common():
        print(f"\n{v:>6}  {k}")
        for s in samples[k]:
            print(f"          {s}")
    if not apply:
        return
    stamp = datetime.now().strftime("%Y-%m-%d")
    src = sqlite3.connect(DB)
    dst = sqlite3.connect(ROOT / "_backup_before_qirim_sync" / f"dictionary-before-autofix-{stamp}.db")
    src.backup(dst)
    dst.close()
    src.close()
    cur = conn.execute("INSERT INTO import_log (filename, file_type, status, direction) VALUES (?,?,?,?)",
                       ("Проверка базы: автоматические исправления", "edit", "running", "ct_ru"))
    iid = cur.lastrowid

    def snap(w, action):
        prev = conn.execute("SELECT crimean_tatar, russian FROM examples WHERE word_id=? ORDER BY sort_order, id",
                            (w["id"],)).fetchall()
        conn.execute("""INSERT INTO import_snapshots (import_id, word_id, action, prev_crimean_tatar, prev_russian,
                        prev_part_of_speech, prev_definition_ct, prev_definition_ru, prev_transcription, prev_tags,
                        prev_is_verified, prev_entry_lang, prev_examples) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (iid, w["id"], action, w["crimean_tatar"], w["russian"], w["part_of_speech"], w["definition_ct"],
                      w["definition_ru"], w["transcription"], w["tags"], w["is_verified"], w["entry_lang"],
                      json.dumps([[e[0], e[1]] for e in prev], ensure_ascii=False)))

    for wid, (w, side, h, b, exs) in changes.items():
        snap(w, "updated")
        kt, ru = (b, h) if side == "ru" else (h, b)
        conn.execute("UPDATE words SET crimean_tatar=?, russian=?, import_id=? WHERE id=?", (kt, ru, iid, wid))
        conn.execute("DELETE FROM examples WHERE word_id=?", (wid,))
        for i, (a, r) in enumerate(exs):
            conn.execute("INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                         (wid, a, r, i))
    for wid in deletes:
        w = conn.execute("SELECT * FROM words WHERE id=?", (wid,)).fetchone()
        snap(w, "deleted")
        conn.execute("DELETE FROM examples WHERE word_id=?", (wid,))
        conn.execute("DELETE FROM words WHERE id=?", (wid,))
    for table, r in extra_del:
        conn.execute(f"DELETE FROM {table} WHERE id=?", (r["id"],))
    (ROOT / "data" / f"autofix-removed-{stamp}.json").write_text(
        json.dumps([{"table": t, "row": r} for t, r in extra_del], ensure_ascii=False, indent=1), encoding="utf-8")
    conn.execute("UPDATE import_log SET status='success', words_updated=?, words_failed=0, imported_at=? WHERE id=?",
                 (len(changes) + len(deletes), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), iid))
    conn.commit()
    print(f"\nГотово: журнал #{iid}; удалённые строки доп. таблиц — data/autofix-removed-{stamp}.json")


if __name__ == "__main__":
    plan_and_apply("--apply" in sys.argv)
