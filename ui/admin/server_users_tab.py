"""
Вкладка управления пользователями сервера в AdminWindow.
Позволяет создавать/удалять/изменять редакторов и администраторов удалённо.
"""
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTableWidget, QTableWidgetItem, QAbstractItemView,
    QHeaderView, QMessageBox, QDialog, QLineEdit, QComboBox,
    QCheckBox, QFormLayout
)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QColor
from typing import Optional

C = {
    "white": "#1d232a", "bg": "#15191e", "bg2": "#222932",
    "border": "#2d3640", "accent": "#2bb3a3", "text": "#e6edf3",
    "text2": "#c3cdd6", "text3": "#8b98a5",
    "green": "#3fb950", "green_bg": "#17301f",
    "red": "#f47067", "red_bg": "#3a1f22",
    "header": "#10141a",
}


class _Loader(QThread):
    done = pyqtSignal(list, str)
    def __init__(self, token):
        super().__init__()
        self.token = token
    def run(self):
        try:
            from sync.client_sync import get_server_users
            users = get_server_users(self.token)
            self.done.emit(users, "")
        except Exception as e:
            self.done.emit([], str(e))


class ServerUsersTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._users = []
        try:
            from sync.client_sync import load_config
            cfg = load_config()
            self._token = cfg.get("admin_token", "")
        except Exception:
            self._token = ""
        self._build()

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
                f"QPushButton{{background:{C['bg2']};color:{C['text']};"
                f"border:1.5px solid {C['border']};border-radius:8px;padding:0 14px;}}"
                f"QPushButton:hover{{background:{C['bg']};}}"
            )
        return b

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Тулбар
        tb = QFrame()
        tb.setStyleSheet(f"QFrame{{background:{C['white']};border-bottom:1px solid {C['border']};}}")
        tbl = QHBoxLayout(tb)
        tbl.setContentsMargins(16, 10, 16, 10)
        tbl.setSpacing(10)

        title = QLabel("👥  Пользователи сервера")
        title.setStyleSheet(f"color:{C['text']};font-size:15px;font-weight:700;background:transparent;")
        tbl.addWidget(title)
        tbl.addStretch()

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet(f"color:{C['text3']};font-size:12px;background:transparent;")
        tbl.addWidget(self.status_lbl)

        btn_refresh = self._btn("🔄  Обновить")
        btn_refresh.clicked.connect(self._load)
        tbl.addWidget(btn_refresh)

        btn_add = self._btn("➕  Добавить", primary=True)
        btn_add.clicked.connect(self._add_user)
        tbl.addWidget(btn_add)

        self.btn_edit = self._btn("✏️  Изменить")
        self.btn_edit.setEnabled(False)
        self.btn_edit.clicked.connect(self._edit_user)
        tbl.addWidget(self.btn_edit)

        self.btn_del = self._btn("🗑  Удалить", danger=True)
        self.btn_del.setEnabled(False)
        self.btn_del.clicked.connect(self._delete_user)
        tbl.addWidget(self.btn_del)

        L.addWidget(tb)

        # Подсказка
        info = QFrame()
        info.setStyleSheet(f"QFrame{{background:#17301f;border-bottom:1px solid {C['border']};}}")
        il = QHBoxLayout(info)
        il.setContentsMargins(16, 8, 16, 8)
        info_lbl = QLabel(
            "ℹ️  Пользователи создаются на сервере и могут войти в AdminWindow с любого ПК. "
            "Нажмите «Обновить» для загрузки списка."
        )
        info_lbl.setStyleSheet(f"color:{C['text2']};font-size:12px;background:transparent;")
        info_lbl.setWordWrap(True)
        il.addWidget(info_lbl)
        L.addWidget(info)

        # Таблица
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Логин", "ФИО", "Роль", "Активен", "Последний вход"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 50)
        self.table.setColumnWidth(1, 140)
        self.table.setColumnWidth(2, 180)
        self.table.setColumnWidth(3, 100)
        self.table.setColumnWidth(4, 80)
        self.table.itemSelectionChanged.connect(self._on_sel)
        self.table.cellDoubleClicked.connect(lambda r, c: self._edit_user())
        L.addWidget(self.table, 1)

    def _on_sel(self):
        has = len(self.table.selectedItems()) > 0
        self.btn_edit.setEnabled(has)
        self.btn_del.setEnabled(has)

    def _load(self):
        self.status_lbl.setText("⏳ Подключение к серверу...")
        self._loader = _Loader(self._token)
        self._loader.done.connect(self._on_loaded)
        self._loader.start()

    def _on_loaded(self, users, error):
        if error:
            self.status_lbl.setText(f"⚠ {error}")
            return
        self._users = users
        self.status_lbl.setText(f"Пользователей: {len(users)}")
        self.table.setRowCount(len(users))
        for i, u in enumerate(users):
            def cell(t, center=False):
                item = QTableWidgetItem(str(t or ""))
                if center:
                    item.setTextAlignment(Qt.AlignCenter)
                return item

            self.table.setItem(i, 0, cell(u.get("id"), True))
            self.table.setItem(i, 1, cell(u.get("username")))
            self.table.setItem(i, 2, cell(u.get("full_name")))

            role = u.get("role", "editor")
            role_item = cell("Администратор" if role == "admin" else "Редактор", True)
            role_item.setForeground(
                QColor(C["accent"]) if role == "admin" else QColor(C["text2"])
            )
            self.table.setItem(i, 3, role_item)

            active = u.get("is_active", 1)
            act_item = cell("✓" if active else "✗", True)
            act_item.setForeground(
                QColor(C["green"]) if active else QColor(C["red"])
            )
            self.table.setItem(i, 4, act_item)

            last = str(u.get("last_login") or "никогда")[:16]
            self.table.setItem(i, 5, cell(last))

        self.table.resizeRowsToContents()

    def _current_user(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._users):
            return self._users[row]
        return None

    def _add_user(self):
        self._open_editor(None)

    def _edit_user(self):
        u = self._current_user()
        if u:
            self._open_editor(u)

    def _open_editor(self, user: Optional[dict]):
        is_new = user is None
        dlg = QDialog(self)
        dlg.setWindowTitle("Создать пользователя" if is_new else "Редактировать пользователя")
        dlg.setFixedWidth(460)

        L = QVBoxLayout(dlg)
        L.setContentsMargins(0, 0, 0, 0)

        hdr = QFrame()
        hdr.setStyleSheet(f"background:{C['header']};")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(20, 14, 20, 14)
        ttl = QLabel("👤  " + ("Новый пользователь" if is_new else user.get("username", "")))
        ttl.setStyleSheet("color:#ffffff;font-size:15px;font-weight:700;background:transparent;")
        hl.addWidget(ttl)
        L.addWidget(hdr)

        body = QWidget()
        body.setStyleSheet(f"background:{C['white']};")
        bl = QFormLayout(body)
        bl.setContentsMargins(24, 20, 24, 16)
        bl.setSpacing(12)

        FIELD = (
            f"QLineEdit{{background:{C['white']};border:1.5px solid {C['border']};"
            f"border-radius:7px;padding:7px 12px;color:{C['text']};font-size:13px;}}"
            f"QLineEdit:focus{{border-color:{C['accent']};}}"
        )

        def lbl(t):
            l = QLabel(t)
            l.setStyleSheet(f"color:{C['text2']};font-size:13px;font-weight:600;")
            return l

        login_edit = QLineEdit(user.get("username", "") if user else "")
        login_edit.setPlaceholderText("Логин (латиница, без пробелов)")
        login_edit.setStyleSheet(FIELD)
        if not is_new:
            login_edit.setReadOnly(True)
            login_edit.setStyleSheet(FIELD + f"QLineEdit{{background:{C['bg2']};}}")
        bl.addRow(lbl("Логин *"), login_edit)

        name_edit = QLineEdit(user.get("full_name", "") if user else "")
        name_edit.setPlaceholderText("Имя Фамилия")
        name_edit.setStyleSheet(FIELD)
        bl.addRow(lbl("ФИО"), name_edit)

        pw_edit = QLineEdit()
        pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        pw_edit.setPlaceholderText("Новый пароль" if not is_new else "Пароль")
        pw_edit.setStyleSheet(FIELD)
        bl.addRow(lbl("Пароль" + (" (оставьте пустым, чтобы не менять)" if not is_new else " *")), pw_edit)

        role_combo = QComboBox()
        role_combo.addItem("Редактор", "editor")
        role_combo.addItem("Администратор", "admin")
        if user and user.get("role") == "admin":
            role_combo.setCurrentIndex(1)
        role_combo.setStyleSheet(
            f"QComboBox{{background:{C['white']};border:1.5px solid {C['border']};"
            f"border-radius:7px;padding:6px 12px;color:{C['text']};font-size:13px;}}"
        )
        bl.addRow(lbl("Роль"), role_combo)

        active_cb = QCheckBox("Активен (может входить в систему)")
        active_cb.setChecked(user.get("is_active", 1) == 1 if user else True)
        active_cb.setStyleSheet(f"color:{C['text']};font-size:13px;")
        bl.addRow("", active_cb)

        err_lbl = QLabel("")
        err_lbl.setStyleSheet(f"color:{C['red']};font-size:12px;")
        bl.addRow("", err_lbl)

        L.addWidget(body)

        footer = QFrame()
        footer.setStyleSheet(f"background:{C['bg2']};border-top:1px solid {C['border']};")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(20, 12, 20, 12)
        fl.addStretch()

        btn_cancel = QPushButton("Отмена")
        btn_cancel.setStyleSheet(
            f"QPushButton{{background:{C['bg2']};color:{C['text']};border:1.5px solid {C['border']};"
            f"border-radius:8px;padding:7px 18px;}}"
        )
        btn_cancel.clicked.connect(dlg.reject)

        btn_save = QPushButton("Сохранить")
        btn_save.setDefault(True)
        btn_save.setStyleSheet(
            f"QPushButton{{background:{C['accent']};color:#ffffff;border:none;"
            f"border-radius:8px;padding:7px 20px;font-weight:700;}}"
            f"QPushButton:hover{{background:{C['text2']};}}"
        )

        def _save():
            from sync.client_sync import create_server_user, update_server_user
            username  = login_edit.text().strip()
            full_name = name_edit.text().strip()
            password  = pw_edit.text()
            role      = role_combo.currentData()
            is_active = 1 if active_cb.isChecked() else 0

            if is_new:
                if not username:
                    err_lbl.setText("Введите логин"); return
                if not password:
                    err_lbl.setText("Введите пароль"); return

            # Показываем что идёт запрос
            btn_save.setEnabled(False)
            btn_save.setText("Подключение...")
            err_lbl.setText("⏳ Сервер просыпается, подождите...")
            err_lbl.setStyleSheet(f"color:#e3b341;font-size:12px;")
            from PyQt5.QtWidgets import QApplication
            QApplication.processEvents()

            if is_new:
                result = create_server_user(
                    self._token, username, password, role, full_name
                )
            else:
                kwargs = {"role": role, "is_active": is_active, "full_name": full_name}
                if password:
                    kwargs["password"] = password
                result = update_server_user(self._token, user["id"], **kwargs)

            btn_save.setEnabled(True)
            btn_save.setText("Сохранить")

            if result.get("ok"):
                dlg.accept()
                self._load()
            else:
                err_lbl.setStyleSheet(f"color:{C['red']};font-size:12px;")
                err_lbl.setText(f"Ошибка: {result.get('error', '?')}")

        btn_save.clicked.connect(_save)
        fl.addWidget(btn_cancel)
        fl.addWidget(btn_save)
        L.addWidget(footer)
        dlg.exec()

    def _delete_user(self):
        u = self._current_user()
        if not u:
            return
        reply = QMessageBox.question(
            self, "Удалить пользователя",
            f"Удалить пользователя «{u['username']}»?\nОн больше не сможет войти в систему.",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        from sync.client_sync import delete_server_user
        result = delete_server_user(self._token, u["id"])
        if result.get("ok"):
            self._load()
        else:
            QMessageBox.warning(self, "Ошибка", result.get("error", "?"))

    def reload(self):
        self._load()
