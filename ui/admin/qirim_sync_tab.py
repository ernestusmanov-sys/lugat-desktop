"""Вкладка «Сверка с Qırım Tilim»: чего нет в словаре, что есть только в нём, где текст разный —
по КРУ, рус.-крт. и остальным словарям архива; «Сверка переводов» — КТ→РУ против РУ→КТ, пары из словарей
архива, повторы перевода (владелец 2026-10-20).

Пакет сверки готовит Qırım Tilim (tools/lugat/compare.js); список частей и видов строк — из пакета. Отсюда
отмеченные статьи добавляются в словарь обычным импортом, текст заменяется печатным, статьи удаляются —
каждое действие с записью в «Журнал» и откатом. Находки «Сверки переводов» правятся в карточке слова.
"""
from pathlib import Path

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
    QMessageBox, QPushButton, QShortcut, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit,
    QVBoxLayout, QWidget,
)

from database.db_manager import DatabaseManager
from models.word import Word
from sync.qirim_compare import (
    CROSS_KINDS, DEFAULT_PACKAGE, add_missing, delete_words, item_key, letter, load_dismissed, load_package,
    part_kinds, part_title, replace_text, save_dismissed, side, to_word,
)
from database.history import apply_linked
from ui.admin.word_editor_dialog import WordEditorDialog

BTN = ("QPushButton{background:#1f8f82;color:#ffffff;border:none;border-radius:6px;padding:7px 14px;font-weight:600;}"
       "QPushButton:hover{background:#1f8f82;}QPushButton:disabled{background:#8b98a5;}")
BTN_DANGER = ("QPushButton{background:#3a1f22;color:#f47067;border:1px solid #7a3530;border-radius:6px;padding:7px 14px;"
              "font-weight:600;}QPushButton:hover{background:#3a1f22;border-color:#f47067;}")
BTN2 = ("QPushButton{background:#1d232a;color:#e6edf3;border:1px solid #2d3640;border-radius:6px;padding:7px 14px;}"
        "QPushButton:hover{background:#2a323c;}")


class QirimSyncTab(QWidget):
    import_done = pyqtSignal(int, int, int)

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self.pkg = None
        self.hidden = set()
        self.path = DEFAULT_PACKAGE
        self._build()
        if self.path.exists():
            self._load(self.path)

    # ── интерфейс ─────────────────────────────────────────────────────────
    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(16, 14, 16, 14)
        L.setSpacing(10)

        top = QHBoxLayout()
        self.lbl_file = QLabel("Пакет сверки не загружен")
        self.lbl_file.setStyleSheet("color:#8b98a5;")
        btn_open = QPushButton("Открыть пакет…")
        btn_open.setStyleSheet(BTN2)
        btn_open.clicked.connect(self._choose)
        top.addWidget(self.lbl_file, 1)
        top.addWidget(btn_open)
        L.addLayout(top)

        self.lbl_db = QLabel(f"Словарь: {self.db.db_path}")
        self.lbl_db.setStyleSheet("color:#8b98a5;font-size:11px;")
        L.addWidget(self.lbl_db)

        flt = QHBoxLayout()
        self.cb_part = QComboBox()
        self.cb_part.setMinimumWidth(220)
        self.cb_kind = QComboBox()
        self.cb_kind.setMinimumWidth(240)
        self.cb_letter = QComboBox()
        self.ed_q = QLineEdit()
        self.ed_q.setPlaceholderText("Поиск по заглавию")
        self.cb_letter.currentIndexChanged.connect(self._refresh)
        self.cb_part.currentIndexChanged.connect(self._fill_kinds)
        self.cb_kind.currentIndexChanged.connect(self._fill_letters)
        self.ed_q.textChanged.connect(self._refresh)
        flt.addWidget(QLabel("Часть:"))
        flt.addWidget(self.cb_part)
        flt.addWidget(QLabel("Что:"))
        flt.addWidget(self.cb_kind)
        flt.addWidget(QLabel("Буква:"))
        flt.addWidget(self.cb_letter)
        flt.addWidget(self.ed_q, 1)
        L.addLayout(flt)

        split = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["", "Заглавие", "Текст"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 36)
        # Заглавие — постоянной ширины (меняется мышью): по содержимому столбец растягивался на тысячи
        # пикселей из-за одного длинного заглавия, и перевод уходил за край окна.
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.setColumnWidth(1, 260)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.currentCellChanged.connect(lambda r, *_: self._show(r))
        self.table.cellDoubleClicked.connect(lambda r, _c: self._edit(r))
        # Отметка — своя (☐/☑): клик по первому столбцу, пробел — выделенные строки.
        self.marks = set()
        self.table.cellClicked.connect(lambda r, c: self._toggle([r]) if c == 0 else None)
        QShortcut(QKeySequence(Qt.Key_Space), self.table, activated=lambda: self._toggle(
            sorted({i.row() for i in self.table.selectedIndexes()})))
        split.addWidget(self.table)

        self.detail = QTabWidget()
        self.txt_project = QTextEdit(readOnly=True)
        self.txt_lugat = QTextEdit(readOnly=True)
        self.detail.addTab(self.txt_project, "Печатная редакция (Qırım Tilim)")
        self.detail.addTab(self.txt_lugat, "В словаре")
        split.addWidget(self.detail)
        split.setSizes([420, 200])
        L.addWidget(split, 1)

        bottom = QHBoxLayout()
        self.lbl_count = QLabel("")
        btn_all = QPushButton("Отметить все показанные")
        btn_all.setStyleSheet(BTN2)
        btn_all.clicked.connect(lambda: self._check_all(True))
        btn_none = QPushButton("Снять отметки")
        btn_none.setStyleSheet(BTN2)
        btn_none.clicked.connect(lambda: self._check_all(False))
        bottom.addWidget(self.lbl_count, 1)
        bottom.addWidget(btn_all)
        bottom.addWidget(btn_none)
        L.addLayout(bottom)

        acts = QHBoxLayout()
        self.btn_add = QPushButton("Добавить отмеченные в словарь")
        self.btn_add.setStyleSheet(BTN)
        self.btn_add.clicked.connect(lambda: self._add(force=False))
        self.btn_add_force = QPushButton("Добавить печатную отдельной статьёй")
        self.btn_add_force.setStyleSheet(BTN2)
        self.btn_add_force.clicked.connect(lambda: self._add(force=True))
        self.btn_replace = QPushButton("Заменить текст в словаре печатным")
        self.btn_replace.setStyleSheet(BTN)
        self.btn_replace.clicked.connect(self._replace)
        self.btn_delete = QPushButton("Удалить из словаря")
        self.btn_delete.setStyleSheet(BTN_DANGER)
        self.btn_delete.clicked.connect(self._delete)
        # «Сверка переводов»: дописать недостающий обратный перевод одним действием (с записью в «Журнал»).
        self.btn_fix = QPushButton("Дописать обратный перевод")
        self.btn_fix.setStyleSheet(BTN)
        self.btn_fix.clicked.connect(self._fix)
        self.btn_hide = QPushButton("Скрыть из списка")
        self.btn_hide.setStyleSheet(BTN2)
        self.btn_hide.clicked.connect(self._hide)
        self.btn_unhide = QPushButton("Вернуть скрытые")
        self.btn_unhide.setStyleSheet(BTN2)
        self.btn_unhide.clicked.connect(self._unhide)
        acts.addWidget(self.btn_unhide)
        acts.addStretch(1)
        for b in (self.btn_hide, self.btn_delete, self.btn_add_force, self.btn_replace, self.btn_fix, self.btn_add):
            acts.addWidget(b)
        L.addLayout(acts)

        hint = QLabel("Двойной клик — карточка слова: для «Нет в словаре» — новая статья с текстом печатной редакции, "
                      "для остальных — статья словаря (в «Сверке переводов» — та, где не хватает перевода; если статей "
                      "несколько, выберите); «Дописать обратный перевод» добавляет слово в статью другой части. "
                      "Кнопки работают с отмеченными строками. Добавление, замена текста "
                      "и удаление — отдельная запись в «Журнале», откуда их можно отменить. «Скрыть из списка» словарь не меняет.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#8b98a5;font-size:11px;")
        L.addWidget(hint)

    # ── данные ────────────────────────────────────────────────────────────
    def _choose(self):
        p, _ = QFileDialog.getOpenFileName(self, "Пакет сверки", str(self.path.parent), "Пакет сверки (*.json)")
        if p:
            self._load(Path(p))

    def _load(self, path: Path):
        try:
            self.pkg = load_package(path)
        except Exception as e:  # noqa: BLE001 — показать любую ошибку чтения
            QMessageBox.warning(self, "Сверка", f"Не удалось прочитать пакет:\n{e}")
            return
        self.path = path
        self.hidden = load_dismissed(path)
        when = (self.pkg.get("generated_at") or "")[:16].replace("T", " ")
        self.lbl_file.setText(f"{path.name} от {when}. Частей: {len(self.pkg['parts'])}")
        self.cb_part.blockSignals(True)
        cur = self.cb_part.currentData()
        self.cb_part.clear()
        for k, v in self.pkg["parts"].items():
            n = sum(len(v.get(kind) or []) for kind, _ in part_kinds(self.pkg, k))
            self.cb_part.addItem(f"{part_title(self.pkg, k)} ({n})", k)
        i = self.cb_part.findData(cur)
        self.cb_part.setCurrentIndex(i if i >= 0 else 0)
        self.cb_part.blockSignals(False)
        self._fill_kinds()

    def _fill_kinds(self):
        """Виды строк выбранной части — из пакета (у словарей архива нет «только в словаре», у сверки переводов — свои)."""
        part = self.cb_part.currentData()
        if not self.pkg or part is None:
            return
        self.cb_kind.blockSignals(True)
        cur = self.cb_kind.currentData()
        self.cb_kind.clear()
        for k, title in part_kinds(self.pkg, part):
            self.cb_kind.addItem(f"{title} ({len(self.pkg['parts'][part].get(k) or [])})", k)
        i = self.cb_kind.findData(cur)
        self.cb_kind.setCurrentIndex(i if i >= 0 else 0)
        self.cb_kind.blockSignals(False)
        src = self.pkg["parts"][part].get("source") or "Qırım Tilim"
        self.detail.setTabText(0, "Находка" if part == "cross" else f"Источник: {src}"[:70])
        self._fill_letters()

    def _items(self):
        if not self.pkg:
            return []
        part = self.pkg["parts"].get(self.cb_part.currentData()) or {}
        return part.get(self.cb_kind.currentData(), [])

    def _fill_letters(self):
        self.cb_letter.blockSignals(True)
        cur = self.cb_letter.currentText()
        self.cb_letter.clear()
        self.cb_letter.addItem("все")
        for l in sorted({letter(i) for i in self._items()}, key=lambda s: (not s.isalpha(), s)):
            self.cb_letter.addItem(l)
        i = self.cb_letter.findText(cur)
        self.cb_letter.setCurrentIndex(i if i >= 0 else 0)
        self.cb_letter.blockSignals(False)
        self._refresh()

    def _refresh(self):
        kind = self.cb_kind.currentData()
        l = self.cb_letter.currentText()
        q = self.ed_q.text().strip().lower()
        part = self.cb_part.currentData() or "ct"
        ru = side(part) == "ru"
        cross = kind in CROSS_KINDS
        self.table.setHorizontalHeaderLabels(["", "Слово" if cross else "Русское слово" if ru else "Крымскотатарское слово",
                                              "Что не так" if cross else "Перевод (КТ)" if ru else "Перевод (РУ)"])
        self.shown = [i for i in self._items()
                      if (l in ("", "все") or letter(i) == l) and (not q or q in (i.get("head") or "").lower())
                      and item_key(part, kind, i) not in self.hidden]
        self.table.setRowCount(len(self.shown))
        self.marks = set()
        for r, it in enumerate(self.shown):
            chk = QTableWidgetItem("☐")
            chk.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(r, 0, chk)
            head = it.get("lugat_head") or it.get("head") or ""
            self.table.setItem(r, 1, QTableWidgetItem(head.replace("/", "") if ru else head))   # «аббревиатур/а» — как в Lügat
            self.table.setItem(r, 2, QTableWidgetItem((it.get("lugat_body") or it.get("body") or "")[:200]))
            if it.get("_done"):
                self._paint_done(r)
        self.btn_add.setVisible(kind == "missing")
        self.btn_add_force.setVisible(kind == "differ")
        self.btn_replace.setVisible(kind == "differ")
        self.btn_delete.setVisible(kind in ("only_lugat", "differ"))   # в «Сверке переводов» удалять нечего — правка в карточке
        self.btn_fix.setVisible(kind in ("kt_no_back", "ru_no_back"))
        n_hidden = sum(1 for k in self.hidden if k.startswith(f"{part}|{kind}|"))
        self.btn_unhide.setText(f"Вернуть скрытые ({n_hidden})")
        self.btn_unhide.setEnabled(bool(n_hidden))
        self.lbl_count.setText(f"Показано: {len(self.shown)}")
        self.txt_project.clear()
        self.txt_lugat.clear()

    def _show(self, row: int):
        if row < 0 or row >= len(getattr(self, "shown", [])):
            return
        it = self.shown[row]
        kind = self.cb_kind.currentData()
        place = " · ".join(x for x in (it.get("file"), it.get("location")) if x)
        if kind in CROSS_KINDS:
            self.txt_project.setPlainText(f"{it.get('head')}\n\n{it.get('body')}"
                                          + (f"\n\nВ источнике:\n{it['source_text']}" if it.get("source_text") else "")
                                          + (f"\n\n— {place}" if place else ""))
            lug = it.get("lugat") or []
            self.txt_lugat.setPlainText("\n\n———\n\n".join(f"{w.get('head')}\n\n{w.get('body')}" for w in lug))
        elif kind == "only_lugat":
            self.txt_project.setPlainText("В печатной редакции этого заглавия нет.")
            self.txt_lugat.setPlainText(f"{it.get('head')}\n\n{it.get('body')}")
        else:
            self.txt_project.setPlainText(f"{it.get('lugat_head') or it.get('head')}\n\n{it.get('lugat_body') or it.get('body')}"
                                          + (f"\n\n— {place}" if place else ""))
            lug = it.get("lugat") or []
            self.txt_lugat.setPlainText("\n\n———\n\n".join(f"{w.get('head')}\n\n{w.get('body')}" for w in lug)
                                        or "В словаре этого заглавия нет.")

    def _edit(self, row: int):
        """Карточка слова (как во вкладке «Слова»). Новая статья — с полями из печатной редакции."""
        if row < 0 or row >= len(getattr(self, "shown", [])):
            return
        it = self.shown[row]
        kind = self.cb_kind.currentData()
        part = self.cb_part.currentData()
        if kind == "missing":
            if it.get("added_id"):
                word = self.db.get_word(it["added_id"])
                dlg = WordEditorDialog(self.db, word=word, parent=self) if word else None
            else:
                w = to_word(part, it)
                dlg = WordEditorDialog(self.db, parent=self, prefill=Word(
                    crimean_tatar=w["crimean_tatar"], russian=w["russian"], entry_lang=w["entry_lang"]))
            if not dlg or not dlg.exec():
                return
            if not it.get("added_id"):
                # Диалог только что добавил статью — она последняя в таблице; повторный двойной клик её правит.
                with self.db._connect() as conn:
                    r = conn.execute("SELECT max(id) FROM words").fetchone()
                it["added_id"] = r[0] if r else None
            self._mark_added(row)
            self.import_done.emit(1, 0, 0)
            return
        ids = [it["id"]] if kind == "only_lugat" else [w["id"] for w in it.get("lugat") or []]
        if not ids:
            return
        wid = ids[0]
        if len(ids) > 1:
            labels = [f"{w['head']} — {(w.get('body') or '')[:60]}" for w in it["lugat"]]
            choice, ok = QInputDialog.getItem(self, "Сверка", "В словаре несколько статей с этим заглавием:", labels, 0, False)
            if not ok:
                return
            wid = ids[labels.index(choice)]
        word = self.db.get_word(wid)
        if not word:
            QMessageBox.warning(self, "Сверка", "Статьи уже нет в словаре.")
            return
        if not WordEditorDialog(self.db, word=word, parent=self).exec():
            return
        # Показать сохранённый текст в строке и в панели «В словаре».
        word = self.db.get_word(wid)
        if not word:
            return
        head, body = (word.russian, word.crimean_tatar) if word.entry_lang == "ru" else (word.crimean_tatar, word.russian)
        if kind == "only_lugat":
            it.update(head=head, body=body)
            self.table.item(row, 1).setText(head)
            self.table.item(row, 2).setText(body[:200])
        else:
            for w in it["lugat"]:
                if w["id"] == wid:
                    w.update(head=head, body=body)
        self._mark_added(row)
        self._show(row)
        self.import_done.emit(0, 1, 0)

    def _mark_added(self, row: int):
        """Строка обработана (добавлена, исправлена, заменена): зелёная с «✓» в заглавии — выбирать её можно и дальше."""
        self.shown[row]["_done"] = True
        self._paint_done(row)

    def _paint_done(self, row: int):
        head = self.table.item(row, 1)
        if not head.text().startswith("✓ "):
            head.setText("✓ " + head.text())
        for c in (1, 2):
            self.table.item(row, c).setForeground(Qt.darkGreen)

    def _set_mark(self, row: int, on: bool):
        (self.marks.add if on else self.marks.discard)(row)
        self.table.item(row, 0).setText("☑" if on else "☐")

    def _toggle(self, rows):
        on = any(r not in self.marks for r in rows)
        for r in rows:
            self._set_mark(r, on)
        self._count()

    def _count(self):
        self.lbl_count.setText(f"Показано: {len(self.shown)}" + (f" · отмечено: {len(self.marks)}" if self.marks else ""))

    def _check_all(self, on: bool):
        for r in range(self.table.rowCount()):
            self._set_mark(r, on)
        self._count()

    def _picked(self, what: str):
        """Отмеченные строки; если отметок нет — выделенные мышью (Ctrl/Shift-клик)."""
        rows = sorted(self.marks) or sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            QMessageBox.information(self, "Сверка", f"Отметьте строки, которые нужно {what}: клик по ☐ или выделите их мышью.")
        return rows

    def _ask(self, text: str) -> bool:
        return QMessageBox.question(self, "Сверка", text) == QMessageBox.Yes

    def _add(self, force: bool = False):
        rows = self._picked("добавить")
        if not rows:
            return
        part = self.cb_part.currentData()
        picked = [self.shown[r] for r in rows]
        extra = "\nЗаглавие в словаре уже есть — печатная статья добавится рядом, существующая не изменится." if force else ""
        if not self._ask(f"Добавить в словарь статей: {len(picked)} ({part_title(self.pkg, part)})?{extra}\n"
                         "Это отдельный импорт — его можно отменить во вкладке «Журнал»."):
            return
        added, skipped, failed = add_missing(self.db, part, picked, self.path.name, force=force)
        for r in rows:
            self._mark_added(r)
        QMessageBox.information(self, "Сверка", f"Добавлено: {added}. Пропущено (уже есть): {skipped}. Ошибок: {failed}.")
        self.import_done.emit(added, 0, failed)

    def _lugat_ids(self, it: dict, kind: str):
        return [it["id"]] if kind == "only_lugat" else [w["id"] for w in it.get("lugat") or []]

    def _replace(self):
        rows = self._picked("заменить")
        if not rows:
            return
        part = self.cb_part.currentData()
        pairs = [(wid, self.shown[r]) for r in rows for wid in self._lugat_ids(self.shown[r], "differ")]
        if not self._ask(f"Заменить текст {len(pairs)} статей словаря текстом печатной редакции?\n"
                         "Заглавия не меняются. Отменить можно во вкладке «Журнал»."):
            return
        done = replace_text(self.db, part, pairs, self.path.name)
        for r in rows:
            it = self.shown[r]
            body = to_word(part, it)["crimean_tatar" if side(part) == "ru" else "russian"]
            for w in it.get("lugat") or []:
                w["body"] = body
            self._mark_added(r)
        QMessageBox.information(self, "Сверка", f"Заменено статей: {done}.")
        self.import_done.emit(0, done, 0)

    def _delete(self):
        rows = self._picked("удалить")
        if not rows:
            return
        kind = self.cb_kind.currentData()
        part = self.cb_part.currentData()
        ids = [wid for r in rows for wid in self._lugat_ids(self.shown[r], kind)]
        heads = sorted({self.shown[r].get("head") or "" for r in rows})
        more = " …" if len(heads) > 10 else ""
        if not self._ask(f"Удалить из словаря статей: {len(ids)}?\n{', '.join(heads[:10])}{more}\n\n"
                         "Удаление записывается в «Журнал» — оттуда статьи можно вернуть."):
            return
        done = delete_words(self.db, ids, f"{part_title(self.pkg, part)}, {len(ids)}")
        items = self.pkg["parts"][part]
        for r in rows:
            it = self.shown[r]
            if kind == "only_lugat":
                items["only_lugat"].remove(it)
            else:
                # Статьи в словаре больше нет — печатная переходит в «Нет в словаре».
                items["differ"].remove(it)
                items["missing"].append({k: v for k, v in it.items() if k != "lugat"})
        QMessageBox.information(self, "Сверка", f"Удалено статей: {done}.")
        self._fill_letters()
        self.import_done.emit(0, done, 0)

    def _fix(self):
        """Дописать слово в статьи другой части: «къайыкъ» в «лодка» (kt_no_back), «лодка» в «къайыкъ» (ru_no_back)."""
        rows = [r for r in self._picked("дополнить") if self.shown[r].get("fix")]
        if not rows:
            return
        by_side = {}
        for r in rows:
            f = self.shown[r]["fix"]
            by_side.setdefault(f["side"], []).extend(
                {"kind": "append", "id": i, "add": f["add"], "target": ""} for i in f["ids"])
        n = sum(len(v) for v in by_side.values())
        if not self._ask(f"Дописать обратный перевод в статей: {n}?\n"
                         "Слово добавится в конец статьи через «;». Отменить можно во вкладке «Журнал»."):
            return
        done = 0
        for side_, items in by_side.items():
            part = "РУ → КТ" if side_ == "ru" else "КТ → РУ"
            d, _created = apply_linked(self.db, side_, items, f"Сверка переводов: обратный перевод в части {part}, {len(items)}")
            done += d
        for r in rows:
            self._mark_added(r)
        QMessageBox.information(self, "Сверка", f"Дописано статей: {done}.")
        self.import_done.emit(0, done, 0)

    def _hide(self):
        rows = self._picked("скрыть")
        if not rows:
            return
        part, kind = self.cb_part.currentData(), self.cb_kind.currentData()
        self.hidden |= {item_key(part, kind, self.shown[r]) for r in rows}
        save_dismissed(self.path, self.hidden)
        self._refresh()

    def _unhide(self):
        part, kind = self.cb_part.currentData(), self.cb_kind.currentData()
        self.hidden = {k for k in self.hidden if not k.startswith(f"{part}|{kind}|")}
        save_dismissed(self.path, self.hidden)
        self._refresh()
