"""
Вкладка модерации в административной панели.
Показывает слова присланные пользователями, позволяет одобрить/отклонить.
"""
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTableWidget, QTableWidgetItem, QPushButton,
    QFrame, QAbstractItemView, QMessageBox,
    QTextEdit, QDialog, QDialogButtonBox, QLineEdit,
    QProgressBar, QHeaderView
)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QColor


class PublishWorker(QThread):
    """Загружает dictionary.db на сервер в фоновом потоке."""
    progress = pyqtSignal(int)
    done     = pyqtSignal(bool, str)

    def run(self):
        try:
            from sync.client_sync import (
                get_server_url, load_config, _file_hash, DB_PATH
            )
            import json, hashlib
            from urllib.request import urlopen, Request
            from urllib.parse import urlencode

            server = get_server_url()
            cfg    = load_config()
            token  = cfg.get("admin_token", "")

            if not server:
                self.done.emit(False, "Сервер не настроен")
                return
            if not DB_PATH.exists():
                self.done.emit(False, "dictionary.db не найден")
                return

            self.progress.emit(10)

            # Читаем файл
            with open(DB_PATH, "rb") as f:
                file_data = f.read()

            self.progress.emit(30)

            # Multipart upload
            boundary = "LugatPublish12345"
            part1 = ("--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"dictionary.db\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode("utf-8")
            part2 = ("\r\n--" + boundary + "--\r\n").encode("utf-8")
            body  = part1 + file_data + part2

            self.progress.emit(50)

            url = f"{server}/api/upload_dict"
            req = Request(url, data=body, headers={
                "Content-Type":  f"multipart/form-data; boundary={boundary}",
                "X-Admin-Token": token,
                "User-Agent":    "Lugat-Admin/1.0",
            }, method="POST")

            with urlopen(req, timeout=300) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            self.progress.emit(90)

            if result.get("ok"):
                wc  = result.get("words_count", 0)
                ver = result.get("version", "?")
                # Обновляем локальный конфиг — версия совпадает с сервером
                from sync.client_sync import load_config, save_config
                cfg = load_config()
                cfg["client_version"] = ver
                cfg["client_hash"]    = _file_hash(DB_PATH)
                save_config(cfg)
                self.progress.emit(95)
                # Синхронизируем пользователей на сервер
                try:
                    from sync.client_sync import sync_users_to_server
                    sync_users_to_server()
                except Exception:
                    pass
                self.progress.emit(100)
                self.done.emit(True, f"Опубликовано! Версия {ver}, слов: {wc:,}")
            else:
                self.done.emit(False, result.get("error", "Неизвестная ошибка"))

        except Exception as e:
            self.done.emit(False, f"Ошибка: {e}")


class FetchWorker(QThread):
    done = pyqtSignal(bool, object)

    def __init__(self, endpoint: str, admin_token: str, params: dict = None):
        super().__init__()
        self.endpoint    = endpoint
        self.admin_token = admin_token
        self.params      = params or {}

    def run(self):
        try:
            from sync.client_sync import get_server_url
            import json
            from urllib.request import urlopen, Request
            from urllib.parse import urlencode

            server = get_server_url()
            if not server:
                self.done.emit(False, "Сервер не настроен")
                return

            url = f"{server}{self.endpoint}"
            if self.params:
                url += "?" + urlencode(self.params)

            req = Request(url, headers={
                "X-Admin-Token": self.admin_token,
                "User-Agent":    "Lugat-Admin/1.0",
            })
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
            self.done.emit(True, data)
        except Exception as e:
            self.done.emit(False, str(e))


class ActionWorker(QThread):
    done = pyqtSignal(bool, str)

    def __init__(self, endpoint: str, admin_token: str, body: dict = None):
        super().__init__()
        self.endpoint    = endpoint
        self.admin_token = admin_token
        self.body        = body or {}

    def run(self):
        try:
            from sync.client_sync import get_server_url
            import json
            from urllib.request import urlopen, Request

            server = get_server_url()
            if not server:
                self.done.emit(False, "Сервер не настроен")
                return

            url  = f"{server}{self.endpoint}"
            body = json.dumps(self.body, ensure_ascii=False).encode("utf-8")
            req  = Request(url, data=body, headers={
                "Content-Type":  "application/json",
                "X-Admin-Token": self.admin_token,
                "User-Agent":    "Lugat-Admin/1.0",
            }, method="POST")
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
            if data.get("ok"):
                self.done.emit(True, str(data.get("new_version", "")))
            else:
                self.done.emit(False, data.get("error", "Ошибка"))
        except Exception as e:
            self.done.emit(False, str(e))


class ModerationTab(QWidget):
    words_changed = pyqtSignal()

    COLUMNS = ["#", "Слово", "Перевод", "Местность", "Носитель", "Отправитель", "Дата"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._worker = None
        self._admin_token = self._load_token()
        self._build()

    def _load_token(self) -> str:
        try:
            from sync.client_sync import load_config
            cfg = load_config()
            return cfg.get("admin_token", "")
        except Exception:
            return ""

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Toolbar
        tb_frame = QFrame()
        tb_frame.setStyleSheet("QFrame { background: #1d232a; border-bottom: 1px solid #2d3640; }")
        tb = QHBoxLayout(tb_frame)
        tb.setContentsMargins(16, 10, 16, 10)
        tb.setSpacing(10)

        title = QLabel("🌐  Слова от пользователей")
        title.setStyleSheet("font-size: 15px; font-weight: bold; color: #e6edf3;")
        tb.addWidget(title)

        tb.addStretch()

        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color: #8b98a5; font-size: 12px;")
        tb.addWidget(self.count_label)

        self.btn_refresh = QPushButton("🔄 Загрузить с сервера")
        self.btn_refresh.setMinimumHeight(34)
        self.btn_refresh.setStyleSheet("""
            QPushButton { background: #172a40; color: #2bb3a3;
                border: 1px solid #2f5a8a; border-radius: 7px; padding: 0 14px; }
            QPushButton:hover { background: #16352f; }
        """)
        self.btn_refresh.clicked.connect(self._fetch)
        tb.addWidget(self.btn_refresh)

        self.btn_edit = QPushButton("✏️  Редактировать")
        self.btn_edit.setMinimumHeight(34)
        self.btn_edit.setEnabled(False)
        self.btn_edit.setStyleSheet("""
            QPushButton {
                background: #172a40; color: #2bb3a3;
                border: 1px solid #2f5a8a; border-radius: 7px; padding: 0 14px; font-weight: bold;
            }
            QPushButton:hover { background: #16352f; }
            QPushButton:disabled { background: #2a323c; color: #8b98a5; border-color: #2d3640; }
        """)
        self.btn_edit.setCursor(Qt.PointingHandCursor)
        self.btn_edit.setToolTip("Исправить слово или перевод (двойной клик)")
        self.btn_edit.clicked.connect(self._edit_selected)
        tb.addWidget(self.btn_edit)

        self.btn_approve = QPushButton("✓  Одобрить")
        self.btn_approve.setMinimumHeight(34)
        self.btn_approve.setEnabled(False)
        self.btn_approve.setStyleSheet("""
            QPushButton { background: #17301f; color: #56d364;
                border: none; border-radius: 7px; padding: 0 16px; font-weight: bold; }
            QPushButton:hover { background: #2e6b3a; }
            QPushButton:disabled { background: #2a323c; color: #8b98a5; }
        """)
        self.btn_approve.clicked.connect(self._approve_selected)
        tb.addWidget(self.btn_approve)

        self.btn_reject = QPushButton("✗  Отклонить")
        self.btn_reject.setMinimumHeight(34)
        self.btn_reject.setEnabled(False)
        self.btn_reject.setStyleSheet("""
            QPushButton { background: #3a1f22; color: #f47067;
                border: none; border-radius: 7px; padding: 0 16px; }
            QPushButton:hover { background: #7a3530; }
            QPushButton:disabled { background: #2a323c; color: #8b98a5; }
        """)
        self.btn_reject.clicked.connect(self._reject_selected)
        tb.addWidget(self.btn_reject)

        # Разделитель
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setStyleSheet("color: #c3cdd6;")
        sep.setFixedWidth(1)
        tb.addWidget(sep)

        self.btn_publish = QPushButton("📤  Опубликовать словарь")
        self.btn_publish.setMinimumHeight(34)
        self.btn_publish.setStyleSheet("""
            QPushButton {
                background: #1f8f82; color: #ffffff;
                border: none; border-radius: 7px;
                padding: 0 16px; font-weight: bold;
            }
            QPushButton:hover { background: #26a294; }
            QPushButton:disabled { background: #2d3640; color: #8b98a5; }
        """)
        self.btn_publish.setCursor(Qt.PointingHandCursor)
        self.btn_publish.setToolTip("Загрузить словарь на сервер. Все пользователи получат обновление.")
        self.btn_publish.clicked.connect(self._publish_to_server)
        tb.addWidget(self.btn_publish)

        L.addWidget(tb_frame)

        # Прогресс публикации (скрыт по умолчанию)
        self.pub_progress = QProgressBar()
        self.pub_progress.setVisible(False)
        self.pub_progress.setTextVisible(True)
        self.pub_progress.setFixedHeight(6)
        self.pub_progress.setStyleSheet("""
            QProgressBar {
                background: #2d3640; border: none; border-radius: 3px;
            }
            QProgressBar::chunk { background: #79b8ff; border-radius: 3px; }
        """)
        L.addWidget(self.pub_progress)

        # Подсказка
        hint = QFrame()
        hint.setStyleSheet("QFrame { background: #17301f; border-bottom: 1px solid #2e6b3a; }")
        h_lay = QHBoxLayout(hint)
        h_lay.setContentsMargins(16, 6, 16, 6)
        hl = QLabel(
            "Нажмите «Загрузить с сервера» чтобы увидеть слова присланные пользователями. "
            "После одобрения слово автоматически добавляется в словарь и "
            "становится доступным всем при следующем обновлении."
        )
        hl.setStyleSheet("color: #3fb950; font-size: 11px;")
        hl.setWordWrap(True)
        h_lay.addWidget(hl)
        L.addWidget(hint)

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
            QTableWidget { background:#1d232a; border:none; alternate-background-color:#20272f;
                selection-background-color:#17301f; selection-color:#e6edf3; color:#e6edf3; }
            QTableWidget::item { padding:4px 10px; border-bottom:1px solid #222932; color:#e6edf3; }
            QTableWidget::item:selected { background:#17301f; color:#56d364; }
            QHeaderView::section { background:#15191e; color:#8b98a5; font-size:11px;
                font-weight:bold; padding:8px 10px; border:none; border-bottom:2px solid #2d3640; }
        """)
        col_widths = [40, 160, 200, 120, 120, 130, 140]
        for i, w in enumerate(col_widths):
            self.table.setColumnWidth(i, w)
        # Перевод забирает свободную ширину, дата — по своей ширине.
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.cellDoubleClicked.connect(self._edit_item)
        L.addWidget(self.table, 1)

        # Статус
        self.status_label = QLabel("Нажмите «Загрузить с сервера» для получения данных")
        self.status_label.setStyleSheet(
            "color: #8b98a5; font-size: 11px; padding: 6px 16px; "
            "background: #15191e; border-top: 1px solid #2d3640;"
        )
        L.addWidget(self.status_label)

    def _get_token(self) -> str:
        """Возвращает токен из поля ввода или из сохранённого конфига."""
        if hasattr(self, 'token_edit'):
            t = self.token_edit.text().strip()
            if t:
                return t
        return self._admin_token

    def _save_token(self):
        """Сохраняет токен в sync_config.json."""
        token = self.token_edit.text().strip()
        if not token:
            return
        try:
            from sync.client_sync import load_config, save_config
            cfg = load_config()
            cfg["admin_token"] = token
            save_config(cfg)
            self._admin_token = token
            self.status_label.setText("✓ Токен сохранён")
        except Exception as e:
            self.status_label.setText(f"Ошибка: {e}")

    def _fetch(self):
        self.btn_refresh.setEnabled(False)
        self.status_label.setText("Загружаем с сервера...")
        self._worker = FetchWorker(
            "/api/pending", self._get_token(), {"status": "pending", "limit": 200}
        )
        self._worker.done.connect(self._on_fetched)
        self._worker.start()

    def _on_fetched(self, ok: bool, data):
        self.btn_refresh.setEnabled(True)
        if not ok:
            self.status_label.setText(f"Ошибка: {data}")
            self.status_label.setStyleSheet(
                "color: #f47067; font-size: 11px; padding: 6px 16px; "
                "background: #3a1f22; border-top: 1px solid #2d3640;"
            )
            return

        items = data.get("items", [])
        total = data.get("total", len(items))
        self._items = items
        self._render_table(items)
        self.count_label.setText(f"На модерации: {total}")
        self.status_label.setText(f"Загружено {len(items)} из {total} слов")
        self.status_label.setStyleSheet(
            "color: #c3cdd6; font-size: 11px; padding: 6px 16px; "
            "background: #15191e; border-top: 1px solid #2d3640;"
        )

    def _render_table(self, items: list):
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            def cell(text, color=None):
                c = QTableWidgetItem(" ".join(str(text or "").split()))
                if len(str(text or "")) > 40:
                    c.setToolTip(str(text))
                c.setForeground(QColor(color) if color else QColor("#e6edf3"))
                return c

            self.table.setItem(row, 0, cell(item["id"], "#8b98a5"))
            self.table.setItem(row, 1, cell(item["word"]))
            self.table.setItem(row, 2, cell(item["translation"]))
            self.table.setItem(row, 3, cell(item.get("locality", "")))
            self.table.setItem(row, 4, cell(item.get("speaker", "")))
            self.table.setItem(row, 5, cell(item.get("contributor", "")))
            date = str(item.get("submitted_at", ""))[:10]
            self.table.setItem(row, 6, cell(date, "#8b98a5"))


    def _on_selection(self):
        has = self.table.currentRow() >= 0
        self.btn_edit.setEnabled(has)
        self.btn_approve.setEnabled(has)
        self.btn_reject.setEnabled(has)

    def _current_item(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def _edit_selected(self):
        row = self.table.currentRow()
        if row >= 0:
            self._edit_item(row, 0)

    def _edit_item(self, row: int, col: int):
        if row >= len(self._items):
            return
        item = self._items[row]
        self._open_edit_dialog(item, row)

    def _open_edit_dialog(self, item: dict, row: int):
        """Диалог редактирования слова из очереди модерации."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Редактировать слово")
        dlg.setMinimumWidth(500)
        dlg.setMinimumHeight(420)
        dlg.setWindowFlags(
            Qt.Dialog | Qt.WindowCloseButtonHint
        )
        L = QVBoxLayout(dlg)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Header
        hdr = QFrame()
        hdr.setStyleSheet("background: #10141a;")
        h_lay = QHBoxLayout(hdr)
        h_lay.setContentsMargins(20, 12, 20, 12)
        h_lbl = QLabel("✏️  Редактировать предложенное слово")
        h_lbl.setStyleSheet("color: #ffffff; font-size: 15px; font-weight: bold;")
        h_lay.addWidget(h_lbl)
        L.addWidget(hdr)

        # Form
        body = QFrame()
        body.setStyleSheet("background: #1d232a;")
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(24, 20, 24, 16)
        b_lay.setSpacing(10)

        FIELD_STYLE = ("QLineEdit { background:#1d232a; border:1px solid #3a4550; "
                       "border-radius:6px; padding:6px 10px; font-size:13px; color:#e6edf3; }"
                       "QLineEdit:focus { border-color:#2bb3a3; }")

        def make_row(label_text, value):
            row_lay = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setFixedWidth(110)
            lbl.setStyleSheet("color:#c3cdd6; font-size:13px; font-weight:500;")
            edit = QLineEdit(str(value or ""))
            edit.setMinimumHeight(34)
            edit.setStyleSheet(FIELD_STYLE)
            row_lay.addWidget(lbl)
            row_lay.addWidget(edit, 1)
            b_lay.addLayout(row_lay)
            return edit

        word_edit  = make_row("Слово *",    item.get("word", ""))
        trans_edit = make_row("Перевод *",  item.get("translation", ""))
        ex_edit    = make_row("Пример",     item.get("example", ""))
        loc_edit   = make_row("Местность",  item.get("locality", ""))
        sp_edit    = make_row("Носитель",   item.get("speaker", ""))

        # Мета-информация (только чтение)
        meta = QLabel(
            "От: " + str(item.get("contributor","—")) +
            "  |  Контакт: " + str(item.get("contact","—")) +
            "  |  Дата: " + str(item.get("submitted_at",""))[:10]
        )
        meta.setStyleSheet("color:#8b98a5; font-size:11px; padding-top:8px;")
        b_lay.addWidget(meta)
        b_lay.addStretch()
        L.addWidget(body, 1)

        # Footer
        footer = QFrame()
        footer.setStyleSheet("background:#15191e; border-top:1px solid #2d3640;")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 12, 20, 12)
        f_lay.setSpacing(10)
        f_lay.addStretch()

        err_lbl = QLabel("")
        err_lbl.setStyleSheet("color:#f47067; font-size:12px;")
        f_lay.addWidget(err_lbl)

        btn_cancel = QPushButton("Отмена")
        btn_cancel.setMinimumHeight(36)
        btn_cancel.setStyleSheet(
            "QPushButton { background:#1d232a; color:#c3cdd6; border:1px solid #3a4550; "
            "border-radius:7px; padding:0 18px; } QPushButton:hover { background:#2a323c; }"
        )
        btn_cancel.clicked.connect(dlg.reject)

        btn_save = QPushButton("💾  Сохранить")
        btn_save.setMinimumHeight(36)
        btn_save.setDefault(True)
        btn_save.setStyleSheet(
            "QPushButton { background:#1f8f82; color:#ffffff; border:none; "
            "border-radius:7px; padding:0 20px; font-weight:bold; } "
            "QPushButton:hover { background:#26a294; }"
        )

        def save():
            w = word_edit.text().strip()
            t = trans_edit.text().strip()
            if not w:
                err_lbl.setText("Введите слово")
                word_edit.setFocus()
                return
            if not t:
                err_lbl.setText("Введите перевод")
                trans_edit.setFocus()
                return
            # Обновляем локально
            item["word"]        = w
            item["translation"] = t
            item["example"]     = ex_edit.text().strip()
            item["locality"]    = loc_edit.text().strip()
            item["speaker"]     = sp_edit.text().strip()
            # Обновляем в таблице
            self._items[row] = item
            self._render_table(self._items)
            self.table.selectRow(row)
            self.status_label.setText("Слово отредактировано — теперь нажмите «Одобрить»")
            self.status_label.setStyleSheet(
                "color:#2bb3a3; font-size:11px; padding:6px 16px; "
                "background:#172a40; border-top:1px solid #2d3640;"
            )
            dlg.accept()

        btn_save.clicked.connect(save)
        f_lay.addWidget(btn_cancel)
        f_lay.addWidget(btn_save)
        L.addWidget(footer)
        dlg.exec()

    def _show_detail(self, row: int, col: int):
        # Оставлен для совместимости — теперь вызывает редактор
        self._edit_item(row, col)

    def _old_show_detail(self, row: int, col: int):
        if row >= len(self._items):
            return
        item = self._items[row]
        dlg  = QDialog(self)
        dlg.setWindowTitle(f"Слово: {item['word']}")
        dlg.setMinimumWidth(440)
        L = QVBoxLayout(dlg)
        L.setSpacing(8)

        fields = [
            ("Слово",         item.get("word",        "")),
            ("Перевод",       item.get("translation", "")),
            ("Пример",        item.get("example",     "")),
            ("Местность",     item.get("locality",    "")),
            ("Носитель",      item.get("speaker",     "")),
            ("Отправитель",   item.get("contributor", "")),
            ("Контакт",       item.get("contact",     "")),
            ("Направление",   item.get("direction",   "ct_ru")),
            ("Дата",          str(item.get("submitted_at", ""))[:19]),
        ]
        for label, value in fields:
            if not value:
                continue
            row_lay = QHBoxLayout()
            l = QLabel(f"{label}:")
            l.setFixedWidth(100)
            l.setStyleSheet("color: #c3cdd6; font-size: 12px;")
            v = QLabel(str(value))
            v.setStyleSheet("color: #e6edf3; font-size: 13px;")
            v.setWordWrap(True)
            row_lay.addWidget(l)
            row_lay.addWidget(v, 1)
            L.addLayout(row_lay)

        btns = QDialogButtonBox(
            QDialogButtonBox.Ok
        )
        btns.accepted.connect(dlg.accept)
        L.addWidget(btns)
        dlg.exec()

    def _approve_selected(self):
        item = self._current_item()
        if not item:
            return

        reply = QMessageBox.question(
            self, "Одобрить слово",
            f"Добавить «{item['word']}» → «{item['translation']}» в словарь?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return

        self.btn_approve.setEnabled(False)
        self.btn_reject.setEnabled(False)
        self.status_label.setText("Добавляем в словарь...")

        # Шаг 1: добавляем в локальную БД напрямую (не через сервер)
        local_ok, local_msg = self._add_to_local_db(item)
        if not local_ok:
            QMessageBox.critical(self, "Ошибка", "Не удалось добавить в словарь:\n" + local_msg)
            self.btn_approve.setEnabled(True)
            self.btn_reject.setEnabled(True)
            return

        # Шаг 2: параллельно — меняем статус на сервере И публикуем словарь
        self._worker = ActionWorker(
            f"/api/approve/{item['id']}", self._get_token()
        )
        self._worker.done.connect(lambda ok, msg: self._on_action(ok, local_msg, "approved"))
        self._worker.start()

        # Шаг 3: автоматически публикуем обновлённый словарь на сервер
        self._auto_publish()

    def _auto_publish(self):
        """Тихая фоновая публикация без диалогов."""
        self.btn_publish.setEnabled(False)
        self.pub_progress.setVisible(True)
        self.pub_progress.setValue(0)
        self.status_label.setText("Публикуем обновление на сервер...")

        self._pub_worker = PublishWorker()
        self._pub_worker.progress.connect(self.pub_progress.setValue)
        self._pub_worker.done.connect(self._on_auto_publish_done)
        self._pub_worker.start()

    def _on_auto_publish_done(self, ok: bool, msg: str):
        self.btn_publish.setEnabled(True)
        self.pub_progress.setVisible(False)
        if ok:
            self.status_label.setStyleSheet(
                "color: #3fb950; font-size: 11px; padding: 6px 16px; "
                "background: #17301f; border-top: 1px solid #2d3640;"
            )
            self.status_label.setText("✓ Слово добавлено и опубликовано — " + msg)
        else:
            self.status_label.setStyleSheet(
                "color: #e3b341; font-size: 11px; padding: 6px 16px; "
                "background: #2e2612; border-top: 1px solid #2d3640;"
            )
            self.status_label.setText(
                "⚠ Слово добавлено локально, публикация не удалась: " + msg +
                ". Нажмите «Опубликовать словарь» вручную."
            )

    def _add_to_local_db(self, item: dict) -> tuple:
        """Добавляет слово напрямую в локальную dictionary.db."""
        try:
            from pathlib import Path
            from database.db_manager import DatabaseManager
            from models.word import Word

            db = DatabaseManager()
            entry_lang = "ru" if item.get("direction") == "ru_ct" else "ct"

            word = Word(
                crimean_tatar = item["word"]        if entry_lang == "ct" else item["translation"],
                russian       = item["translation"] if entry_lang == "ct" else item["word"],
                definition_ct = item.get("example",  ""),
                tags          = item.get("locality", ""),
                entry_lang    = entry_lang,
            )
            db.add_word(word)
            db.rebuild_fts()
            return True, f"✓ «{item['word']}» добавлено в словарь"
        except Exception as e:
            return False, str(e)

    def _reject_selected(self):
        item = self._current_item()
        if not item:
            return

        reason, ok = self._ask_reason()
        if not ok:
            return

        self.btn_approve.setEnabled(False)
        self.btn_reject.setEnabled(False)

        self._worker = ActionWorker(
            f"/api/reject/{item['id']}", self._get_token(), {"reason": reason}
        )
        self._worker.done.connect(lambda ok, msg: self._on_action(ok, msg, "rejected"))
        self._worker.start()

    def _ask_reason(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Причина отклонения")
        dlg.setMinimumWidth(360)
        L = QVBoxLayout(dlg)
        lbl = QLabel("Укажите причину (необязательно):")
        lbl.setStyleSheet("color: #c3cdd6; font-size: 13px;")
        edit = QLineEdit()
        edit.setPlaceholderText("Например: дубликат, некорректный перевод...")
        edit.setMinimumHeight(36)
        btns = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        L.addWidget(lbl)
        L.addWidget(edit)
        L.addWidget(btns)
        result = dlg.exec()
        return edit.text().strip(), result == QDialog.Accepted

    def _publish_to_server(self):
        from PyQt5.QtWidgets import QMessageBox
        from database.db_manager import DatabaseManager
        db    = DatabaseManager()
        stats = db.get_stats()
        total = stats["total"]
        msg   = "Загрузить словарь (" + str(total) + " слов) на сервер?\n\nПосле публикации все пользователи получат обновление."
        reply = QMessageBox.question(
            self, "Опубликовать словарь", msg,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return
        self.btn_publish.setEnabled(False)
        self.btn_publish.setText("Публикуем...")
        self.pub_progress.setVisible(True)
        self.pub_progress.setValue(0)
        self.status_label.setText("Загружаем словарь на сервер...")
        self.status_label.setStyleSheet(
            "color: #79b8ff; font-size: 11px; padding: 6px 16px; "
            "background: #172a40; border-top: 1px solid #2d3640;"
        )
        self._pub_worker = PublishWorker()
        self._pub_worker.progress.connect(self.pub_progress.setValue)
        self._pub_worker.done.connect(self._on_publish_done)
        self._pub_worker.start()


    def _on_publish_done(self, ok: bool, msg: str):
        self.btn_publish.setEnabled(True)
        self.btn_publish.setText("📤  Опубликовать словарь")
        self.pub_progress.setVisible(False)
        if ok:
            self.status_label.setStyleSheet(
                "color: #3fb950; font-size: 11px; padding: 6px 16px; "
                "background: #17301f; border-top: 1px solid #2d3640;"
            )
            self.status_label.setText("✓ " + msg)
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "Готово!",
                "✅ " + msg + "\n\nПользователи получат уведомление при следующем запуске."
            )
        else:
            self.status_label.setStyleSheet(
                "color: #f47067; font-size: 11px; padding: 6px 16px; "
                "background: #3a1f22; border-top: 1px solid #2d3640;"
            )
            self.status_label.setText("✗ " + msg)


    def _on_action(self, ok: bool, msg: str, action: str):
        # Для approved: ok может быть False (сервер недоступен),
        # но слово уже добавлено локально — это нормально
        if action == "approved" or ok:
            status = msg if action == "approved" else f"✓ Слово отклонено"
            self.status_label.setStyleSheet(
                "color: #3fb950; font-size: 11px; padding: 6px 16px; "
                "background: #17301f; border-top: 1px solid #2d3640;"
            )
            self.status_label.setText(status)

            if action == "approved":
                self.words_changed.emit()   # обновляем список слов в главном окне

            # Удаляем из таблицы модерации
            row = self.table.currentRow()
            if 0 <= row < len(self._items):
                self._items.pop(row)
                self.table.removeRow(row)
        else:
            self.status_label.setStyleSheet(
                "color: #f47067; font-size: 11px; padding: 6px 16px; "
                "background: #3a1f22; border-top: 1px solid #2d3640;"
            )
            self.status_label.setText(f"Ошибка: {msg}")
            self.btn_approve.setEnabled(True)
            self.btn_reject.setEnabled(True)
