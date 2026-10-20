"""Слова с похожим переводом — для карточки слова (владелец 2026-10-20).

Перевод статьи делится на отдельные переводы: без скобок (и вложенных), помет («разг.», «диал.»), номеров
значений; длинные пояснения отбрасываются. Похожие для статьи КТ→РУ — другие статьи КТ→РУ с общим русским
переводом и статьи РУ→КТ с этим русским заглавием; для РУ→КТ — наоборот. Указатель строится один раз и
пересобирается, когда словарь изменился (число статей, последний id, последняя правка).
"""
import re
import threading
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

_SPLIT = re.compile(r"[;,:]|(?:^|\s)\d{1,2}\.\s|(?:^|\s)[а-д]\)\s")
_LABELS = re.compile(r"^(?:\s*[а-яё]{1,9}\.)+\s*")
_PARENS = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
_REF = re.compile(r"^(?:см|ср|срн|ант|syn|ant)\.?\s|то же, что|отриц\. от|гл\. имена от|страд\. от|понуд\. от")
_KEEP = re.compile(r"^[а-яё][а-яё\- ]*[а-яё]$")


def translations_of(text: str) -> List[str]:
    """«1. (о курице) лодка, судно; 2. разг. ящик» → ['лодка', 'судно', 'ящик']."""
    t = (text or "").replace("́", "").replace(" ", " ").lower()
    prev = None
    while prev != t:
        prev, t = t, _PARENS.sub(" ", t)
    out = []
    for c in _SPLIT.split(t):
        if _REF.search(c.strip()):          # «ср. асан», «см. ярдым» — отсылка, не перевод
            continue
        c = _LABELS.sub("", c).strip(" .«»\"'!?—-")
        c = re.sub(r"\s+", " ", c)
        if not c or len(c.split()) > 3 or not _KEEP.match(c):
            continue
        if c not in out:
            out.append(c)
    return out


def _head(h: str) -> str:
    h = (h or "").replace("́", "").lower().strip()
    h = re.sub(r"\s*\(.*$", "", h)
    h = re.sub(r"\s+(i{1,3}|iv)$", "", h)
    h = h.split(",")[0]                       # «мать, матери, матерью» — заглавие с формами
    return re.sub(r"\d+$", "", h).replace("/", "").strip()


class SimilarIndex:
    def __init__(self, db):
        self.db = db
        self._stamp = None
        self._tr: dict = {}
        self._by_head: dict = {}
        self._rows: Dict[int, Tuple[str, str, List[str]]] = {}
        self._lock = threading.Lock()

    def _stamp_now(self, conn):
        return tuple(conn.execute("SELECT count(*), max(id), max(updated_at) FROM words").fetchone())

    def _build(self, conn, stamp):
        tr = {"ct": defaultdict(set), "ru": defaultdict(set)}
        by_head = {"ct": defaultdict(set), "ru": defaultdict(set)}
        rows = {}
        raw = []
        for wid, lang, kt, ru in conn.execute("SELECT id, coalesce(entry_lang, 'ct'), crimean_tatar, russian FROM words"):
            side = "ru" if lang == "ru" else "ct"
            head, body = (ru, kt) if side == "ru" else (kt, ru)
            raw.append((wid, side, head or "", translations_of(body)))
            by_head[side][_head(head)].add(wid)
        for wid, side, head, ts in raw:
            # Перевод — слово другого языка: в статье КТ→РУ крымскотатарское слово без пары в РУ→КТ
            # («асан» из примера) переводом не считается, и наоборот.
            other = "ru" if side == "ct" else "ct"
            # Отдельное слово — перевод, только если оно заглавие в другой части («Асан» из примера — нет).
            ts = [x for x in ts if x in by_head[other] or (" " in x and x not in by_head[side])]
            rows[wid] = (side, head, ts)
            for x in ts:
                tr[side][x].add(wid)
        self._tr, self._by_head, self._rows, self._stamp = tr, by_head, rows, stamp

    def _fresh(self):
        with self._lock:
            with self.db._connect() as conn:
                stamp = self._stamp_now(conn)
                if stamp != self._stamp:
                    self._build(conn, stamp)

    @property
    def ready(self) -> bool:
        return self._stamp is not None and not self._lock.locked()

    def warm_up(self):
        """Собрать указатель в фоне (при запуске Lügat ~3 с) — первая карточка не ждёт."""
        threading.Thread(target=self._fresh, daemon=True).start()

    def similar(self, word_id: int, limit: int = 40) -> Optional[List[dict]]:
        """[{id, head, side, shared: [...], how: 'same' | 'reverse'}] — сначала больше общих переводов.
        None — указатель ещё собирается в фоне."""
        if self._lock.locked():
            return None
        self._fresh()
        if word_id not in self._rows:
            return []
        side, _head_text, ts = self._rows[word_id]
        return self._match(side, ts, word_id, limit)

    def similar_text(self, side: str, body: str, exclude_id: Optional[int] = None, limit: int = 60) -> Optional[List[dict]]:
        """То же для текста перевода, которого ещё нет в базе (карточка в редакторе до сохранения)."""
        if self._lock.locked():
            return None
        self._fresh()
        other = "ru" if side == "ct" else "ct"
        ts = [x for x in translations_of(body) if x in self._by_head[other] or " " in x]
        return self._match(side, ts, exclude_id, limit)

    def heads(self, side: str, head: str) -> List[int]:
        """Статьи части side с таким же заглавием (без номера омонима и форм)."""
        if self._lock.locked():
            return []
        self._fresh()
        return sorted(self._by_head[side].get(_head(head), ()))

    def _match(self, side: str, ts: List[str], word_id: Optional[int], limit: int) -> List[dict]:
        other = "ct" if side == "ru" else "ru"
        shared: Dict[int, List[str]] = defaultdict(list)
        for x in ts:
            ids = self._tr[side].get(x, ())
            if len(ids) > 400:          # «быть», «делать» — общий перевод сотен статей ничего не говорит
                continue
            for i in ids:
                if i != word_id:
                    shared[i].append(x)
        same = sorted(shared.items(), key=lambda kv: (-len(kv[1]), len(self._rows[kv[0]][1]), self._rows[kv[0]][1]))
        out = [{"id": i, "head": self._rows[i][1], "side": side, "shared": xs, "how": "same"} for i, xs in same[:limit]]
        # Обратная часть: статьи с заглавием, равным переводу («лодка» для «къайыкъ»).
        seen = set()
        for x in ts:
            for i in sorted(self._by_head[other].get(x, ())):
                if i not in seen:
                    seen.add(i)
                    out.append({"id": i, "head": self._rows[i][1], "side": other, "shared": [x], "how": "reverse"})
        return out


_SHARED: Dict[str, "SimilarIndex"] = {}


def shared_index(db) -> "SimilarIndex":
    """Один указатель на словарь — для карточки слова и редактора; собирается в фоне при первом обращении."""
    key = str(db.db_path)
    if key not in _SHARED:
        _SHARED[key] = SimilarIndex(db)
        _SHARED[key].warm_up()
    return _SHARED[key]
