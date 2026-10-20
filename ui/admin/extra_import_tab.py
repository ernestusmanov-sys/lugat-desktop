"""
Вкладка импорта для фразеологизмов и словосочетаний в AdminWindow.
"""
import os
from pathlib import Path
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QProgressBar, QTextEdit,
    QFileDialog, QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView, QMessageBox,
    QSplitter, QComboBox
)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QColor

from database.db_manager import DatabaseManager
from typing import Optional

C = {
    "white":  "#1d232a", "bg": "#15191e", "bg2": "#222932",
    "border": "#2d3640", "accent": "#2bb3a3", "accent_bg": "#16352f",
    "text":   "#e6edf3", "text2": "#c3cdd6", "text3": "#8b98a5",
    "green":  "#3fb950", "green_bg": "#17301f",
    "red":    "#f47067", "red_bg": "#3a1f22",
    "header": "#10141a",
}


class _ImportWorker(QThread):
    log_line = pyqtSignal(str)
    finished = pyqtSignal(int, int, int)

    def __init__(self, db, table, filepath, direction):
        super().__init__()
        self.db = db
        self.table = table
        self.filepath = filepath
        self.direction = direction

    def run(self):
        try:
            self.log_line.emit(f"Загружаем файл: {Path(self.filepath).name}")
            added, updated, failed = self.db.import_extra_from_file(
                self.table, self.filepath, self.direction
            )
            self.log_line.emit(f"Готово: добавлено {added}, ошибок {failed}")
            self.finished.emit(added, updated, failed)
        except Exception as e:
            self.log_line.emit(f"Ошибка: {e}")
            self.finished.emit(0, 0, 1)


class ExtraImportTab(QWidget):
    """Вкладка импорта и управления для одной таблицы (phraseology или collocations)."""
    data_changed = pyqtSignal()

    def __init__(self, db: DatabaseManager, table: str,
                 title: str, admin_token: str = "", parent=None):
        super().__init__(parent)
        self.db          = db
        self.table       = table
        self.title       = title
        self._token      = admin_token
        self._rows       = []
        self._sync_w     = None
        self._build()
        self._load()

    def _btn(self, text, primary=False, danger=False):
        b = QPushButton(text)
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(34)
        if primary:
            b.setStyleSheet(
                f"QPushButton{{background:{C['accent']};color:#ffffff;border:none;"
                f"border-radius:8px;padding:0 18px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C['text2']};}}"
            )
        elif danger:
            b.setStyleSheet(
                f"QPushButton{{background:{C['red_bg']};color:{C['red']};border:none;"
                f"border-radius:8px;padding:0 14px;}}"
                f"QPushButton:hover{{background:#7a3530;}}"
            )
        else:
            b.setStyleSheet(
                f"QPushButton{{background:{C['bg2']};color:{C['text']};border:1.5px solid {C['border']};"
                f"border-radius:8px;padding:0 14px;}}"
                f"QPushButton:hover{{background:{C['bg']};}}"
            )
        return b

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Тулбар
        tb = QFrame()
        tb.setStyleSheet(
            f"QFrame{{background:{C['white']};border-bottom:1px solid {C['border']};}}"
        )
        tbl = QHBoxLayout(tb)
        tbl.setContentsMargins(16, 10, 16, 10)
        tbl.setSpacing(10)

        title_lbl = QLabel(self.title)
        title_lbl.setStyleSheet(
            f"color:{C['text']};font-size:15px;font-weight:700;background:transparent;"
        )
        tbl.addWidget(title_lbl)
        tbl.addStretch()

        self.count_lbl = QLabel("")
        self.count_lbl.setStyleSheet(f"color:{C['text3']};font-size:12px;background:transparent;")
        tbl.addWidget(self.count_lbl)

        btn_import = self._btn("📥  Импорт файла", primary=True)
        btn_import.clicked.connect(self._import_file)
        tbl.addWidget(btn_import)

        self.btn_sync = self._btn("☁ Сервер")
        self.btn_sync.clicked.connect(self._sync_to_server)
        tbl.addWidget(self.btn_sync)

        self.btn_edit = self._btn("✏️  Редактировать")
        self.btn_edit.setEnabled(False)
        self.btn_edit.clicked.connect(self._edit_selected)
        tbl.addWidget(self.btn_edit)

        self.btn_add = self._btn("➕  Добавить")
        self.btn_add.clicked.connect(self._add_entry)
        tbl.addWidget(self.btn_add)

        self.btn_del = self._btn("🗑  Удалить", danger=True)
        self.btn_del.setEnabled(False)
        self.btn_del.clicked.connect(self._delete_selected)
        tbl.addWidget(self.btn_del)

        L.addWidget(tb)

        # Фильтр направления + поиск
        fbar = QFrame()
        fbar.setStyleSheet(
            f"QFrame{{background:{C['bg2']};border-bottom:1px solid {C['border']};}}"
        )
        fbl = QHBoxLayout(fbar)
        fbl.setContentsMargins(16, 8, 16, 8)
        fbl.setSpacing(10)

        from models.word import SEARCH_DIRECTIONS
        self.dir_combo = QComboBox()
        for k, v in SEARCH_DIRECTIONS.items():
            self.dir_combo.addItem(v, k)
        self.dir_combo.setFixedHeight(30)
        self.dir_combo.setStyleSheet(
            f"QComboBox{{background:{C['white']};border:1.5px solid {C['border']};"
            f"border-radius:7px;padding:4px 10px;color:{C['text']};font-size:12px;}}"
            f"QComboBox:focus{{border-color:{C['accent']};}}"
            f"QComboBox::drop-down{{border:none;width:18px;}}"
        )
        self.dir_combo.currentIndexChanged.connect(self._load)
        fbl.addWidget(QLabel("Направление:"))
        fbl.addWidget(self.dir_combo)
        fbl.addStretch()
        L.addWidget(fbar)

        # Сплиттер: таблица | лог
        splitter = QSplitter(Qt.Vertical)
        splitter.setStyleSheet("QSplitter::handle{background:#2d3640;height:1px;}")

        # Таблица
        self.table_w = QTableWidget()
        self.table_w.setColumnCount(5)
        self.table_w.setHorizontalHeaderLabels(
            ["ID", "Крымскотатарский", "Русский", "Пояснение", "Дата"]
        )
        self.table_w.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_w.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_w.verticalHeader().setVisible(False)
        self.table_w.setShowGrid(False)
        self.table_w.horizontalHeader().setStretchLastSection(True)
        self.table_w.setAlternatingRowColors(True)
        # Компактные строки (владелец 2026-10-20): одна строка текста, длинное — многоточием, целиком — в подсказке.
        self.table_w.setWordWrap(False)
        self.table_w.setTextElideMode(Qt.ElideRight)
        self.table_w.verticalHeader().setDefaultSectionSize(34)
        self.table_w.setStyleSheet(
            "QTableWidget{background:#1d232a;alternate-background-color:#20272f;border:none;}"
            "QTableWidget::item{padding:4px 10px;border-bottom:1px solid #222932;color:#e6edf3;}"
            "QTableWidget::item:selected{background:#16352f;color:#e6edf3;}"
        )
        self.table_w.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table_w.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table_w.setColumnWidth(0, 60)
        self.table_w.setColumnWidth(4, 100)
        def _on_sel():
            has = len(self.table_w.selectedItems()) > 0
            one = len({i.row() for i in self.table_w.selectedItems()}) == 1
            self.btn_edit.setEnabled(one)
            self.btn_del.setEnabled(has)
        self.table_w.itemSelectionChanged.connect(_on_sel)
        self.table_w.cellDoubleClicked.connect(lambda r, c: self._edit_selected())

        # Лог импорта
        log_frame = QFrame()
        log_frame.setStyleSheet(f"QFrame{{background:{C['bg2']};}}")
        lfl = QVBoxLayout(log_frame)
        lfl.setContentsMargins(12, 8, 12, 8)
        lfl.setSpacing(4)
        log_hdr = QLabel("📋  Журнал импорта")
        log_hdr.setStyleSheet(
            f"color:{C['text2']};font-size:12px;font-weight:700;background:transparent;"
        )
        lfl.addWidget(log_hdr)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setFixedHeight(120)
        self.log.setStyleSheet(
            f"QTextEdit{{background:{C['white']};border:1px solid {C['border']};"
            f"border-radius:6px;padding:6px;font-size:12px;color:{C['text2']};}}"
        )
        lfl.addWidget(self.log)

        splitter.addWidget(self.table_w)
        splitter.addWidget(log_frame)
        splitter.setSizes([400, 160])
        L.addWidget(splitter, 1)

    def _load(self):
        direction = self.dir_combo.currentData()
        d = direction if direction != "both" else "ct_ru"
        rows, total = self.db._search_extra(self.table, "", d, 1000, 0)
        self._rows = rows

        self.count_lbl.setText(f"Записей: {total:,}")
        self.table_w.setRowCount(len(rows))
        for i, row in enumerate(rows):
            def cell(t, c=False):
                item = QTableWidgetItem(" ".join(str(t or "").split()))
                if len(str(t or "")) > 60:
                    item.setToolTip(str(t))
                if c:
                    item.setTextAlignment(Qt.AlignCenter)
                return item
            self.table_w.setItem(i, 0, cell(row.get("id", ""), True))
            self.table_w.setItem(i, 1, cell(row.get("crimean_tatar", "")))
            self.table_w.setItem(i, 2, cell(row.get("russian", "")))
            self.table_w.setItem(i, 3, cell(row.get("definition", "")))
            self.table_w.setItem(i, 4, cell(str(row.get("created_at", ""))[:10], True))


    def _import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, f"Импорт в «{self.title}»",
            "", "Excel / Word (*.xlsx *.xls *.docx *.doc)"
        )
        if not path:
            return

        direction = self.dir_combo.currentData()
        if direction == "both":
            direction = "ct_ru"

        self.log.clear()
        self.log.append(f"Начинаем импорт: {Path(path).name}")

        self._worker = _ImportWorker(self.db, self.table, path, direction)
        self._worker.log_line.connect(self.log.append)
        self._worker.finished.connect(self._on_import_done)
        self._worker.start()

    def _on_import_done(self, added, updated, failed):
        msg = f"✓ Импорт завершён: добавлено {added}"
        if failed:
            msg += f", ошибок {failed}"
        self.log.append(msg)
        self._load()
        self.data_changed.emit()

    def _edit_selected(self):
        rows = list({i.row() for i in self.table_w.selectedItems()})
        if len(rows) != 1:
            return
        row_idx = rows[0]
        entry_id = int(self.table_w.item(row_idx, 0).text())
        # Находим запись
        entry = next((r for r in self._rows if r.get("id") == entry_id), None)
        if not entry:
            return
        self._open_editor(entry)

    def _add_entry(self):
        """Добавить новую запись."""
        self._open_editor(None)

    def _open_editor(self, entry: Optional[dict]):
        from PyQt5.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
            QLineEdit, QTextEdit, QDialogButtonBox, QLabel, QFrame
        )

        is_new = entry is None
        dlg = QDialog(self)
        dlg.setWindowTitle("Добавить запись" if is_new else "Редактировать запись")
        dlg.setMinimumWidth(520)
        dlg.setMinimumHeight(380)

        L = QVBoxLayout(dlg)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Шапка
        hdr = QFrame()
        hdr.setStyleSheet(f"background:{C['header']};")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(20, 14, 20, 14)
        ttl = QLabel("✏️  " + ("Новая запись" if is_new else "Редактировать"))
        ttl.setStyleSheet("color:#ffffff;font-size:15px;font-weight:700;background:transparent;")
        hl.addWidget(ttl)
        L.addWidget(hdr)

        # Форма
        body = QFrame()
        body.setStyleSheet(f"background:{C['white']};")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(24, 20, 24, 16)
        bl.setSpacing(12)

        FIELD = (
            f"QLineEdit{{background:{C['white']};border:1.5px solid {C['border']};"
            f"border-radius:7px;padding:7px 12px;color:{C['text']};font-size:13px;}}"
            f"QLineEdit:focus{{border-color:{C['accent']};}}"
        )
        TEXT = (
            f"QTextEdit{{background:{C['white']};border:1.5px solid {C['border']};"
            f"border-radius:7px;padding:7px 12px;color:{C['text']};font-size:13px;}}"
            f"QTextEdit:focus{{border-color:{C['accent']};}}"
        )

        def row_field(label_txt, widget):
            r = QHBoxLayout()
            lbl = QLabel(label_txt)
            lbl.setFixedWidth(130)
            lbl.setStyleSheet(f"color:{C['text2']};font-size:13px;font-weight:600;background:transparent;")
            r.addWidget(lbl)
            r.addWidget(widget, 1)
            bl.addLayout(r)

        ct_edit = QLineEdit(entry.get("crimean_tatar", "") if entry else "")
        ct_edit.setPlaceholderText("Крымскотатарский...")
        ct_edit.setStyleSheet(FIELD)
        ct_edit.setMinimumHeight(36)
        row_field("Крымскотатарский *", ct_edit)

        ru_edit = QLineEdit(entry.get("russian", "") if entry else "")
        ru_edit.setPlaceholderText("Русский перевод...")
        ru_edit.setStyleSheet(FIELD)
        ru_edit.setMinimumHeight(36)
        row_field("Русский *", ru_edit)

        def_edit = QTextEdit(entry.get("definition", "") if entry else "")
        def_edit.setPlaceholderText("Пояснение (необязательно)...")
        def_edit.setStyleSheet(TEXT)
        def_edit.setFixedHeight(70)
        row_field("Пояснение", def_edit)

        ex_edit = QLineEdit(entry.get("example", "") if entry else "")
        ex_edit.setPlaceholderText("Пример употребления...")
        ex_edit.setStyleSheet(FIELD)
        ex_edit.setMinimumHeight(36)
        row_field("Пример", ex_edit)

        err_lbl = QLabel("")
        err_lbl.setStyleSheet(f"color:{C['red']};font-size:12px;background:transparent;")
        bl.addWidget(err_lbl)
        bl.addStretch()
        L.addWidget(body, 1)

        # Кнопки
        footer = QFrame()
        footer.setStyleSheet(f"background:{C['bg2']};border-top:1px solid {C['border']};")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(20, 12, 20, 12)
        fl.setSpacing(10)
        fl.addStretch()

        btn_cancel = QPushButton("Отмена")
        btn_cancel.setStyleSheet(
            f"QPushButton{{background:{C['bg2']};color:{C['text']};border:1.5px solid {C['border']};"
            f"border-radius:8px;padding:7px 18px;font-size:13px;}}"
            f"QPushButton:hover{{background:{C['bg']};}}"
        )
        btn_cancel.clicked.connect(dlg.reject)

        btn_save = QPushButton("Сохранить")
        btn_save.setDefault(True)
        btn_save.setStyleSheet(
            f"QPushButton{{background:{C['accent']};color:#ffffff;border:none;"
            f"border-radius:8px;padding:7px 20px;font-size:13px;font-weight:700;}}"
            f"QPushButton:hover{{background:{C['text2']};}}"
        )

        def _save():
            ct = ct_edit.text().strip()
            ru = ru_edit.text().strip()
            if not ct:
                err_lbl.setText("Введите крымскотатарский текст")
                ct_edit.setFocus()
                return
            if not ru:
                err_lbl.setText("Введите русский перевод")
                ru_edit.setFocus()
                return

            defn = def_edit.toPlainText().strip()
            ex   = ex_edit.text().strip()

            if is_new:
                entry_lang = "ru" if self.dir_combo.currentData() == "ru_ct" else "ct"
                self.db.add_extra_entry(self.table, ct, ru, defn, ex, "", entry_lang)
            else:
                import sqlite3
                conn = sqlite3.connect(str(self.db.db_path))
                conn.execute(
                    f"UPDATE {self.table} SET crimean_tatar=?, russian=?, "
                    f"definition=?, example=?, updated_at=datetime('now') WHERE id=?",
                    (ct, ru, defn, ex, entry["id"])
                )
                conn.commit()
                conn.close()

            self._load()
            self.data_changed.emit()
            dlg.accept()

        btn_save.clicked.connect(_save)
        ct_edit.returnPressed.connect(_save)
        ru_edit.returnPressed.connect(_save)

        fl.addWidget(btn_cancel)
        fl.addWidget(btn_save)
        L.addWidget(footer)
        dlg.exec()

    def _delete_selected(self):
        rows = list({i.row() for i in self.table_w.selectedItems()})
        if not rows:
            return
        reply = QMessageBox.question(
            self, "Удалить",
            f"Удалить {len(rows)} запис{'ь' if len(rows)==1 else 'и'}?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        for r in rows:
            entry_id = int(self.table_w.item(r, 0).text())
            self.db.delete_extra_entry(self.table, entry_id)
        self._load()
        self.data_changed.emit()

    def _sync_to_server(self):
        if not self._token:
            return
        self.btn_sync.setEnabled(False)
        self.log.append("Синхронизация с сервером…")

        class _Sync(QThread):
            done = pyqtSignal(bool, str)

            def __init__(self, token, table):
                super().__init__()
                self._t = token
                self._table = table

            def run(self):
                try:
                    from sync.client_sync import sync_extra_to_server
                    ok, msg = sync_extra_to_server(self._t, self._table)
                    self.done.emit(ok, msg)
                except Exception as e:
                    self.done.emit(False, str(e))

        self._sync_w = _Sync(self._token, self.table)
        self._sync_w.done.connect(self._on_sync_done)
        self._sync_w.start()

    def _on_sync_done(self, ok: bool, msg: str):
        self.btn_sync.setEnabled(True)
        self.log.append(f"{'☁' if ok else '⚠'} Сервер: {msg}")

    def reload(self):
        self._load()
