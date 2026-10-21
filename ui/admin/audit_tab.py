"""Вкладка «Проверка базы» (владелец 2026-10-21): дубли и нелогичные элементы во всей базе Lügat.

Находки — database/audit.py (только чтение базы). Слева — виды находок с количеством, справа — список,
внизу — статья целиком (текст и примеры). Двойной клик по статье или примеру — карточка редактора;
после сохранения находка уходит из списка при следующей проверке («Проверить заново»).
"""
from collections import Counter

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

from database.audit import KINDS, run

TABLE_TITLES = {"words": "Статья", "examples": "Пример", "phraseology": "Фразеология",
                "collocations": "Сочетания", "terms": "Термины"}


class _Worker(QThread):
    done = pyqtSignal(list)

    def __init__(self, db_path):
        super().__init__()
        self.db_path = db_path

    def run(self):
        try:
            self.done.emit(run(self.db_path))
        except Exception as e:                      # noqa: BLE001 — показать ошибку во вкладке
            self.done.emit([{"kind": "_error", "table": "", "id": 0, "title": "Ошибка проверки", "detail": str(e)}])


class AuditTab(QWidget):
    words_changed = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._items = []
        self._worker = None
        L = QVBoxLayout(self)
        L.setContentsMargins(16, 12, 16, 12)
        L.setSpacing(8)

        top = QHBoxLayout()
        title = QLabel("Проверка базы")
        title.setStyleSheet("font-size:15px;font-weight:700;color:#e6edf3;")
        top.addWidget(title)
        self.status = QLabel("Нажмите «Проверить» — проверка всей базы занимает около 20 секунд.")
        self.status.setStyleSheet("color:#8b98a5;font-size:12px;")
        top.addWidget(self.status, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Фильтр по заглавию…")
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self._fill)
        top.addWidget(self.search)
        self.btn = QPushButton("  Проверить  ")
        self.btn.setStyleSheet("QPushButton{background:#1f8f82;color:#fff;border:none;border-radius:7px;"
                               "padding:7px 16px;font-weight:bold;} QPushButton:hover{background:#26a294;}"
                               "QPushButton:disabled{background:#2d3640;color:#8b98a5;}")
        self.btn.clicked.connect(self.start)
        top.addWidget(self.btn)
        L.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        self.kinds = QListWidget()
        self.kinds.setMinimumWidth(360)
        self.kinds.setStyleSheet("QListWidget{background:#1d232a;border:1px solid #2d3640;border-radius:6px;"
                                 "font-size:12px;padding:4px;} QListWidget::item{padding:3px 4px;}"
                                 "QListWidget::item:selected{background:#16352f;color:#e6edf3;}")
        self.kinds.currentRowChanged.connect(lambda _r: self._fill())
        split.addWidget(self.kinds)

        right = QSplitter(Qt.Vertical)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color:#8b98a5;font-size:12px;padding:2px 0 6px 0;")
        bl.addWidget(self.hint)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Заглавие", "Что не так", "Где"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 230)
        self.table.setColumnWidth(2, 110)
        self.table.setStyleSheet(
            "QTableWidget{background:#1d232a;alternate-background-color:#20272f;border:none;}"
            "QTableWidget::item{padding:4px 10px;border-bottom:1px solid #222932;color:#e6edf3;}"
            "QTableWidget::item:selected{background:#16352f;color:#e6edf3;}")
        self.table.currentCellChanged.connect(lambda r, _c, _pr, _pc: self._show(r))
        self.table.cellDoubleClicked.connect(lambda r, _c: self._open(r))
        bl.addWidget(self.table)
        right.addWidget(box)
        self.detail = QTextEdit(readOnly=True)
        self.detail.setStyleSheet("QTextEdit{background:#15191e;border:1px solid #2d3640;border-radius:6px;"
                                  "padding:8px;font-size:13px;}")
        right.addWidget(self.detail)
        right.setSizes([480, 220])
        split.addWidget(right)
        split.setSizes([360, 900])
        L.addWidget(split, 1)
        foot = QLabel("Двойной клик — карточка статьи (для фразеологии, сочетаний и терминов — их вкладки). "
                      "Проверка ничего не меняет.")
        foot.setStyleSheet("color:#8b98a5;font-size:11px;")
        L.addWidget(foot)

    # ── проверка ─────────────────────────────────────────────────────────────
    def start(self):
        if self._worker and self._worker.isRunning():
            return
        self.btn.setEnabled(False)
        self.status.setText("Проверяю всю базу…")
        self._worker = _Worker(self.db.db_path)
        self._worker.done.connect(self._done)
        self._worker.start()

    def _done(self, items):
        self.btn.setEnabled(True)
        self.btn.setText("  Проверить заново  ")
        self._items = items
        cnt = Counter(x["kind"] for x in items)
        cur = self.kinds.currentItem().data(Qt.UserRole) if self.kinds.currentItem() else None
        self.kinds.clear()
        last_group, select = None, 0
        for kind, (group, title, _d) in KINDS.items():
            if group != last_group:
                g = QListWidgetItem(group.upper())
                g.setFlags(Qt.NoItemFlags)
                g.setForeground(Qt.gray)
                self.kinds.addItem(g)
                last_group = group
            n = cnt.get(kind, 0)
            it = QListWidgetItem(f"   {title}  —  {n}")
            it.setData(Qt.UserRole, kind)
            if not n:
                it.setForeground(Qt.darkGray)
            self.kinds.addItem(it)
            if kind == cur or (cur is None and not select and n):
                select = self.kinds.count() - 1
        if "_error" in cnt:
            self.status.setText("Ошибка проверки: " + next(x["detail"] for x in items if x["kind"] == "_error"))
            return
        self.status.setText(f"Находок: {len(items):,}".replace(",", " "))
        self.kinds.setCurrentRow(select)

    def _fill(self):
        it = self.kinds.currentItem()
        kind = it.data(Qt.UserRole) if it else None
        if not kind:
            return
        self.hint.setText(KINDS[kind][2])
        flt = self.search.text().strip().lower()
        rows = [x for x in self._items if x["kind"] == kind and (not flt or flt in (x["title"] or "").lower())]
        self._rows = rows
        self.table.setRowCount(len(rows))
        for i, x in enumerate(rows):
            for c, t in enumerate((x["title"], x["detail"], TABLE_TITLES.get(x["table"], x["table"]))):
                cell = QTableWidgetItem(" ".join(str(t or "").split()))
                if c == 1 and len(str(t)) > 60:
                    cell.setToolTip(str(t))
                self.table.setItem(i, c, cell)
        if rows:
            self.table.setCurrentCell(0, 0)
        else:
            self.detail.clear()

    # ── просмотр и правка ────────────────────────────────────────────────────
    def _word_id(self, x):
        if x["table"] == "words":
            return x["id"]
        if x["table"] == "examples":
            with self.db._connect() as conn:
                r = conn.execute("SELECT word_id FROM examples WHERE id=?", (x["id"],)).fetchone()
            return r[0] if r else None
        return None

    def _show(self, row):
        if not (0 <= row < len(getattr(self, "_rows", []))):
            return
        x = self._rows[row]
        wid = self._word_id(x)
        with self.db._connect() as conn:
            if wid:
                w = conn.execute("SELECT id, crimean_tatar, russian, coalesce(entry_lang,'ct'), tags FROM words "
                                 "WHERE id=?", (wid,)).fetchone()
                if not w:
                    self.detail.setPlainText("Статья уже удалена.")
                    return
                ru_side = w[3] == "ru"
                head, body = (w[2], w[1]) if ru_side else (w[1], w[2])
                ex = conn.execute("SELECT crimean_tatar, russian FROM examples WHERE word_id=? ORDER BY sort_order, id",
                                  (wid,)).fetchall()
                txt = f"{head}    [ID {w[0]}, {'РУ→КТ' if ru_side else 'КТ→РУ'}]" + (f"\nТеги: {w[4]}" if w[4] else "")
                txt += f"\n\n{body}"
                if ex:
                    txt += f"\n\nПримеры ({len(ex)}):\n" + "\n".join(
                        f"• {r} — {k}" if ru_side else f"• {k} — {r}" for k, r in ex)
            else:
                r = conn.execute(f"SELECT crimean_tatar, russian FROM {x['table']} WHERE id=?", (x["id"],)).fetchone()
                txt = f"{TABLE_TITLES.get(x['table'])}, ID {x['id']}\n\n{r[0]}\n\n{r[1]}" if r else "Строка уже удалена."
        self.detail.setPlainText(txt)

    def _open(self, row):
        if not (0 <= row < len(getattr(self, "_rows", []))):
            return
        wid = self._word_id(self._rows[row])
        if not wid:
            return
        from ui.admin.word_editor_dialog import WordEditorDialog
        word = self.db.get_word(wid)
        if word and WordEditorDialog(self.db, word=word, parent=self).exec():
            self.words_changed.emit()
            self._show(row)
