from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QPushButton, QLineEdit, QLabel,
    QComboBox, QHeaderView, QAbstractItemView, QMessageBox,
    QFrame, QMenu, QShortcut
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QThread, QPoint
from PyQt5.QtGui import QColor, QCursor, QKeySequence

from database.db_manager import DatabaseManager
from models.word import Word, PARTS_OF_SPEECH
from ui.admin.word_editor_dialog import WordEditorDialog
from typing import List, Optional


BTN_STYLE_PRIMARY = "QPushButton{background:#1f8f82;color:#ffffff;border:none;border-radius:7px;padding:0 16px;font-size:13px;font-weight:600;}QPushButton:hover{background:#1f8f82;}QPushButton:pressed{background:#1a7a6f;}"

BTN_STYLE_SECONDARY = "QPushButton{background:#2a323c;color:#2bb3a3;border:1.5px solid #2f5a8a;border-radius:7px;padding:0 14px;font-size:13px;font-weight:600;}QPushButton:hover{background:#172a40;border-color:#2bb3a3;}QPushButton:pressed{background:#2f5a8a;}QPushButton:disabled{background:#2a323c;color:#8b98a5;border-color:#2d3640;}"

BTN_STYLE_DANGER = "QPushButton{background:#3a1f22;color:#f47067;border:1.5px solid #7a3530;border-radius:7px;padding:0 14px;font-size:13px;}QPushButton:hover{background:#3a1f22;border-color:#f47067;}QPushButton:pressed{background:#7a3530;}QPushButton:disabled{background:#2a323c;color:#8b98a5;border-color:#2d3640;}"


class WordsTab(QWidget):
    words_changed = pyqtSignal()

    COLUMNS = ["ID", "Крымскотатарский", "Русский", "Часть речи", "Проверено", "Изменено"]
    COL_WIDTHS = [55, 210, 210, 130, 75, 110]

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._words: List[Word] = []
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(350)
        self._timer.timeout.connect(self._load)
        self._build()
        self._setup_shortcuts()
        self._load()

    # ── Build UI ──────────────────────────────────────────────────────────────

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        L.addWidget(self._build_toolbar())
        L.addWidget(self._build_hint_bar())
        L.addWidget(self._build_table(), 1)
        L.addWidget(self._build_status_bar())

    def _build_toolbar(self) -> QFrame:
        toolbar = QFrame()
        toolbar.setStyleSheet("QFrame{background:#1d232a;border-bottom:1px solid #2d3640;}")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(14, 10, 14, 10)
        tb.setSpacing(8)

        # Search
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍  Поиск по словам...")
        self.search.setMinimumHeight(34)
        self.search.setMaximumWidth(300)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda: self._timer.start())

        # POS filter
        self.pos_filter = QComboBox()
        self.pos_filter.setMinimumHeight(34)
        self.pos_filter.setMinimumWidth(150)
        self.pos_filter.addItem("Все части речи", "")
        for pos in PARTS_OF_SPEECH[1:]:
            self.pos_filter.addItem(pos.capitalize(), pos)
        self.pos_filter.currentIndexChanged.connect(self._load)

        # Verified filter
        self.verified_filter = QComboBox()
        self.verified_filter.setMinimumHeight(34)
        self.verified_filter.setMinimumWidth(130)
        self.verified_filter.addItem("Все слова", "all")
        self.verified_filter.addItem("✓ Проверенные", "verified")
        self.verified_filter.addItem("○ На проверке", "unverified")
        self.verified_filter.currentIndexChanged.connect(self._load)

        tb.addWidget(self.search)
        tb.addWidget(self.pos_filter)
        tb.addWidget(self.verified_filter)
        tb.addStretch()

        # Action buttons
        self.count_label = QLabel("Слов: 0")
        self.count_label.setStyleSheet("color:#8b98a5;font-size:12px;font-weight:500;margin-right:8px;")

        btn_add = QPushButton("＋  Добавить")
        btn_add.setMinimumHeight(34)
        btn_add.setStyleSheet(BTN_STYLE_PRIMARY)
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.setToolTip("Добавить новое слово  (Ctrl+N)")
        btn_add.clicked.connect(self._add_word)

        self.btn_edit = QPushButton("✏️  Редактировать")
        self.btn_edit.setMinimumHeight(34)
        self.btn_edit.setEnabled(False)
        self.btn_edit.setStyleSheet(BTN_STYLE_SECONDARY)
        self.btn_edit.setCursor(Qt.PointingHandCursor)
        self.btn_edit.setToolTip("Редактировать выбранное слово  (Enter или двойной клик)")
        self.btn_edit.clicked.connect(self._edit_selected)

        self.btn_delete = QPushButton("🗑  Удалить")
        self.btn_delete.setMinimumHeight(34)
        self.btn_delete.setEnabled(False)
        self.btn_delete.setStyleSheet(BTN_STYLE_DANGER)
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setToolTip("Удалить выбранные слова  (Del)")
        self.btn_delete.clicked.connect(self._delete_selected)

        tb.addWidget(self.count_label)
        tb.addWidget(btn_add)
        tb.addWidget(self.btn_edit)
        tb.addWidget(self.btn_delete)
        return toolbar

    def _build_hint_bar(self) -> QFrame:
        bar = QFrame()
        bar.setStyleSheet("QFrame{background:#172a40;border-bottom:1px solid #2f5a8a;}")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 5, 14, 5)
        hint = QLabel(
            "💡  Двойной клик или Enter — редактировать слово  ·  "
            "Del — удалить  ·  Ctrl+N — добавить  ·  "
            "ПКМ — контекстное меню"
        )
        hint.setStyleSheet("color:#2bb3a3;font-size:11px;")
        lay.addWidget(hint)
        return bar

    def _build_table(self) -> QTableWidget:
        self.table = QTableWidget()
        self.table.setColumnCount(len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        # Компактные строки (владелец 2026-10-20): одна строка текста, длинное — многоточием, целиком — в подсказке.
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)

        self.table.setStyleSheet("QTableWidget{background:#1d232a;border:none;alternate-background-color:#20272f;selection-background-color:#16352f;selection-color:#e6edf3;}QTableWidget::item{padding:4px 10px;border-bottom:1px solid #15191e;color:#e6edf3;}QTableWidget::item:selected{background:#16352f;color:#e6edf3;}QHeaderView::section{background:#2a323c;color:#8b98a5;font-size:11px;font-weight:700;padding:9px 12px;border:none;border-bottom:2px solid #2d3640;}QHeaderView::section:hover{background:#15191e;color:#c3cdd6;}")

        for i, w in enumerate(self.COL_WIDTHS):
            self.table.setColumnWidth(i, w)
        # Перевод забирает свободную ширину: в компактной строке он иначе обрезается сразу.
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)

        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.cellDoubleClicked.connect(lambda r, c: self._edit_word_at_row(r))
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        return self.table

    def _build_status_bar(self) -> QFrame:
        bar = QFrame()
        bar.setFixedHeight(28)
        bar.setStyleSheet("QFrame{background:#1d232a;border-top:1px solid #2d3640;}")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 0, 14, 0)
        self.status_label = QLabel("Готово")
        self.status_label.setStyleSheet("color:#8b98a5;font-size:11px;")
        lay.addWidget(self.status_label)
        lay.addStretch()
        self.sel_label = QLabel("")
        self.sel_label.setStyleSheet("color:#c3cdd6;font-size:11px;")
        lay.addWidget(self.sel_label)
        return bar

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+N"), self, self._add_word)
        QShortcut(QKeySequence("Return"),  self.table, self._edit_selected)
        QShortcut(QKeySequence("Delete"),  self.table, self._delete_selected)

    # ── Data loading ──────────────────────────────────────────────────────────

    def _load(self):
        query      = self.search.text().strip()
        pos        = self.pos_filter.currentData()
        ver_filter = self.verified_filter.currentData()

        self.status_label.setText("Загрузка...")
        self.count_label.setText("...")

        class _Loader(QThread):
            done = pyqtSignal(list, int)
            def __init__(self, db, q, p):
                super().__init__()
                self.db, self.q, self.p = db, q, p
            def run(self):
                words, total = self.db.get_words_admin(self.q, self.p, limit=500)
                self.done.emit(words, total)

        self._loader = _Loader(self.db, query, pos)

        def on_done(words, total):
            if ver_filter == "verified":
                words = [w for w in words if w.is_verified]
            elif ver_filter == "unverified":
                words = [w for w in words if not w.is_verified]

            self._words = words
            shown = len(words)
            self.count_label.setText(f"Слов: {total:,}")
            self.status_label.setText(
                f"Показано {shown} из {total}" if shown != total
                else f"Всего: {total:,} слов"
            )
            self._render_table(words)

        self._loader.done.connect(on_done)
        self._loader.start()

    def _render_table(self, words):
        shown = len(words)

        self.table.setSortingEnabled(False)
        self.table.setRowCount(shown)

        self._by_id = {w.id: w for w in words}
        for row, w in enumerate(words):
            id_item = self._cell(str(w.id), center=True)
            # Слово строки — по id в ячейке: после сортировки по столбцу номер строки ≠ индекс в self._words.
            id_item.setData(Qt.UserRole, w.id)
            self.table.setItem(row, 0, id_item)
            # Заголовок статьи (КТ или РУ — зависит от entry_lang)
            self.table.setItem(row, 1, self._cell(w.headword, bold=True))
            self.table.setItem(row, 2, self._cell(w.translation))
            pos_text = w.part_of_speech
            if w.entry_lang == "ru":
                pos_text = (pos_text + "  🟢").strip() if pos_text else "🟢"
            self.table.setItem(row, 3, self._cell(pos_text))

            ver_item = QTableWidgetItem("✓" if w.is_verified else "")
            ver_item.setTextAlignment(Qt.AlignCenter)
            ver_item.setForeground(QColor("#3fb950" if w.is_verified else "#3a4550"))
            self.table.setItem(row, 4, ver_item)

            date = w.updated_at[:10] if w.updated_at else (w.created_at[:10] if w.created_at else "")
            self.table.setItem(row, 5, self._cell(date, muted=True))

        self.table.setSortingEnabled(True)

    def _cell(
        self, text: str,
        center: bool = False,
        bold: bool = False,
        muted: bool = False,
    ) -> QTableWidgetItem:
        # В компактной строке — одной строкой; длинный текст целиком — в подсказке.
        item = QTableWidgetItem(" ".join((text or "").split()))
        if len(text or "") > 60:
            item.setToolTip(text)
        if center:
            item.setTextAlignment(Qt.AlignCenter)
        if bold:
            font = item.font()
            font.setBold(True)
            item.setFont(font)
        if muted:
            item.setForeground(QColor("#8b98a5"))
        return item

    # ── Selection handling ────────────────────────────────────────────────────

    def _on_selection_changed(self):
        rows = self._selected_rows()
        has_single = len(rows) == 1
        has_any    = len(rows) > 0

        self.btn_edit.setEnabled(has_single)
        self.btn_delete.setEnabled(has_any)

        if has_any:
            self.sel_label.setText(f"Выбрано: {len(rows)}")
        else:
            self.sel_label.setText("")

    def _selected_rows(self) -> List[int]:
        return sorted(set(i.row() for i in self.table.selectedItems()))

    def _word_at_row(self, row: int) -> Optional[Word]:
        item = self.table.item(row, 0) if 0 <= row < self.table.rowCount() else None
        if item is None:
            return None
        return getattr(self, "_by_id", {}).get(item.data(Qt.UserRole))

    # ── CRUD actions ──────────────────────────────────────────────────────────

    def _add_word(self):
        dlg = WordEditorDialog(self.db, parent=self)
        if dlg.exec():
            self.words_changed.emit()
            self._load()
            self.status_label.setText("✓ Слово добавлено")

    def _edit_selected(self):
        rows = self._selected_rows()
        if len(rows) == 1:
            self._edit_word_at_row(rows[0])

    def _edit_word_at_row(self, row: int):
        stub = self._word_at_row(row)
        if not stub:
            return
        word = self.db.get_word(stub.id)   # full load with examples
        if not word:
            return
        dlg = WordEditorDialog(self.db, word=word, parent=self)
        if dlg.exec():
            self.words_changed.emit()
            self._load()
            self.status_label.setText(f"✓ Слово «{word.crimean_tatar}» обновлено")
            # Restore selection to same approximate row
            if row < self.table.rowCount():
                self.table.selectRow(row)

    def _delete_selected(self):
        rows = self._selected_rows()
        if not rows:
            return
        picked = [w for w in (self._word_at_row(r) for r in rows) if w]
        ids   = [w.id for w in picked]
        names = [w.headword for w in picked]

        if len(ids) == 1:
            msg = f"Удалить слово «{names[0]}»?\nВернуть можно во вкладке «Журнал»."
        else:
            preview = ", ".join(f"«{n}»" for n in names[:5])
            if len(names) > 5:
                preview += f" и ещё {len(names) - 5}"
            msg = f"Удалить {len(ids)} слов: {preview}?\nВернуть можно во вкладке «Журнал»."

        reply = QMessageBox.question(
            self, "Подтверждение удаления", msg,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            # Удаление — записью в журнале со снимками: откат во вкладке «Журнал» возвращает слова с примерами.
            from sync.qirim_compare import delete_words
            more = " …" if len(names) > 3 else ""
            delete_words(self.db, ids, "", title=f"Удаление во вкладке «Слова»: {', '.join(names[:3])}{more}")
            self.words_changed.emit()
            self._load()
            self.status_label.setText(f"✓ Удалено слов: {len(ids)}")

    # ── Context menu ──────────────────────────────────────────────────────────

    def _show_context_menu(self, pos: QPoint):
        row = self.table.rowAt(pos.y())
        if row < 0:
            return

        # Select the row under cursor if not already selected
        if row not in self._selected_rows():
            self.table.selectRow(row)

        rows   = self._selected_rows()
        word   = self._word_at_row(row)
        if not word:
            return

        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background:#1d232a; border:1px solid #2d3640;
                border-radius:8px; padding:4px;
            }
            QMenu::item {
                padding:7px 20px 7px 12px; border-radius:5px;
                color:#c3cdd6; font-size:13px;
            }
            QMenu::item:selected { background:#16352f; color:#2bb3a3; }
            QMenu::separator { height:1px; background:#2a323c; margin:4px 8px; }
        """)

        act_edit = menu.addAction(f"✏️  Редактировать «{word.crimean_tatar}»")
        act_edit.setEnabled(len(rows) == 1)

        menu.addSeparator()

        # Toggle verified
        if len(rows) == 1:
            if word.is_verified:
                act_verify = menu.addAction("○  Снять отметку «Проверено»")
            else:
                act_verify = menu.addAction("✓  Отметить как проверенное")
        else:
            act_verify = None

        menu.addSeparator()

        act_del = menu.addAction(
            f"🗑  Удалить ({len(rows)} шт.)" if len(rows) > 1 else f"🗑  Удалить «{word.crimean_tatar}»"
        )
        act_del.setProperty("danger", True)

        chosen = menu.exec(QCursor.pos())

        if chosen == act_edit:
            self._edit_word_at_row(row)
        elif act_verify and chosen == act_verify:
            self._toggle_verified(row)
        elif chosen == act_del:
            self._delete_selected()

    def _toggle_verified(self, row: int):
        word = self._word_at_row(row)
        if not word:
            return
        full = self.db.get_word(word.id)
        if not full:
            return
        full.is_verified = not full.is_verified
        self.db.update_word(full)
        self.words_changed.emit()
        self._load()
        if row < self.table.rowCount():
            self.table.selectRow(row)
        status = "проверенным" if full.is_verified else "непроверенным"
        self.status_label.setText(f"✓ «{full.crimean_tatar}» отмечено как {status}")

    # ── Public ────────────────────────────────────────────────────────────────

    def reload(self):
        self._load()
