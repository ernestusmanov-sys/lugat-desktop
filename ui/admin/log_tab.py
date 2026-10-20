from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTableWidget, QTableWidgetItem, QPushButton,
    QFrame, QHeaderView, QAbstractItemView,
    QDialog, QTextEdit, QMessageBox
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor

from database.db_manager import DatabaseManager


# ── Диалог предпросмотра отката ───────────────────────────────────────────────

class RollbackPreviewDialog(QDialog):
    def __init__(self, preview: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Подтверждение отмены импорта")
        self.setMinimumSize(520, 400)
        self.setWindowFlags(
            Qt.Dialog | Qt.WindowCloseButtonHint
        )
        self._build(preview)

    def _build(self, p: dict):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Header
        hdr = QFrame()
        hdr.setStyleSheet("background:#7a4fd0;")
        h_lay = QHBoxLayout(hdr)
        h_lay.setContentsMargins(20, 14, 20, 14)
        title = QLabel("↩️  Отмена импорта")
        title.setStyleSheet("color:#ffffff; font-size:16px; font-weight:bold;")
        h_lay.addWidget(title)
        L.addWidget(hdr)

        # Content
        body = QWidget()
        body.setStyleSheet("background:#1d232a;")
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(24, 20, 24, 20)
        b_lay.setSpacing(12)

        # Файл и дата
        info = QFrame()
        info.setStyleSheet(
            "QFrame { background:#2a2140; border:1px solid #2a2140;"
            "border-radius:8px; }"
        )
        i_lay = QVBoxLayout(info)
        i_lay.setContentsMargins(14, 10, 14, 10)
        i_lay.setSpacing(4)
        i_lay.addWidget(self._row("📄 Файл:", p.get("filename", "—")))
        i_lay.addWidget(self._row("📅 Дата:", p.get("imported_at", "—")[:19]))
        b_lay.addWidget(info)

        # Что будет сделано
        action_lbl = QLabel("Что будет выполнено:")
        action_lbl.setStyleSheet("font-weight:bold; color:#c3cdd6; font-size:13px;")
        b_lay.addWidget(action_lbl)

        del_count  = p.get("to_delete",  0)
        rest_count = p.get("to_restore", 0)

        if del_count:
            a = QLabel(f"🗑  Удалить {del_count:,} новых слов (добавленных этим импортом)")
            a.setStyleSheet("color:#f47067; font-size:13px; padding:4px 0;")
            b_lay.addWidget(a)
        if rest_count:
            a = QLabel(f"↩  Восстановить {rest_count:,} слов до состояния до импорта")
            a.setStyleSheet("color:#e3b341; font-size:13px; padding:4px 0;")
            b_lay.addWidget(a)

        if not del_count and not rest_count:
            a = QLabel("⚠  Снимки не найдены. Возможно импорт был выполнен старой версией.")
            a.setStyleSheet("color:#c3cdd6; font-size:13px;")
            b_lay.addWidget(a)

        # Примеры слов
        samples = p.get("samples", [])
        if samples:
            s_lbl = QLabel("Примеры затронутых слов:")
            s_lbl.setStyleSheet("font-weight:bold; color:#c3cdd6; font-size:12px;")
            b_lay.addWidget(s_lbl)

            log = QTextEdit()
            log.setReadOnly(True)
            log.setMaximumHeight(120)
            log.setStyleSheet("""
                QTextEdit {
                    background:#15191e; border:1px solid #2d3640;
                    border-radius:6px; font-size:12px;
                    font-family: Consolas, monospace; padding:8px;
                }
            """)
            for s in samples:
                ct  = s.get("crimean_tatar") or "—"
                ru  = (s.get("russian") or "")[:40]
                act = {"added": "➕ добавлен", "deleted": "🗑 удалён — вернётся"}.get(s["action"], "🔄 обновлён")
                log.append(f"{act}:  {ct}  —  {ru}")
            b_lay.addWidget(log)

        # Предупреждение
        warn = QLabel("⚠  Это действие необратимо. Отменить откат будет невозможно.")
        warn.setStyleSheet(
            "color:#f47067; font-size:12px; font-weight:bold; padding-top:8px;"
        )
        b_lay.addWidget(warn)

        b_lay.addStretch()
        L.addWidget(body, 1)

        # Footer buttons
        footer = QFrame()
        footer.setStyleSheet("background:#15191e; border-top:1px solid #2d3640;")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 12, 20, 12)
        f_lay.setSpacing(10)
        f_lay.addStretch()

        btn_cancel = QPushButton("Отмена")
        btn_cancel.setMinimumHeight(36)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background:#1d232a; color:#c3cdd6;
                border:1px solid #3a4550; border-radius:7px; padding:0 20px;
            }
            QPushButton:hover { background:#2a323c; }
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_confirm = QPushButton("↩  Отменить импорт")
        btn_confirm.setMinimumHeight(36)
        btn_confirm.setEnabled(del_count > 0 or rest_count > 0)
        btn_confirm.setStyleSheet("""
            QPushButton {
                background:#7a4fd0; color:#ffffff; border:none;
                border-radius:7px; padding:0 20px; font-weight:bold;
            }
            QPushButton:hover { background:#bc8cff; }
            QPushButton:disabled { background:#2d3640; color:#8b98a5; }
        """)
        btn_confirm.clicked.connect(self.accept)

        f_lay.addWidget(btn_cancel)
        f_lay.addWidget(btn_confirm)
        L.addWidget(footer)

    def _row(self, label: str, value: str) -> QLabel:
        lbl = QLabel(f"<b>{label}</b>  {value}")
        lbl.setTextFormat(Qt.RichText)
        lbl.setStyleSheet("color:#c3cdd6; font-size:13px; background:transparent;")
        return lbl


# ── Вкладка журнала импорта ───────────────────────────────────────────────────

class LogTab(QWidget):
    words_changed = pyqtSignal()

    COLUMNS = ["#", "Файл", "Тип", "Добавлено", "Обновлено", "Ошибок", "Статус", "Дата"]

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._build()
        self.reload()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Toolbar
        toolbar = QFrame()
        toolbar.setStyleSheet("QFrame { background:#1d232a; border-bottom:1px solid #2d3640; }")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(16, 12, 16, 12)
        tb.setSpacing(10)

        title = QLabel("📋 Журнал импорта")
        title.setStyleSheet("font-size:15px; font-weight:bold; color:#e6edf3;")
        tb.addWidget(title)
        tb.addStretch()

        self.btn_rollback = QPushButton("↩  Отменить выбранный импорт")
        self.btn_rollback.setMinimumHeight(34)
        self.btn_rollback.setEnabled(False)
        self.btn_rollback.setStyleSheet("""
            QPushButton {
                background:#2a2140; color:#bc8cff;
                border:1px solid #5b4a8a; border-radius:7px;
                padding:0 16px; font-weight:bold;
            }
            QPushButton:hover { background:#2a2140; border-color:#bc8cff; }
            QPushButton:disabled { background:#2a323c; color:#8b98a5; border-color:#2d3640; }
        """)
        self.btn_rollback.setCursor(Qt.PointingHandCursor)
        self.btn_rollback.setToolTip(
            "Отменить выбранный импорт: удалить добавленные слова "
            "и восстановить обновлённые"
        )
        self.btn_rollback.clicked.connect(self._rollback_selected)

        btn_refresh = QPushButton("🔄 Обновить")
        btn_refresh.setMinimumHeight(34)
        btn_refresh.setStyleSheet("""
            QPushButton {
                background:#2a323c; color:#c3cdd6;
                border:1px solid #3a4550; border-radius:7px; padding:0 14px;
            }
            QPushButton:hover { background:#2d3640; }
        """)
        btn_refresh.clicked.connect(self.reload)

        tb.addWidget(self.btn_rollback)
        tb.addWidget(btn_refresh)
        L.addWidget(toolbar)

        # Подсказка
        hint_bar = QFrame()
        hint_bar.setStyleSheet(
            "QFrame { background:#2a2140; border-bottom:1px solid #2a2140; }"
        )
        h_lay = QHBoxLayout(hint_bar)
        h_lay.setContentsMargins(16, 6, 16, 6)
        hint = QLabel(
            "💡  Выберите строку импорта и нажмите «Отменить» — "
            "все изменения того импорта будут откатаны. "
            "Откат доступен только для импортов выполненных в текущей версии приложения."
        )
        hint.setStyleSheet("color:#bc8cff; font-size:11px;")
        hint.setWordWrap(True)
        h_lay.addWidget(hint)
        L.addWidget(hint_bar)

        # Таблица
        self.table = QTableWidget()
        self.table.setColumnCount(len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        # Компактные строки (владелец 2026-10-20): одна строка текста, длинное — многоточием, целиком — в подсказке.
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setStyleSheet("""
            QTableWidget {
                background:#1d232a; border:none;
                alternate-background-color:#20272f;
                selection-background-color:#2a2140;
                selection-color:#e6edf3;
            }
            QTableWidget::item { padding:4px 10px; border-bottom:1px solid #222932; }
            QHeaderView::section {
                background:#15191e; color:#8b98a5; font-size:11px;
                font-weight:bold; padding:8px 10px;
                border:none; border-bottom:2px solid #2d3640;
            }
        """)
        self.table.itemSelectionChanged.connect(self._on_selection)

        col_widths = [45, 200, 110, 105, 110, 85, 110, 140]
        for i, w in enumerate(col_widths):
            self.table.setColumnWidth(i, w)
        # Название импорта забирает свободную ширину, дата — по своей ширине.
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)

        L.addWidget(self.table, 1)

        # Строка статуса
        self.status_label = QLabel("")
        self.status_label.setStyleSheet(
            "color:#c3cdd6; font-size:11px; padding:6px 16px;"
            "background:#15191e; border-top:1px solid #2d3640;"
        )
        L.addWidget(self.status_label)

    def reload(self):
        records = self.db.get_import_log(100)
        self.table.setRowCount(len(records))
        self._records = records

        STATUS_STYLE = {
            "success":     ("#17301f", "#56d364", "✓ Успешно"),
            "rolled_back": ("#15191e", "#c3cdd6", "↩ Откатан"),
            "pending":     ("#2e2612", "#e3b341", "⏳ В процессе"),
            "error":       ("#3a1f22", "#ff938a", "✗ Ошибка"),
        }

        for row, r in enumerate(records):
            status = r.get("status", "success")
            bg, fg, status_text = STATUS_STYLE.get(
                status, ("#15191e", "#c3cdd6", status)
            )

            def cell(text, center=False, bold=False, color=None):
                item = QTableWidgetItem(" ".join(str(text).split()))
                if len(str(text)) > 40:
                    item.setToolTip(str(text))
                if center:
                    item.setTextAlignment(Qt.AlignCenter)
                if bold:
                    f = item.font(); f.setBold(True); item.setFont(f)
                if color:
                    item.setForeground(QColor(color))
                return item

            self.table.setItem(row, 0, cell(r["id"], center=True))
            self.table.setItem(row, 1, cell(r["filename"]))
            self.table.setItem(row, 2, cell(r["file_type"].upper(), center=True))
            self.table.setItem(row, 3, cell(
                f"+{r['words_added']:,}" if r['words_added'] else "—",
                center=True, color="#56d364" if r['words_added'] else None
            ))
            self.table.setItem(row, 4, cell(
                f"~{r['words_updated']:,}" if r['words_updated'] else "—",
                center=True, color="#e3b341" if r['words_updated'] else None
            ))
            self.table.setItem(row, 5, cell(
                f"{r['words_failed']:,}" if r['words_failed'] else "—",
                center=True, color="#ff938a" if r['words_failed'] else None
            ))

            # Статус — цветной бейдж
            status_item = QTableWidgetItem(status_text)
            status_item.setTextAlignment(Qt.AlignCenter)
            status_item.setBackground(QColor(bg))
            status_item.setForeground(QColor(fg))
            self.table.setItem(row, 6, status_item)

            date = r.get("imported_at", "")[:16].replace("T", " ")
            self.table.setItem(row, 7, cell(date, color="#8b98a5"))

        self.status_label.setText(f"Записей: {len(records)}")
        self._on_selection()

    def _on_selection(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._records):
            self.btn_rollback.setEnabled(False)
            return

        rec = self._records[row]
        import_id = rec["id"]
        can = self.db.can_rollback(import_id)
        self.btn_rollback.setEnabled(can)

        if can:
            self.btn_rollback.setToolTip(
                f"Отменить импорт #{import_id} «{rec['filename']}»\n"
                f"Добавлено: {rec['words_added']:,}  |  Обновлено: {rec['words_updated']:,}"
            )
        else:
            status = rec.get("status", "")
            if status == "rolled_back":
                self.btn_rollback.setToolTip("Этот импорт уже был откатан")
            else:
                self.btn_rollback.setToolTip(
                    "Откат недоступен — снимки не найдены.\n"
                    "Возможно импорт выполнялся старой версией приложения."
                )

    def _rollback_selected(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._records):
            return

        rec       = self._records[row]
        import_id = rec["id"]

        # Показываем превью
        preview = self.db.get_rollback_preview(import_id)
        if not preview:
            QMessageBox.warning(self, "Ошибка", "Не удалось получить данные импорта.")
            return

        dlg = RollbackPreviewDialog(preview, self)
        if dlg.exec() != QDialog.Accepted:
            return

        # Выполняем откат
        try:
            deleted, restored = self.db.rollback_import(import_id)
            self.words_changed.emit()
            self.reload()

            QMessageBox.information(
                self,
                "Импорт откатан",
                f"✅ Готово!\n\n"
                f"🗑  Удалено новых слов: {deleted:,}\n"
                f"↩  Восстановлено слов: {restored:,}\n\n"
                f"Файл: «{rec['filename']}»"
            )
        except Exception as e:
            QMessageBox.critical(self, "Ошибка отката", str(e))
