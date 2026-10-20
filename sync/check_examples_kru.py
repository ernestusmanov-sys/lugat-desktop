"""Сверка вынесенных примеров с КРУ от Эрнеста (владелец 2026-10-20: «сверять надо с КРУ от Эрнеста»).

КРУ от Эрнеста — «Ноутбук\\КРУ Лемара в печать от Эрнеса» (2017–2018), основная редакция; разобрана в
qirim_tilim/archive-work/phase0/parsed/krt-rus/2017. Для каждой статьи КТ→РУ Lügat с таким же заглавием
сравниваются её примеры (таблица examples) с примерами статьи КРУ: совпадение — по русскому переводу.

  верно            — пример КРУ вынесен, граница та же (крымскотатарская часть совпадает по словам);
  граница          — пример КРУ вынесен, но граница сдвинута;
  в тексте         — русский перевод примера КРУ остался в тексте статьи (не вынесен);
  нет в Lügat      — примера КРУ нет ни в тексте, ни в примерах;
  лишний           — вынесенный пример, русской части которого в КРУ нет (Lügat богаче или ошибка).

Запуск: py -3.14 -m sync.check_examples_kru [--fix]
  --fix — по КРУ от Эрнеста: поправить сдвинутые границы и вынести примеры, оставшиеся в тексте
          (одной записью «Журнала» со снимками, откат одной кнопкой).
"""
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KRU = ROOT / "qirim_tilim" / "archive-work" / "phase0" / "parsed" / "krt-rus" / "2017"
DB = ROOT / "data" / "dictionary.db"
W = re.compile(r"[А-Яа-яЁёA-Za-z0-9]+")


LABELS = re.compile(r"(?:^|\s)[а-яё]{1,9}\.(?=\s|$)")


def norm(t: str) -> str:
    """Для сравнения: без ударений, «ё», скобок-вариантов, помет, регистра и пунктуации."""
    t = (t or "").replace("́", "").replace("­", "").lower().replace("ё", "е")
    while re.search(r"\([^()]*\)", t):
        t = re.sub(r"\([^()]*\)", " ", t)
    t = LABELS.sub(" ", t)
    return " ".join(W.findall(t))


def key(h: str) -> str:
    h = (h or "").replace("́", "").lower().strip()
    h = re.sub(r"\s*\(.*$", "", h)
    return re.sub(r"\d+$", "", h.split(",")[0]).strip()


def load_kru():
    """заглавие → [(кт, [ру…], фразеология?)] — примеры статьи (тильда раскрыта разбором)."""
    by = defaultdict(list)
    for f in sorted(KRU.glob("*.json")):
        for e in json.load(open(f, encoding="utf-8")):
            hw = (e.get("headword") or {}).get("lemma") or ""
            exs = ([(x, False) for s in e.get("senses") or [] for x in s.get("examples") or []]
                   + [(x, True) for x in e.get("phraseology") or []])
            for x, phr in exs:
                if x.get("kt") and x.get("ru"):
                    by[key(hw)].append((x["kt"], [r for r in x["ru"] if r], phr))
    return by


def run(fix: bool):
    sys.stdout.reconfigure(encoding="utf-8")
    kru = load_kru()
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    st = Counter()
    samples = defaultdict(list)
    fixes = []          # (word_id, новый текст, новые примеры, причина)
    for w in conn.execute("SELECT id, crimean_tatar, russian FROM words WHERE coalesce(entry_lang,'ct')='ct'"):
        ref = kru.get(key(w["crimean_tatar"]))
        if not ref:
            continue
        st["статей КРУ найдено в Lügat"] += 1
        exs = conn.execute("SELECT id, crimean_tatar, russian FROM examples WHERE word_id=? ORDER BY sort_order, id",
                           (w["id"],)).fetchall()
        ex_by_ru = {norm(e["russian"]): e for e in exs}
        body_n = norm(w["russian"])
        used = set()
        for kt, rus, phr in ref:
            ru_n = norm(rus[0])
            if len(ru_n) < 3:
                continue
            if phr:                     # фразеология после «<>» намеренно остаётся в тексте статьи
                st["фразеология КРУ (в тексте, как задумано)"] += 1
                continue
            st["примеров в КРУ"] += 1
            hit = next((ex_by_ru[k] for k in ex_by_ru if k == ru_n or k.endswith(" " + ru_n) or k.startswith(ru_n)), None)
            if hit is not None:
                used.add(hit["id"])
                if norm(hit["crimean_tatar"]) == norm(kt) or norm(hit["crimean_tatar"]).split()[-1:] == norm(kt).split()[-1:]:
                    st["верно"] += 1
                else:
                    st["граница"] += 1
                    samples["граница"].append(f"{w['crimean_tatar']}: Lügat «{hit['crimean_tatar']} | {hit['russian']}»  КРУ «{kt} | {rus[0]}»")
            elif f" {ru_n} " in f" {body_n} ":
                st["в тексте"] += 1
                samples["в тексте"].append(f"{w['crimean_tatar']}: {kt} — {rus[0]}")
            else:
                st["нет в Lügat"] += 1
        st["лишний"] += sum(1 for e in exs if e["id"] not in used)
    found = st["верно"] + st["граница"]
    print("Сверка примеров с КРУ от Эрнеста (КРУ Лемара в печать от Эрнеса, 2017–2018)")
    for k in ("статей КРУ найдено в Lügat", "фразеология КРУ (в тексте, как задумано)", "примеров в КРУ", "верно",
              "граница", "в тексте", "нет в Lügat", "лишний"):
        print(f"  {k:28} {st[k]:>7}")
    if found:
        print(f"  точность границы: {st['верно'] / found:.1%}; вынесено из примеров КРУ, что есть в Lügat: "
              f"{found / max(1, found + st['в тексте']):.1%}")
    for k in ("граница", "в тексте"):
        print(f"\n  {k} — примеры:")
        for s in samples[k][:10]:
            print("   ", s)
    return st


# ── Исправление по КРУ от Эрнеста ────────────────────────────────────────────
def _tokens(raw: str):
    """[(нормализованное слово, конец в raw)] — слова вне скобок."""
    out, depth = [], 0
    for m in re.finditer(r"\(|\)|" + W.pattern, raw):
        t = m.group(0)
        if t == "(":
            depth += 1
        elif t == ")":
            depth = max(0, depth - 1)
        elif not depth:
            out.append((t.lower().replace("ё", "е").replace("́", ""), m.end()))
    return out


def resplit(e_kt: str, e_ru: str, kt: str):
    """Пример Lügat с границей не по КРУ → (кт, ру) по КРУ, если слова КРУ — начало примера."""
    raw = f"{e_kt} {e_ru}"
    toks, want = _tokens(raw), norm(kt).split()
    if not want or len(toks) <= len(want) or [t for t, _e in toks[:len(want)]] != want:
        return None
    end = toks[len(want) - 1][1]
    while end < len(raw) and raw[end] in "!?.,…":          # знак препинания — к своей фразе
        end += 1
    # скобка сразу после крымскотатарской части («(или …)») — к ней
    rest = raw[end:]
    m = re.match(r"\s*\([^()]*\)", rest)
    if m and re.search(r"\b(или|диал\.)", m.group(0)):
        end += m.end()
    a, b = raw[:end].strip(" ,;"), raw[end:].strip(" ,;")
    return (a, b) if a and b and (a, b) != (e_kt.strip(), e_ru.strip()) else None


def fix_run():
    from sync.extract_examples import INNER_SENSE, REF, SENSE, split_top
    from datetime import datetime
    sys.stdout.reconfigure(encoding="utf-8")
    kru = load_kru()
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    plan = []           # (word, новый текст, [(id|None, кт, ру)] итоговые примеры)
    n_resplit = n_moved = 0
    for w in conn.execute("SELECT * FROM words WHERE coalesce(entry_lang,'ct')='ct'").fetchall():
        ref = [(kt, rus) for kt, rus, phr in kru.get(key(w["crimean_tatar"]), []) if not phr and rus]
        if not ref:
            continue
        exs = conn.execute("SELECT id, crimean_tatar, russian FROM examples WHERE word_id=? ORDER BY sort_order, id",
                           (w["id"],)).fetchall()
        new_exs = [[e["id"], e["crimean_tatar"], e["russian"]] for e in exs]
        changed = False
        # 1. Граница сдвинута — перестроить по КРУ
        for item in new_exs:
            for kt, rus in ref:
                if norm(item[1]) == norm(kt):
                    break
                r = resplit(item[1], item[2], kt)
                if r and norm(rus[0]) and norm(r[1]).startswith(norm(rus[0]).split()[0]):
                    item[1], item[2] = r
                    n_resplit += 1
                    changed = True
                    break
        # 2. Пример КРУ остался в тексте — вынести: граница там, где начинается русский перевод из КРУ
        main, sep, tail = w["russian"].partition("<>")
        segs = split_top(main)
        keep = []
        for seg in segs:
            st_ = seg.strip()
            moved = False
            if st_ and not REF.match(st_) and not SENSE.match(st_) and not INNER_SENSE.search(st_):
                low = st_.lower().replace("ё", "е")
                for kt, rus in ref:
                    ru0 = rus[0].strip().lower().replace("ё", "е")
                    if len(norm(ru0)) < 3:
                        continue
                    idx = low.find(ru0)
                    if idx <= 0:
                        continue
                    left, right = st_[:idx].strip(" ,–-"), st_[idx:].strip()
                    lw, kw = norm(left).split(), norm(kt).split()
                    # левая часть — та же фраза КРУ: последнее слово с той же основой, половина слов общие
                    if (not lw or not kw or lw[-1][:4] != kw[-1][:4]
                            or len(set(lw) & set(kw)) < max(1, len(kw) // 2) or left.count("(") != left.count(")")):
                        continue
                    new_exs.append([None, left, right])
                    n_moved += 1
                    moved = changed = True
                    break
            if not moved:
                keep.append(seg)
        if changed:
            new_body = "; ".join(x.strip() for x in keep if x.strip())
            if sep:
                new_body = f"{new_body}; <>{tail}" if new_body else f"<>{tail}"
            plan.append((w, new_body, new_exs))
    print(f"По КРУ от Эрнеста: границ перестроено {n_resplit}, примеров вынесено из текста {n_moved}, статей {len(plan)}")
    for w, nb, ex in plan[:12]:
        print(f"\n== {w['crimean_tatar']}")
        for _id, a, b in ex[-4:]:
            print(f"   {a}  —  {b}")
    if "--dry" in sys.argv or not plan:
        return
    cur = conn.execute("INSERT INTO import_log (filename, file_type, status, direction) VALUES (?,?,?,?)",
                       ("Примеры: сверка с КРУ от Эрнеста (границы и вынос)", "edit", "running", "ct_ru"))
    import_id = cur.lastrowid
    for w, nb, ex in plan:
        prev = conn.execute("SELECT crimean_tatar, russian FROM examples WHERE word_id=? ORDER BY sort_order, id",
                            (w["id"],)).fetchall()
        conn.execute("""INSERT INTO import_snapshots (import_id, word_id, action, prev_crimean_tatar, prev_russian,
                        prev_part_of_speech, prev_definition_ct, prev_definition_ru, prev_transcription, prev_tags,
                        prev_is_verified, prev_entry_lang, prev_examples) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (import_id, w["id"], "updated", w["crimean_tatar"], w["russian"], w["part_of_speech"],
                      w["definition_ct"], w["definition_ru"], w["transcription"], w["tags"], w["is_verified"],
                      w["entry_lang"], json.dumps([[e[0], e[1]] for e in prev], ensure_ascii=False)))
        conn.execute("UPDATE words SET russian=?, import_id=? WHERE id=?", (nb, import_id, w["id"]))
        conn.execute("DELETE FROM examples WHERE word_id=?", (w["id"],))
        for i, (_id, a, b) in enumerate(ex):
            conn.execute("INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                         (w["id"], a, b, i))
    conn.execute("UPDATE import_log SET status='success', words_updated=?, imported_at=? WHERE id=?",
                 (len(plan), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), import_id))
    conn.commit()
    print(f"\nГотово: запись журнала #{import_id}")


# ── Добавление недостающих примеров из КРУ от Эрнеста ─────────────────────────
def load_kru_entries():
    """[(ключ заглавия, номер омонима, [(kt_raw, [ру…])])] — только примеры значений (без фразеологии)."""
    out = []
    for f in sorted(KRU.glob("*.json")):
        for e in json.load(open(f, encoding="utf-8")):
            hw = e.get("headword") or {}
            raw = " ".join((e.get("body_raw") or "").split())
            exs = []
            for s_ in e.get("senses") or []:
                for x in s_.get("examples") or []:
                    k_, rus = x.get("kt_raw") or x.get("kt") or "", [r for r in x.get("ru") or [] if r]
                    if not k_.strip() or not rus or "/" in k_:
                        continue
                    # В печатном КРУ после русского перевода — украинский через « / »; если «перевод» разбора
                    # стоит сразу после « / », это украинский (русский пропущен) — такой пример не берём.
                    i = raw.find(" ".join(rus[0].split()))
                    if i < 0 or raw[:i].rstrip().endswith("/"):
                        continue
                    exs.append((k_, rus))
            if exs:
                out.append((key(hw.get("lemma") or ""), str(hw.get("homonym") or ""), exs))
    return out


def add_run():
    from datetime import datetime
    from sync.qirim_compare import expand_kt
    from sync.extract_examples import WORD, train
    sys.stdout.reconfigure(encoding="utf-8")
    lm = train()

    def lang_ok(kt: str, ru: str) -> bool:
        """Крымскотатарская часть — уверенно крымскотатарская, русская — русская (отсев склеек разбора)."""
        kw, rw = WORD.findall(kt), WORD.findall(ru)
        if not kw or not rw or max(len(x) for x in kw) > 25:
            return False
        return (sum(lm.score(x) for x in kw) / len(kw) > 0.5) and (sum(lm.score(x) for x in rw) / len(rw) < -1.0)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    words = conn.execute("SELECT * FROM words WHERE coalesce(entry_lang,'ct')='ct'").fetchall()
    by_key = defaultdict(list)
    for w in words:
        by_key[key(w["crimean_tatar"])].append(w)
    kru = defaultdict(list)                       # ключ → [(омоним, примеры)]
    for k, hom, exs in load_kru_entries():
        kru[k].append((hom, exs))
    plan, skipped_ambig = [], 0
    for k, entries in kru.items():
        arts = by_key.get(k, [])
        if not arts:
            continue
        for hom, exs in entries:
            # Статья Lügat: тот же номер омонима («а1» ↔ омоним 1); если статья одна — она
            if len(arts) == 1:
                w = arts[0]
            else:
                cand = [a_ for a_ in arts if re.search(rf"{hom}\s*(\(|$)", a_["crimean_tatar"].strip())] if hom else []
                if len(cand) != 1:
                    skipped_ambig += 1
                    continue
                w = cand[0]
            plan.append((w, exs))
    # Что добавить: перевода нет ни в примерах, ни в тексте статьи, и крымскотатарской фразы тоже нет
    add = defaultdict(list)
    for w, exs in plan:
        have = conn.execute("SELECT crimean_tatar, russian FROM examples WHERE word_id=?", (w["id"],)).fetchall()
        have_ru = {norm(r) for _k, r in have}
        have_kt = {norm(k_) for k_, _r in have}
        body = f" {norm(w['russian'])} "
        for kt_raw, rus in exs:
            kt = expand_kt(w["crimean_tatar"], kt_raw).strip()
            ru = "; ".join(r.strip() for r in rus)
            ru_n, kt_n = norm(rus[0]), norm(kt)
            if len(ru_n) < 2 or not kt_n or "~" in kt or not lang_ok(kt, ru):
                continue
            if (ru_n in have_ru or any(h.startswith(ru_n) or ru_n.startswith(h) for h in have_ru if h)
                    or kt_n in have_kt or f" {ru_n} " in body or f" {kt_n} " in body
                    or any(norm(e_[1]) == kt_n for e_ in add[w["id"]])):
                continue
            add[w["id"]].append((w, kt, ru))
    total = sum(len(v) for v in add.values())
    print(f"Из КРУ от Эрнеста: добавить примеров {total} в {len(add)} статей; неоднозначных омонимов пропущено {skipped_ambig}")
    for wid, items in list(add.items())[:15]:
        print(f"\n== {items[0][0]['crimean_tatar']}")
        for _w, kt, ru in items[:4]:
            print(f"   + {kt}  —  {ru}")
    if "--dry" in sys.argv or not add:
        return
    cur = conn.execute("INSERT INTO import_log (filename, file_type, status, direction) VALUES (?,?,?,?)",
                       ("Примеры из КРУ от Эрнеста — недостающие", "edit", "running", "ct_ru"))
    import_id = cur.lastrowid
    for wid, items in add.items():
        w = items[0][0]
        prev = conn.execute("SELECT crimean_tatar, russian, sort_order FROM examples WHERE word_id=? ORDER BY sort_order, id",
                            (wid,)).fetchall()
        conn.execute("""INSERT INTO import_snapshots (import_id, word_id, action, prev_crimean_tatar, prev_russian,
                        prev_part_of_speech, prev_definition_ct, prev_definition_ru, prev_transcription, prev_tags,
                        prev_is_verified, prev_entry_lang, prev_examples) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (import_id, wid, "updated", w["crimean_tatar"], w["russian"], w["part_of_speech"],
                      w["definition_ct"], w["definition_ru"], w["transcription"], w["tags"], w["is_verified"],
                      w["entry_lang"], json.dumps([[e[0], e[1]] for e in prev], ensure_ascii=False)))
        start = (max(e[2] for e in prev) + 1) if prev else 0
        for i, (_w, kt, ru) in enumerate(items):
            conn.execute("INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                         (wid, kt, ru, start + i))
        conn.execute("UPDATE words SET import_id=? WHERE id=?", (import_id, wid))
    conn.execute("UPDATE import_log SET status='success', words_updated=?, imported_at=? WHERE id=?",
                 (len(add), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), import_id))
    conn.commit()
    print(f"\nГотово: запись журнала #{import_id}")


if __name__ == "__main__":
    if "--fix" in sys.argv:
        fix_run()
    elif "--add" in sys.argv:
        add_run()
    else:
        run(False)
