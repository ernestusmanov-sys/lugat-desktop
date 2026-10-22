"""Проверка всей базы Lügat на дубли и нелогичные элементы (владелец 2026-10-20).

Только читает базу. Каждая находка — {kind, table, id, title, detail}: kind — вид проблемы (см. KINDS),
table/id — где она (words, examples, phraseology, collocations, terms), title — заглавие, detail — что не так.
Запуск отчётом: py -3.14 -m database.audit
"""
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

# Вид → (группа, название, пояснение)
KINDS = {
    # Дубли
    "dup_article":   ("Дубли", "Одинаковые статьи", "То же заглавие и тот же текст — одна из статей лишняя"),
    "dup_head":      ("Дубли", "Одно заглавие без номеров омонимов",
                      "Несколько статей с одним заглавием, ни у одной нет номера — дубль или неразмеченные омонимы"),
    "dup_homonym":   ("Дубли", "Повтор номера омонима", "Две статьи с одним и тем же номером омонима («бала1» дважды)"),
    "dup_example":   ("Дубли", "Повтор примера в статье", "Один и тот же пример в статье дважды"),
    "ex_in_body":    ("Дубли", "Пример повторяет текст статьи", "Пример вынесен, но эта же фраза осталась в тексте"),
    "dup_trans":     ("Дубли", "Повтор перевода в тексте", "Один и тот же перевод в статье дважды («лодка; …; лодка»)"),
    "dup_extra":     ("Дубли", "Дубли во фразеологии, сочетаниях, терминах", "Одинаковые строки в таблице"),
    # Заглавие
    "head_script":   ("Заглавие", "Латиница в кириллическом слове", "Латинская буква среди кириллицы («cават», «хайырI»)"),
    "head_space":    ("Заглавие", "Лишние пробелы или знаки в заглавии", "Пробел в начале/конце, двойной пробел, точка или «;» в конце"),
    "homonym_gap":   ("Заглавие", "Номер омонима без пары", "Есть «слово1», но нет «слово2» (или есть «слово2» без «слово1»)"),
    "homonym_mixed": ("Заглавие", "Омонимы с номером и без", "Есть «слово1» и просто «слово» — непонятно, какой это омоним"),
    # Текст статьи
    "empty_body":    ("Текст статьи", "Пустой или слишком короткий перевод", "Перевода нет или он из одного знака"),
    "body_lang":     ("Текст статьи", "Перевод не на том языке",
                      "Первый перевод в части КТ→РУ — крымскотатарский (или наоборот); заимствования не считаются"),
    "ukrainian":     ("Текст статьи", "Украинский текст", "Украинские буквы (і, ї, є, ґ) в тексте или примерах — украинский из словаря убран"),
    "tilde":         ("Текст статьи", "Осталась тильда «~»", "Тильда не заменена заглавным словом"),
    "brackets":      ("Текст статьи", "Непарные скобки или кавычки", "Открытых и закрытых скобок (кавычек) не поровну"),
    "punct":         ("Текст статьи", "Пустые куски и лишние знаки", "«; ;», «;» в начале или конце, «<>» без продолжения"),
    "sense_order":   ("Текст статьи", "Нумерация значений сбита", "Значения идут не по порядку (1, 3 …) или есть только «1.»"),
    "self_ref":      ("Текст статьи", "Отсылка на саму себя", "«см. X», где X — заглавие этой же статьи"),
    "bad_ref":       ("Текст статьи", "Отсылка на несуществующее слово", "«см. X» / «ср. X», но X нет ни в заглавиях, ни во фразеологии и примерах, ни внутри статей"),
    "after_phras":   ("Текст статьи", "Переводы после фразеологии",
                      "После «<>» (фразеология) стоят одиночные переводы — их место перед «<>»"),
    # Примеры
    "ex_empty":      ("Примеры", "Пустая сторона примера", "У примера нет крымскотатарской или русской части"),
    "ex_swapped":    ("Примеры", "Стороны примера перепутаны", "В поле КТ — русский текст, в поле РУ — крымскотатарский"),
    "ex_fragment":   ("Примеры", "Обрывок в примере", "Часть примера — обрывок: одна-две буквы, «/», номер значения"),
}

W = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґA-Za-z]+")
CYR = "А-Яа-яЁё"
MIXED = re.compile(rf"[A-Za-z]+[{CYR}]|[{CYR}]+[A-Za-z]")
UK = re.compile(r"[іїєґІЇЄҐ]")
REF = re.compile(r"(?:^|[\s(;,])(?:см\.|ср\.)\s+([А-Яа-яЁё][^;()\d.,<>:]*)")   # слово или словосочетание
SENSE = re.compile(r"(?:^|[\s;])(\d{1,2})\.\s")


def _norm(t: str) -> str:
    t = (t or "").replace("́", "").replace("­", "").lower().replace("ё", "е")
    return " ".join(W.findall(t))


def head_key(h: str) -> str:
    """Заглавие без грамматики в скобках, номера омонима и регистра: «бала1 (-сы)» → «бала»."""
    h = (h or "").replace("́", "").strip()
    cap = "^" if h[:1].isupper() else ""                 # «Адам» (имя) и «адам» — разные слова
    h = h.lower()
    h = re.sub(r"\s*\(.*$", "", h)
    h = re.sub(r"\s*(\d+|i{1,3}|iv)$", "", h)
    h = h.split(",")[0].replace("/", "").strip()
    return cap + h if h else ""


ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5"}


def homonym_no(h: str) -> str:
    """Номер омонима: «бала1», «жать I» → «1»."""
    h = (h or "").strip()
    m = re.match(r"^[^(,]*?(\d+)\s*(?:\(|,|$)", h) or re.match(r"^[^(,]*?\s(I{1,3}|IV|V)\s*(?:\(|,|$)", h)
    return ROMAN.get(m.group(1), m.group(1)) if m else ""


def run(db_path) -> List[Dict]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    out: List[Dict] = []

    def add(kind, table, id_, title, detail=""):
        out.append({"kind": kind, "table": table, "id": id_, "title": title, "detail": detail})

    words = conn.execute("SELECT id, crimean_tatar, russian, coalesce(entry_lang,'ct') AS lang FROM words").fetchall()
    heads = {"ct": defaultdict(list), "ru": defaultdict(list)}
    for w in words:
        side = "ru" if w["lang"] == "ru" else "ct"
        head = w["russian"] if side == "ru" else w["crimean_tatar"]
        heads[side][head_key(head)].append(w)
    all_keys = set(heads["ct"]) | set(heads["ru"])

    try:
        from sync.extract_examples import train
        lm = train()
    except Exception:                       # нет архива — проверки языка пропускаются
        lm = None

    def lang_avg(text: str) -> float:
        ws = [x for x in W.findall(re.sub(r"\([^()]*\)", " ", text or "")) if len(x) > 2]
        return sum(lm.score(x) for x in ws) / len(ws) if lm and ws else 0.0

    # ── Дубли статей и заглавия ──────────────────────────────────────────────
    for side, groups in heads.items():
        part = "КТ→РУ" if side == "ct" else "РУ→КТ"
        for k, ws in groups.items():
            if not k:
                continue
            bodies = defaultdict(list)
            for w in ws:
                bodies[_norm(w["crimean_tatar"] if side == "ru" else w["russian"])].append(w)
            for _b, same in bodies.items():
                if len(same) > 1:
                    for w in same[1:]:
                        h = w["russian"] if side == "ru" else w["crimean_tatar"]
                        add("dup_article", "words", w["id"], h, f"{part}: совпадает со статьёй ID {same[0]['id']}")
            if len(ws) < 2:
                nums = [homonym_no(w["russian"] if side == "ru" else w["crimean_tatar"]) for w in ws]
                if nums and nums[0]:
                    add("homonym_gap", "words", ws[0]["id"], ws[0]["russian"] if side == "ru" else ws[0]["crimean_tatar"],
                        f"{part}: есть только омоним №{nums[0]}")
                continue
            nums = defaultdict(list)
            for w in ws:
                nums[homonym_no(w["russian"] if side == "ru" else w["crimean_tatar"])].append(w)
            ids = ", ".join(str(w["id"]) for w in ws)
            if set(nums) == {""}:
                for w in ws:
                    add("dup_head", "words", w["id"], w["russian"] if side == "ru" else w["crimean_tatar"],
                        f"{part}: {len(ws)} статьи с этим заглавием (ID {ids})")
            else:
                if "" in nums:
                    for w in nums[""]:
                        add("homonym_mixed", "words", w["id"], w["russian"] if side == "ru" else w["crimean_tatar"],
                            f"{part}: рядом есть омонимы с номерами (ID {ids})")
                for n, same in nums.items():
                    if n and len(same) > 1:
                        for w in same:
                            add("dup_homonym", "words", w["id"], w["russian"] if side == "ru" else w["crimean_tatar"],
                                f"{part}: номер {n} у {len(same)} статей")
                present = sorted(int(n) for n in nums if n)
                if present and present != list(range(1, len(present) + 1)) and present != list(range(1, max(present) + 1)):
                    w = ws[0]
                    add("homonym_gap", "words", w["id"], w["russian"] if side == "ru" else w["crimean_tatar"],
                        f"{part}: номера омонимов {present} — пропуск")

    # ── Каждая статья ────────────────────────────────────────────────────────
    ex_by_word = defaultdict(list)
    for e in conn.execute("SELECT id, word_id, crimean_tatar, russian FROM examples"):
        ex_by_word[e["word_id"]].append(e)

    # Отсылка может вести на словосочетание: заглавие, фразеологию, пример или фразу внутри статьи
    ref_known = {_norm(k.lstrip("^")) for k in all_keys}
    for t in ("phraseology", "collocations", "terms"):
        for r in conn.execute(f"SELECT crimean_tatar, russian FROM {t}"):
            ref_known.update((_norm(r[0]), _norm(r[1])))
    for es in ex_by_word.values():
        for e in es:
            ref_known.update((_norm(e["crimean_tatar"]), _norm(e["russian"])))
    all_text = " | " + " | ".join(_norm(w["crimean_tatar"]) + " | " + _norm(w["russian"]) for w in words) + " | "

    def ref_exists(target: str) -> bool:
        t = re.sub(r"\s+(см|ср)$", "", _norm(target))
        if t in ref_known or head_key(t) in all_keys:
            return True
        return " " in t and f" {t} " in all_text

    for w in words:
        side = "ru" if w["lang"] == "ru" else "ct"
        head = w["russian"] if side == "ru" else w["crimean_tatar"]
        body = (w["crimean_tatar"] if side == "ru" else w["russian"]) or ""
        part = "КТ→РУ" if side == "ct" else "РУ→КТ"
        hk = head_key(head)

        if MIXED.search(head or "") or re.search(rf"[{CYR}][IVX]+\b", head or ""):
            add("head_script", "words", w["id"], head, part)
        if head != head.strip() or "  " in head or re.search(r"[.;:]\s*$", head.strip()):
            add("head_space", "words", w["id"], head, f"{part}: «{head}»")
        b = body.strip()
        if len(_norm(b)) < 2:
            add("empty_body", "words", w["id"], head, f"{part}: «{b}»")
            continue
        if lm:
            main = b.split("<>")[0]
            first = re.sub(r"^\s*(\d+\.\s*)?", "", main.split(";")[0])
            fw = [x for x in W.findall(re.sub(r"\([^()]*\)", " ", first)) if len(x) > 2 and x.lower() not in _norm(head)]
            sc = lang_avg(" ".join(fw))
            if (len(fw) >= 2 and not re.search(r"(см|ср)\.|то же|\sот\s|\(ед\.", first)
                    and ((side == "ct" and sc > 4) or (side == "ru" and sc < -4))):
                add("body_lang", "words", w["id"], head, f"{part}: «{first.strip()[:80]}»")
        if UK.search(b):
            add("ukrainian", "words", w["id"], head, f"{part}: «{UK.search(b).group(0)}» в тексте")
        if "~" in b:
            add("tilde", "words", w["id"], head, part)
        for o, c, name in (("(", ")", "скобок"), ("«", "»", "кавычек")):
            if b.count(o) != b.count(c):
                add("brackets", "words", w["id"], head, f"{part}: {name} открыто {b.count(o)}, закрыто {b.count(c)}")
                break
        if re.search(r";\s*;", b) or re.match(r"^\s*[;,]", b) or re.search(r"[;,]\s*$", b) or re.search(r"<>\s*$", b):
            add("punct", "words", w["id"], head, f"{part}: «{b[:60]}…»" if len(b) > 60 else f"{part}: «{b}»")
        nums = [int(n) for n in SENSE.findall(b.split("<>")[0])]
        if nums and (nums == [1] or any(y != x + 1 for x, y in zip(nums, nums[1:]) if y > x) or nums[0] != 1):
            add("sense_order", "words", w["id"], head, f"{part}: значения {nums[:8]}")
        missing, selfr = [], None
        for m in REF.finditer(b):
            t = head_key(m.group(1))
            if t == hk:
                selfr = m.group(0).strip()
            elif t and t not in all_keys and "^" + t not in all_keys and len(t) > 2 and m.group(1).strip() not in missing                     and not ref_exists(m.group(1)):
                missing.append(m.group(1).strip())
        if selfr:
            add("self_ref", "words", w["id"], head, f"{part}: «{selfr}»")
        if missing:
            add("bad_ref", "words", w["id"], head, f"{part}: нет статей {', '.join('«' + x + '»' for x in missing[:6])}")
        if "<>" in b and lm:
            tail = b.split("<>", 1)[1]
            for seg in tail.split(";"):
                ws_ = W.findall(seg)
                if 1 <= len(ws_) <= 2 and not re.match(r"\s*[а-д]\)", seg) and ((side == "ct" and lang_avg(seg) < -2) or (side == "ru" and lang_avg(seg) > 2)):
                    add("after_phras", "words", w["id"], head, f"{part}: «{seg.strip()}» после «<>»")
                    break
        # повтор перевода в тексте (до «<>»)
        segs = [_norm(s) for s in b.split("<>")[0].split(";")]
        seen, rep = set(), None
        for s in segs:
            if s and len(s) > 2 and s in seen and not re.match(r"(см|ср) ", s):
                rep = s
                break
            seen.add(s)
        if rep:
            add("dup_trans", "words", w["id"], head, f"{part}: «{rep}» дважды")

        # ── примеры статьи ──
        nb = f" {_norm(b)} "
        seen_ex = set()
        for e in ex_by_word.get(w["id"], []):
            kt, ru = (e["crimean_tatar"] or "").strip(), (e["russian"] or "").strip()
            if UK.search(ru) or UK.search(kt):
                add("ukrainian", "examples", e["id"], head, f"{part}, пример: «{kt} — {ru}»"[:160])
            pair = (_norm(kt), _norm(ru))
            if not pair[0] or not pair[1]:
                add("ex_empty", "examples", e["id"], head, f"{part}: «{kt}» — «{ru}»")
                continue
            if pair in seen_ex:
                add("dup_example", "examples", e["id"], head, f"{part}: «{kt} — {ru}»")
            seen_ex.add(pair)
            if f" {pair[0]} {pair[1]} " in nb or (side == "ru" and f" {pair[1]} {pair[0]} " in nb):
                add("ex_in_body", "examples", e["id"], head, f"{part}: «{kt} — {ru}»")
            if re.fullmatch(r"\W*\w{1,2}\W*", ru) or re.fullmatch(r"\W*\w{1,2}\W*", kt) or "/" in kt or "/" in ru \
                    or re.match(r"^\d+\.\s", ru) or re.search(r"\s\d+\.\s*$", ru):
                add("ex_fragment", "examples", e["id"], head, f"{part}: «{kt}» — «{ru}»")
            elif lm and len(W.findall(kt)) >= 2 and len(W.findall(ru)) >= 2 and lang_avg(kt) < -2 and lang_avg(ru) > 2:
                add("ex_swapped", "examples", e["id"], head, f"{part}: КТ «{kt[:50]}» / РУ «{ru[:50]}»")

    # ── Фразеология, сочетания, термины: одинаковые строки ────────────────────
    for table, name in (("phraseology", "Фразеология"), ("collocations", "Сочетания"), ("terms", "Термины")):
        groups = defaultdict(list)
        lang_col = "coalesce(entry_lang,'ct')" if table != "terms" else "'ct'"
        for r in conn.execute(f"SELECT id, crimean_tatar, russian, {lang_col} AS lang FROM {table}"):
            groups[(r["lang"], _norm(r["crimean_tatar"]), _norm(r["russian"]))].append(r)
        for (_lang, kt, _ru), rows in groups.items():
            if kt and len(rows) > 1:
                for r in rows[1:]:
                    add("dup_extra", table, r["id"], r["crimean_tatar"],
                        f"{name}: повтор строки ID {rows[0]['id']} — «{(r['russian'] or '')[:60]}»")
    conn.close()
    return out


if __name__ == "__main__":
    import sys
    import time
    sys.stdout.reconfigure(encoding="utf-8")
    t = time.time()
    res = run(Path(__file__).resolve().parents[1] / "data" / "dictionary.db")
    by = defaultdict(list)
    for r in res:
        by[r["kind"]].append(r)
    print(f"Находок: {len(res)} за {time.time() - t:.1f} с")
    for kind, (group, title, _d) in KINDS.items():
        items = by.get(kind, [])
        print(f"\n[{group}] {title}: {len(items)}")
        for r in items[:5]:
            print(f"    {r['title']}  —  {r['detail']}")
