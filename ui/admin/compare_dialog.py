"""«Сравнить со словарём» из карточки редактора (владелец 2026-10-20): заглавие и перевод из полей карточки
(в том числе ещё не сохранённые) прогоняются по всей базе Lügat — только по ней.

Что ищется:
  • такое же заглавие — в этой части (дубли, омонимы) и в другой;
  • с тем же переводом — статьи с общим переводом и статьи другой части с заглавием-переводом (database/similar.py);
  • в переводах другой части — где заглавие стоит переводом («бала» в статье «ребёнок»);
  • упоминается в статьях — заглавие (для крымскотатарского — и с окончаниями) в тексте других статей;
  • фразеология, сочетания, термины — где встречается заглавие;
Словари архива (все редакции КРУ и др.) здесь не показываются — владелец 2026-10-20: только то, что есть в Lügat.
Двойной клик по статье словаря — её карточка; ничего не меняется без вашего «Сохранить».
"""
import re
from typing import Optional

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QSplitter, QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from database.archive import key as _key
from database.similar import shared_index, translations_of

LETTER = "а-яёА-ЯЁa-zA-Z"
KT_STEM = re.compile(r"(макъ|мек)$")
# Окончания крымскотатарского слова (цепочкой: «бала-лар-ымыз-да») — как в tools/lessons/kru-phrases.js Qırım Tilim.
AFFIX = ("(?:лар|лер|ымыз|имиз|ынъыз|инъиз|ым|им|ум|юм|м|ынъ|инъ|унъ|юнъ|нынъ|нинъ|нъ|сы|си|ы|и|у|ю|гъа|ге|къа|ке|на|не|"
         "а|е|я|ны|ни|нда|нде|да|де|та|те|ндан|нден|дан|ден|тан|тен|нен|ды|ди|ты|ти|ду|дю|ту|тю|й|ар|ер|ыр|ир|р|джакъ|джек|"
         "гъан|ген|къан|кен|ма|ме|ып|ип|са|се|сын|син|мыз|миз|сынъ|синъ|мы|ми|дыр|дир|тыр|тир|джы|джи|чы|чи|лыкъ|лик|лы|ли|сыз|сиз)*")
class CompareDialog(QDialog):
    def __init__(self, db, head: str, body: str, side: str, word_id: Optional[int] = None, parent=None):
        super().__init__(parent)
        self.db, self.head, self.body, self.side, self.word_id = db, head.strip(), body, side, word_id
        self.index = shared_index(db)
        self.setWindowTitle(f"Сравнение со словарём — «{self.head}»")
        self.resize(900, 680)
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint | Qt.WindowMaximizeButtonHint)
        L = QVBoxLayout(self)
        self.lbl = QLabel("Ищу…")
        self.lbl.setStyleSheet("color:#8b98a5;")
        L.addWidget(self.lbl)
        split = QSplitter(Qt.Vertical)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Совпадение", "Почему"])
        self.tree.setColumnWidth(0, 320)
        self.tree.currentItemChanged.connect(lambda cur, _p: self._show(cur))
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._open(it))
        split.addWidget(self.tree)
        self.text = QTextEdit(readOnly=True)
        split.addWidget(self.text)
        split.setSizes([430, 220])
        L.addWidget(split, 1)
        row = QHBoxLayout()
        hint = QLabel("Двойной клик по статье словаря — её карточка. Сравнение ничего не меняет.")
        hint.setStyleSheet("color:#8b98a5;font-size:11px;")
        row.addWidget(hint, 1)
        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        L.addLayout(row)
        QTimer.singleShot(0, self._run)

    # ── поиск ────────────────────────────────────────────────────────────────
    def _rows(self, sql: str, params=()):
        with self.db._connect() as conn:
            return conn.execute(sql, params).fetchall()

    def _word(self, wid: int):
        r = self._rows("SELECT id, coalesce(entry_lang,'ct'), crimean_tatar, russian FROM words WHERE id = ?", (wid,))
        if not r:
            return None
        wid, lang, kt, ru = r[0]
        body = kt if lang == "ru" else ru
        ex = self._rows("SELECT crimean_tatar, russian FROM examples WHERE word_id = ? ORDER BY sort_order, id", (wid,))
        if ex:
            body += "\n\nПримеры:\n" + "\n".join(
                f"• {e_ru} — {e_kt}" if lang == "ru" else f"• {e_kt} — {e_ru}" for e_kt, e_ru in ex)
        return {"id": wid, "side": "ru" if lang == "ru" else "ct",
                "head": ru if lang == "ru" else kt, "body": body}

    def _run(self):
        if not self.head:
            self.lbl.setText("Заглавие пустое — сравнивать нечего.")
            return
        found = self.index.similar_text(self.side, self.body, self.word_id)
        if found is None:                      # указатель ещё собирается (первые секунды после запуска)
            self.lbl.setText("Готовлю указатель словаря…")
            QTimer.singleShot(700, self._run)
            return
        other = "ru" if self.side == "ct" else "ct"
        part = {"ct": "КТ → РУ", "ru": "РУ → КТ"}
        key = _key(self.head)
        n = 0

        def group(title: str) -> QTreeWidgetItem:
            g = QTreeWidgetItem(self.tree, [title, ""])
            g.setFirstColumnSpanned(True)
            f = g.font(0)
            f.setBold(True)
            g.setFont(0, f)
            g.setExpanded(True)
            return g

        def add(g, label, why, text, wid=None):
            nonlocal n
            it = QTreeWidgetItem(g, [label, why])
            it.setData(0, Qt.UserRole, {"text": text, "id": wid})
            n += 1
            return it

        def add_word(g, wid, why):
            w = self._word(wid)
            if w:
                add(g, f"{w['head']}  ·  {part[w['side']]}", why, f"{w['head']}\n\n{w['body']}", wid)

        # 1. Такое же заглавие
        same_head = [i for i in self.index.heads(self.side, self.head) if i != self.word_id]
        other_head = self.index.heads(other, self.head)
        if same_head or other_head:
            g = group(f"Такое же заглавие ({len(same_head) + len(other_head)})")
            for i in same_head:
                add_word(g, i, "дубль или омоним в этой части")
            for i in other_head:
                add_word(g, i, "то же слово заглавием в другой части")

        # 2. С тем же переводом
        same = [x for x in found if x["how"] == "same"]
        rev = [x for x in found if x["how"] == "reverse"]
        if same or rev:
            g = group(f"С тем же переводом ({len(same) + len(rev)})")
            for x in same:
                add_word(g, x["id"], "общий перевод: " + ", ".join(x["shared"]))
            for x in rev:
                add_word(g, x["id"], f"перевод «{x['shared'][0]}» — заглавие в другой части")

        # 3–4. Где заглавие встречается в текстах статей
        like = f"%{self.head.lower()}%" if len(key) < 4 or self.side == "ru" else f"%{KT_STEM.sub('', key)}%"
        stem = KT_STEM.sub("", key) if self.side == "ct" and len(key) >= 3 else None
        word_re = re.compile(rf"(^|[^{LETTER}]){re.escape(stem or key)}" + (AFFIX if stem else "")
                             + rf"($|[^{LETTER}ъь])", re.I)
        as_tr, in_examples, mention = [], [], []
        # lower() в SQLite — только для латиницы: образец в нижнем регистре, точная проверка — word_re (без регистра).
        for wid, lang, kt, ru in self._rows(
                "SELECT id, coalesce(entry_lang,'ct'), crimean_tatar, russian FROM words "
                "WHERE crimean_tatar LIKE ? OR russian LIKE ? LIMIT 5000", (like, like)):
            if wid == self.word_id:
                continue
            wside = "ru" if lang == "ru" else "ct"
            body = kt if wside == "ru" else ru
            if wside == other and word_re.search(body or ""):
                # Переводом — если слово среди переводов статьи, иначе — в её примерах.
                (as_tr if key in translations_of(body) else in_examples).append(wid)
            elif wside == self.side and word_re.search(body or "") and wid not in same_head:
                mention.append(wid)
        # Примеры статей — отдельная таблица examples (вынесены из текста 2026-10-20)
        for wid, lang, ex_kt, ex_ru in self._rows(
                "SELECT e.word_id, coalesce(w.entry_lang,'ct'), e.crimean_tatar, e.russian FROM examples e "
                "JOIN words w ON w.id = e.word_id WHERE e.crimean_tatar LIKE ? OR e.russian LIKE ? LIMIT 5000",
                (like, like)):
            if wid == self.word_id or not (word_re.search(ex_kt or "") or word_re.search(ex_ru or "")):
                continue
            wside = "ru" if lang == "ru" else "ct"
            if wside == other and wid not in as_tr and wid not in in_examples:
                in_examples.append(wid)
            elif wside == self.side and wid not in same_head and wid not in mention:
                mention.append(wid)
        if as_tr:
            g = group(f"Переводом в части {part[other]} ({len(as_tr)})")
            for i in as_tr[:200]:
                add_word(g, i, "заглавие стоит в переводе")
        if in_examples:
            g = group(f"В примерах статей {part[other]} ({len(in_examples)})")
            for i in in_examples[:200]:
                add_word(g, i, "в примерах или пояснениях" + (" (с окончаниями)" if stem else ""))
        if mention:
            g = group(f"Упоминается в статьях {part[self.side]} ({len(mention)})")
            for i in mention[:200]:
                add_word(g, i, "в примерах или пояснениях" + (" (с окончаниями)" if stem else ""))

        # 5. Фразеология, сочетания, термины
        for table, title in (("phraseology", "Фразеология"), ("collocations", "Сочетания"), ("terms", "Термины")):
            rows = [r for r in self._rows(f"SELECT crimean_tatar, russian FROM {table} WHERE crimean_tatar LIKE ? "
                                          f"OR russian LIKE ? LIMIT 1000", (like, like))
                    if word_re.search(r[0] or "") or word_re.search(r[1] or "")]
            if rows:
                g = group(f"{title} ({len(rows)})")
                for kt, ru in rows[:200]:
                    add(g, (kt or "")[:80], (ru or "")[:120], f"{kt}\n\n{ru}")

        self.lbl.setText(f"«{self.head}» — совпадений: {n}" if n else f"«{self.head}» — совпадений в словаре нет.")
        first = self.tree.topLevelItem(0)
        if first and first.childCount():
            self.tree.setCurrentItem(first.child(0))

    # ── просмотр ─────────────────────────────────────────────────────────────
    def _show(self, it):
        d = it.data(0, Qt.UserRole) if it else None
        self.text.setPlainText(d["text"] if d else "")

    def _open(self, it):
        d = it.data(0, Qt.UserRole) if it else None
        if not d or not d.get("id"):
            return
        from ui.admin.word_editor_dialog import WordEditorDialog
        word = self.db.get_word(d["id"])
        if word:
            WordEditorDialog(self.db, word=word, parent=self).exec()
