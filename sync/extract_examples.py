"""Теги и примеры из текста статей (владелец 2026-10-20: «заполни теги и вынеси примеры отдельно»).

Теги — пометы статьи («бот.», «уст.», «Судак. диал.») полными словами в поле tags; текст статьи не меняется.

Примеры — куски статьи между «;» вида «балыкъчы къайыгъы рыбацкая лодка» (КТ→РУ: крымскотатарская фраза,
затем перевод; РУ→КТ — наоборот) уходят из текста в таблицу examples. Язык каждого слова определяет
наивный байесовский классификатор по буквосочетаниям, обученный на разобранных словарях архива
(qirim_tilim/archive-work/phase0/parsed — копия в папке Lügat). Не трогаются: куски с номером значения
(«2. малый»), отсылки («см.», «ср.»), фразеология после «<>», всё, где граница языков неуверенная.

Всё — одной записью в «Журнале» со снимками «как было» (текст и примеры): откат одной кнопкой.
Запуск: py -3.14 -m sync.extract_examples [--apply]   (без --apply — только отчёт)
"""
import json
import math
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSED = ROOT / "qirim_tilim" / "archive-work" / "phase0" / "parsed"
DB = ROOT / "data" / "dictionary.db"
WORD = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґA-Za-z][А-Яа-яЁёІіЇїЄєҐґA-Za-z\-­́]*")   # латиница внутри слов попадается («cъев»)

# ── Теги ─────────────────────────────────────────────────────────────────────
TAGS = {
    "уст.": "устаревшее", "диал.": "диалектное", "разг.": "разговорное", "перен.": "переносное",
    "прост.": "просторечное", "книжн.": "книжное", "высок.": "высокое", "поэт.": "поэтическое",
    "нар.-поэт.": "народно-поэтическое", "шутл.": "шутливое", "ирон.": "ироническое", "груб.": "грубое",
    "бран.": "бранное", "неодобр.": "неодобрительное", "ласк.": "ласкательное", "уменьш.": "уменьшительное",
    "уменьш.-ласк.": "уменьшительно-ласкательное", "дет.": "детское", "спец.": "специальное",
    "посл.": "пословица", "погов.": "поговорка", "фольк.": "фольклор", "миф.": "мифология",
    "бот.": "ботаника", "зоол.": "зоология", "орн.": "орнитология", "энт.": "энтомология", "ихт.": "ихтиология",
    "анат.": "анатомия", "мед.": "медицина", "фарм.": "фармакология", "био.": "биология", "биол.": "биология",
    "хим.": "химия", "физ.": "физика", "мат.": "математика", "астр.": "астрономия", "астрон.": "астрономия",
    "геогр.": "география", "геол.": "геология", "мин.": "минералогия", "метеор.": "метеорология",
    "прир.": "природа", "тех.": "техника", "эл.": "электротехника", "информ.": "информатика",
    "строит.": "строительство", "архит.": "архитектура", "текст.": "текстиль", "полигр.": "полиграфия",
    "ж.-д.": "железная дорога", "ав.": "авиация", "мор.": "морское", "воен.": "военное",
    "ист.": "история", "этн.": "этнография", "полит.": "политика", "обществ.": "обществознание",
    "право.": "право", "юр.": "право", "эк.": "экономика", "фин.": "финансы", "филос.": "философия",
    "псих.": "психология", "лингв.": "лингвистика", "грам.": "лингвистика", "язык.": "лингвистика",
    "лит.": "литература", "муз.": "музыка", "театр.": "театр", "изо.": "изобразительное искусство",
    "иск.": "искусство", "спорт.": "спорт", "шахм.": "шахматы", "школ.": "школьное", "кул.": "кулинария",
    "с.-х.": "сельское хозяйство", "земл.": "земледелие", "рел.": "религия", "церк.": "церковное",
    "мус.": "мусульманское",
}
# Местные говоры — тег «диалектное» и местность
PLACES = {
    "судак.": "Судак", "судакск.": "Судак", "ускют.": "Ускют", "ускютск.": "Ускют", "ускутск.": "Ускют",
    "керч.": "Керчь", "керченск.": "Керчь", "байдарск.": "Байдары", "коушск.": "Коуш",
    "степ.": "степной говор", "юж.": "южнобережный говор", "южн.": "южнобережный говор",
}
LABEL = re.compile(r"(?:^|[\s(;,])([А-ЯЁа-яё]{1,9}\.(?:-[А-ЯЁа-яё]{1,6}\.)?)(?=[\s,;:)]|$)")


def tags_of(body: str) -> list:
    out = []
    for m in LABEL.finditer(body or ""):
        lab = m.group(1).lower()
        for t in ([TAGS[lab]] if lab in TAGS else ["диалектное", PLACES[lab]] if lab in PLACES else []):
            if t not in out:
                out.append(t)
    return out


# ── Классификатор языка слова ────────────────────────────────────────────────
def _grams(w: str):
    w = f"^{w.lower().replace(chr(0x301), '').replace(chr(0xad), '')}$"
    return [w[i:i + n] for n in (2, 3, 4) for i in range(len(w) - n + 1)]


class LangModel:
    def __init__(self):
        self.c = {"kt": Counter(), "ru": Counter()}
        self.vocab = {"kt": Counter(), "ru": Counter()}

    def feed(self, lang: str, text: str):
        for w in WORD.findall(text or ""):
            w = w.lower()
            self.vocab[lang][w] += 1
            self.c[lang].update(_grams(w))

    def finish(self):
        self.tot = {k: sum(v.values()) for k, v in self.c.items()}
        self.V = len(set(self.c["kt"]) | set(self.c["ru"]))

    def score(self, w: str) -> float:
        """> 0 — крымскотатарское, < 0 — русское."""
        w = w.lower()
        vk, vr = self.vocab["kt"][w], self.vocab["ru"][w]
        if vk + vr >= 3 and (vk == 0 or vr == 0):           # слово встречалось только в одном языке
            return 6.0 if vk else -6.0
        s = 0.0
        for g in _grams(w):
            pk = (self.c["kt"][g] + 1) / (self.tot["kt"] + self.V)
            pr = (self.c["ru"][g] + 1) / (self.tot["ru"] + self.V)
            s += math.log(pk / pr)
        if vk + vr:
            s += 2.0 * math.log((vk + 1) / (vr + 1))
        return max(-6.0, min(6.0, s / 2))


def train() -> LangModel:
    m = LangModel()
    # Обучение — на КРУ 2012: проверка идёт на КРУ от Эрнеста (2017), и она не должна видеть его заранее.
    for f in sorted((PARSED / "krt-rus" / "2012").glob("*.json")):
        for e in json.load(open(f, encoding="utf-8")):
            hw = e.get("headword") or {}
            m.feed("kt", hw.get("lemma") or "")
            for s in e.get("senses") or []:
                for t in s.get("translations") or []:
                    m.feed("ru", t)
                for ex in (s.get("examples") or []) + (e.get("phraseology") or []):
                    m.feed("kt", ex.get("kt") or "")
                    for r in ex.get("ru") or []:
                        m.feed("ru", r)
    for f in sorted((PARSED / "rus-krt" / "2015").glob("*.json")):
        for e in json.load(open(f, encoding="utf-8")):
            hw = e.get("headword") or {}
            m.feed("ru", (hw.get("lemma") or "").replace("/", ""))
            for s in e.get("senses") or []:
                for t in s.get("translations") or []:
                    m.feed("kt", t if isinstance(t, str) else (t.get("text") or ""))
    m.finish()
    return m


# ── Разбор статьи ────────────────────────────────────────────────────────────
REF = re.compile(r"^(см\.|ср\.|срн\.|ант\.|синон\.)", re.I)
SENSE = re.compile(r"^(\d+\.|\d+\)|[а-д]\))\s")
INNER_SENSE = re.compile(r"(?:^|\s)(\d+\.|\d+\)|[а-д]\))\s|—\(")


def split_top(body: str):
    """Куски по «;» вне скобок."""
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


def find_split(seg: str, first: str, m: LangModel, head: str = ""):
    """
    Пример «<first-язык> … <второй язык> …» → (часть1, часть2) или None.
    Голосуют только слова вне скобок; пометы и имена (с заглавной буквы, кроме первого слова) — нейтральны.
    Слово с основой заглавия до первого уверенного слова второго языка — язык заглавия («кенъ автомагистраль»).
    Граница — только вне скобок, перед нейтральными словами, стоящими между частями.
    """
    stem = re.sub(r"\s*\(.*$|\d+$", "", (head or "").lower()).replace("/", "").strip()
    stem = stem.split(",")[0].split()[0][:max(4, len(stem) - 3)] if stem else ""
    toks = []          # (позиция, оценка | None, можно ли ставить границу перед словом)
    depth = 0
    seen_second = False
    stem_used = False                   # основа заглавия засчитывается только первому слову с ней
    paren_lang = {}                     # позиция «(» → язык содержимого (> 0 — первая часть)
    for mt in re.finditer(r"\(|\)|" + WORD.pattern + r"\.?", seg):
        t = mt.group(0)
        if t == "(":
            if depth == 0:
                toks.append((mt.start(), None, True))
                close = seg.find(")", mt.start())
                inner = WORD.findall(seg[mt.start() + 1:close if close > 0 else len(seg)])
                v = sum(m.score(x) for x in inner) / len(inner) if inner else 0.0
                paren_lang[mt.start()] = v if first == "kt" else -v
            depth += 1
            continue
        if t == ")":
            depth = max(0, depth - 1)
            continue
        if depth:
            continue
        w = t.rstrip(".")
        if t.endswith(".") and t.lower() in LABEL_SET or (w[:1].isupper() and toks):
            toks.append((mt.start(), None, True))
            continue
        sc = m.score(w)
        sc = sc if first == "kt" else -sc                          # > 0 — язык первой части
        if stem and len(stem) >= 4 and w.lower().startswith(stem) and not seen_second and not stem_used and sc > -2.5:
            sc = max(sc, 3.0)
            stem_used = True
        if sc < -1.5:
            seen_second = True
        toks.append((mt.start(), sc, True))
    scored = [(p, s) for p, s, _ok in toks if s is not None]
    if len(scored) < 2:
        return None
    best = None
    for i in range(1, len(scored)):
        left, right = scored[:i], scored[i:]
        # Каждое слово — уверенно на своей стороне; на длинной стороне допускается одно сомнительное
        bad_l = sum(1 for _p, s in left if s < 0.5)
        bad_r = sum(1 for _p, s in right if s > -0.5)
        if bad_l > (len(left) > 3) or bad_r > (len(right) > 3):
            continue
        if sum(s for _p, s in left) / len(left) < 1.5 or sum(-s for _p, s in right) / len(right) < 1.5:
            continue
        cand = (i, sum(s for _p, s in left) - sum(s for _p, s in right))
        if best is None or cand[1] > best[1]:
            best = cand
    if not best:
        return None
    i = best[0]
    # Заимствование, одинаковое в обоих языках, на границе: «кенъ автомагистраль | широкая автомагистраль»
    words_at = [WORD.match(seg, p_).group(0).lower() for p_, _s in scored]
    if i < len(scored) - 1 and words_at[i] in words_at[i + 1:] and words_at[i] not in words_at[:i]:
        i += 1
        if i >= len(scored):
            return None
    last_left, pos = scored[i - 1][0], scored[i][0]
    # Нейтральные слова и скобки между частями: имена и пометы («Айше …», «уст. …») — ко второй части,
    # скобка сразу после первой части («(или …)») — к первой.
    between = [p for p, s, _ok in toks if s is None and last_left < p < pos]
    if any(seg[p].isupper() for p in between):
        return None                     # имена между частями — граница неясна («Юсуф ве | Зулейха»)
    for p in between:
        if seg[p] == "(" and (paren_lang.get(p, 0) >= 0 or p and seg[p - 1].isalpha()):
            continue                    # «(или …)» на языке первой части или приклеенная «комюр(и)»                    # скобка на языке первой части («(или …)») — остаётся в первой части
        pos = p
        break
    a, b = seg[:pos].strip(" ,:–-"), seg[pos:].strip(" ,")
    if not a or not b or a.count("(") != a.count(")") or b.count("(") != b.count(")"):
        return None
    return a, b


LABEL_SET = set(TAGS) | set(PLACES) | {"см.", "ср.", "букв.", "досл.", "погов.", "посл.", "эквив.", "означ.",
                                         "напр.", "т.", "е.", "ил.", "и", "т.е."}


def extract(body: str, lang: str, m: LangModel, head: str = ""):
    """→ (новый текст, [(кт, ру)]) — примеры до «<>»."""
    main, sep, tail = body.partition("<>")
    segs = split_top(main)
    keep, examples = [], []
    first = "kt" if lang == "ct" else "ru"
    for n, seg in enumerate(segs):
        s = seg.strip()
        # Первый кусок — перевод статьи («абонент, абонентчи»), не пример: не выносится никогда
        if (n == 0 or not s or REF.match(s) or SENSE.match(s) or INNER_SENSE.search(s)
                or len(WORD.findall(s)) < 2):
            keep.append(seg)
            continue
        sp = find_split(s, first, m, head)
        if not sp:
            keep.append(seg)
            continue
        a, b = sp
        examples.append((a, b) if first == "kt" else (b, a))
    if not examples:
        return body, []
    new = "; ".join(x.strip() for x in keep if x.strip())
    if sep:
        new = f"{new}; <>{tail}" if new else f"<>{tail}"
    return new, examples


# ── Проверка на архиве: примеры известны ─────────────────────────────────────
def validate(m: LangModel, n=3000):
    tp = fp = fn = 0
    bad = []
    # КРУ от Эрнеста — «КРУ Лемара в печать от Эрнеса» (2017–2018), основная редакция (владелец 2026-10-20)
    files = sorted((PARSED / "krt-rus" / "2017").glob("*.json"))
    k = 0
    for f in files:
        for e in json.load(open(f, encoding="utf-8")):
            for s in e.get("senses") or []:
                for t in s.get("translations") or []:
                    if len(WORD.findall(t)) >= 2:
                        k += 1
                        if find_split(t, "kt", m):
                            fp += 1
                            bad.append(("перевод→пример", t))
                for ex in s.get("examples") or []:
                    kt, ru = ex.get("kt") or "", "; ".join(ex.get("ru") or [])
                    if "~" in kt or not kt or not ru:
                        continue
                    k += 1
                    sp = find_split(f"{kt} {ru.split(';')[0]}", "kt", m, (e.get("headword") or {}).get("lemma") or "")
                    if sp and sp[0].strip() == kt.strip():
                        tp += 1
                    else:
                        fn += 1
                        if sp:
                            bad.append(("граница", f"{kt} | {ru} → {sp}"))
            if k >= n:
                return tp, fp, fn, bad
    return tp, fp, fn, bad


def run(apply: bool):
    sys.stdout.reconfigure(encoding="utf-8")
    m = train()
    tp, fp, fn, bad = validate(m)
    wrong = sum(1 for k_, _t in bad if k_ == "граница")
    print(f"Проверка на КРУ от Эрнеста: примеров найдено верно {tp}, с неверной границей {wrong}, оставлено в тексте {fn - wrong}, "
          f"переводов ошибочно приняты за пример {fp}")
    for b in bad[:12]:
        print("   ", b)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT id, crimean_tatar, russian, entry_lang, tags FROM words").fetchall()
    have_ex = {r[0] for r in conn.execute("SELECT DISTINCT word_id FROM examples")}
    changes = []
    tag_n = ex_n = 0
    for r in rows:
        lang = r["entry_lang"] or "ct"
        body = r["russian"] if lang == "ct" else r["crimean_tatar"]
        tags = tags_of(body)
        old_tags = [t.strip() for t in (r["tags"] or "").split(",") if t.strip()]
        new_tags = old_tags + [t for t in tags if t not in old_tags]
        head = r["crimean_tatar"] if lang == "ct" else r["russian"]
        new_body, exs = (body, []) if r["id"] in have_ex else extract(body, lang, m, head)
        if new_tags != old_tags or exs:
            changes.append((r, lang, ", ".join(new_tags), new_body, exs))
            tag_n += new_tags != old_tags
            ex_n += len(exs)
    print(f"Статей с тегами: {tag_n}; примеров вынесено: {ex_n} из {sum(1 for c in changes if c[4])} статей")
    for r, lang, tags, nb, exs in [c for c in changes if c[4]][:15]:
        head = r["crimean_tatar"] if lang == "ct" else r["russian"]
        print(f"\n== {head}  [{tags}]\n   текст: {nb[:200]}")
        for a, b in exs[:5]:
            print(f"   пример: {a}  —  {b}")
    if not apply:
        return
    from datetime import datetime
    cur = conn.execute("INSERT INTO import_log (filename, file_type, status, direction) VALUES (?,?,?,?)",
                       ("Теги из помет и примеры из текста статей", "edit", "running", "ct_ru"))
    import_id = cur.lastrowid
    for r, lang, tags, nb, exs in changes:
        w = conn.execute("SELECT * FROM words WHERE id=?", (r["id"],)).fetchone()
        prev_ex = conn.execute("SELECT crimean_tatar, russian FROM examples WHERE word_id=? ORDER BY sort_order, id",
                               (r["id"],)).fetchall()
        conn.execute("""INSERT INTO import_snapshots (import_id, word_id, action, prev_crimean_tatar, prev_russian,
                        prev_part_of_speech, prev_definition_ct, prev_definition_ru, prev_transcription, prev_tags,
                        prev_is_verified, prev_entry_lang, prev_examples) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (import_id, w["id"], "updated", w["crimean_tatar"], w["russian"], w["part_of_speech"],
                      w["definition_ct"], w["definition_ru"], w["transcription"], w["tags"], w["is_verified"],
                      w["entry_lang"], json.dumps([[e[0], e[1]] for e in prev_ex], ensure_ascii=False)))
        col = "russian" if lang == "ct" else "crimean_tatar"
        conn.execute(f"UPDATE words SET tags=?, {col}=?, import_id=? WHERE id=?", (tags, nb, import_id, r["id"]))
        start = len(prev_ex)
        for i, (kt, ru) in enumerate(exs):
            conn.execute("INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                         (r["id"], kt, ru, start + i))
    conn.execute("UPDATE import_log SET status='success', words_updated=?, imported_at=? WHERE id=?",
                 (len(changes), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), import_id))
    conn.commit()
    print(f"\nГотово: запись журнала #{import_id}, статей изменено {len(changes)}")


def restore_first_segments(backup_db: Path, apply: bool):
    """Исправление выноса 2026-10-20: первый кусок (сам перевод) ушёл в примеры — вернуть его в начало статьи."""
    import json
    from datetime import datetime
    from sync.check_examples_kru import norm
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    old = sqlite3.connect(str(backup_db))
    orig = {r[0]: (r[1] if r[3] == "ct" else r[2]) for r in
            old.execute("SELECT id, russian, crimean_tatar, coalesce(entry_lang,'ct') FROM words")}
    plan = []
    for w in conn.execute("SELECT * FROM words").fetchall():
        lang = w["entry_lang"] or "ct"
        body = (w["russian"] if lang == "ct" else w["crimean_tatar"]) or ""
        ob = orig.get(w["id"])
        if not ob or ob == body:
            continue
        first = split_top(ob.split("<>")[0])[0].strip()
        fn = norm(first)
        if not fn or norm(body).startswith(fn[:40]):
            continue
        exs = conn.execute("SELECT id, crimean_tatar, russian FROM examples WHERE word_id=? ORDER BY sort_order, id",
                           (w["id"],)).fetchall()
        hit = [e["id"] for e in exs if norm(f"{e['crimean_tatar']} {e['russian']}" if lang == "ct"
                                           else f"{e['russian']} {e['crimean_tatar']}") == fn][:1]
        nb = f"{first}; {body.strip()}" if body.strip() else first
        plan.append((w, lang, nb, hit, exs))
    print(f"Статей с вынесенным переводом: {len(plan)}; «пример» из перевода найден у {sum(1 for x in plan if x[3])}")
    if not apply or not plan:
        return
    cur = conn.execute("INSERT INTO import_log (filename, file_type, status, direction) VALUES (?,?,?,?)",
                       ("Исправление: перевод статьи возвращён из примеров", "edit", "running", "ct_ru"))
    import_id = cur.lastrowid
    for w, lang, nb, ids, exs in plan:
        conn.execute("""INSERT INTO import_snapshots (import_id, word_id, action, prev_crimean_tatar, prev_russian,
                        prev_part_of_speech, prev_definition_ct, prev_definition_ru, prev_transcription, prev_tags,
                        prev_is_verified, prev_entry_lang, prev_examples) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (import_id, w["id"], "updated", w["crimean_tatar"], w["russian"], w["part_of_speech"],
                      w["definition_ct"], w["definition_ru"], w["transcription"], w["tags"], w["is_verified"],
                      w["entry_lang"], json.dumps([[e["crimean_tatar"], e["russian"]] for e in exs], ensure_ascii=False)))
        col = "russian" if lang == "ct" else "crimean_tatar"
        conn.execute(f"UPDATE words SET {col}=?, import_id=? WHERE id=?", (nb, import_id, w["id"]))
        for i_ in ids:
            conn.execute("DELETE FROM examples WHERE id=?", (i_,))
    conn.execute("UPDATE import_log SET status='success', words_updated=?, imported_at=? WHERE id=?",
                 (len(plan), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), import_id))
    conn.commit()
    print(f"Готово: запись журнала #{import_id}")


if __name__ == "__main__":
    run("--apply" in sys.argv)
