from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QPushButton, QLabel, QFrame,
    QDialog, QFormLayout, QLineEdit, QComboBox,
    QMessageBox, QAbstractItemView, QHeaderView
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from database.db_manager import DatabaseManager


class AddUserDialog(QDialog):
    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Добавить пользователя")
        self.setFixedSize(360, 260)
        self._build()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(24, 20, 24, 20)
        L.setSpacing(14)

        title = QLabel("Новый пользователь")
        title.setStyleSheet("font-size:16px; font-weight:bold; color:#e6edf3;")
        L.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        self.username = QLineEdit()
        self.username.setPlaceholderText("Логин")
        self.username.setMinimumHeight(34)

        self.password = QLineEdit()
        self.password.setPlaceholderText("Пароль")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setMinimumHeight(34)

        self.role_combo = QComboBox()
        self.role_combo.setMinimumHeight(34)
        self.role_combo.addItem("Редактор", "editor")
        self.role_combo.addItem("Администратор", "admin")

        form.addRow("Логин:", self.username)
        form.addRow("Пароль:", self.password)
        form.addRow("Роль:", self.role_combo)
        L.addLayout(form)

        self.error = QLabel("")
        self.error.setStyleSheet("color:#f47067; font-size:12px;")
        L.addWidget(self.error)
        L.addStretch()

        btns = QHBoxLayout()
        btn_cancel = QPushButton("Отмена")
        btn_cancel.setStyleSheet(
            "QPushButton { background:#2a323c; border:1px solid #3a4550; border-radius:7px; padding:6px 16px; }"
        )
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("Создать")
        btn_ok.setStyleSheet(
            "QPushButton { background:#1f8f82; color:#ffffff; border:none; border-radius:7px; padding:6px 18px; font-weight:bold; }"
            "QPushButton:hover { background:#1f8f82; }"
        )
        btn_ok.clicked.connect(self._create)
        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        L.addLayout(btns)

    def _create(self):
        user = self.username.text().strip()
        pw = self.password.text()
        role = self.role_combo.currentData()
        if not user or not pw:
            self.error.setText("Заполните все поля")
            return
        ok = self.db.add_user(user, pw, role)
        if ok:
            self.accept()
        else:
            self.error.setText("Пользователь с таким логином уже существует")


class UsersTab(QWidget):
    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._build()
        self._load()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Toolbar
        toolbar = QFrame()
        toolbar.setStyleSheet("background:#1d232a; border-bottom:1px solid #2d3640;")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(16, 12, 16, 12)

        title = QLabel("👥 Управление пользователями")
        title.setStyleSheet("font-size:15px; font-weight:bold; color:#e6edf3;")
        tb.addWidget(title)
        tb.addStretch()

        btn_add = QPushButton("+ Добавить пользователя")
        btn_add.setMinimumHeight(34)
        btn_add.setStyleSheet(
            "QPushButton { background:#1f8f82; color:#ffffff; border:none; border-radius:7px; padding:0 16px; font-weight:bold; }"
            "QPushButton:hover { background:#1f8f82; }"
        )
        btn_add.clicked.connect(self._add_user)
        tb.addWidget(btn_add)

        self.btn_chpw = QPushButton("🔑 Сменить пароль")
        self.btn_chpw.setMinimumHeight(34)
        self.btn_chpw.setEnabled(False)
        self.btn_chpw.setStyleSheet(
            "QPushButton { background:#2e2612; color:#e3b341; border:none; border-radius:7px; padding:0 14px; font-weight:bold; }"
            "QPushButton:hover { background:#6b5418; }"
            "QPushButton:disabled { background:#2a323c; color:#8b98a5; }"
        )
        self.btn_chpw.clicked.connect(self._change_password)
        tb.addWidget(self.btn_chpw)

        self.btn_delete = QPushButton("🗑 Удалить")
        self.btn_delete.setMinimumHeight(34)
        self.btn_delete.setEnabled(False)
        self.btn_delete.setStyleSheet(
            "QPushButton { background:#3a1f22; color:#f47067; border:none; border-radius:7px; padding:0 14px; }"
            "QPushButton:hover { background:#7a3530; }"
            "QPushButton:disabled { background:#2a323c; color:#8b98a5; }"
        )
        self.btn_delete.clicked.connect(self._delete_user)
        tb.addWidget(self.btn_delete)
        L.addWidget(toolbar)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["ID", "Логин", "Роль", "Создан"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setStyleSheet("""
            QTableWidget { background:#1d232a; border:none; alternate-background-color:#20272f; }
            QTableWidget::item { padding:8px 12px; border-bottom:1px solid #15191e; }
            QHeaderView::section {
                background:#2a323c; color:#8b98a5; font-size:11px; font-weight:bold;
                padding:8px 12px; border:none; border-bottom:2px solid #2d3640;
            }
        """)
        self.table.setColumnWidth(0, 60)
        self.table.setColumnWidth(1, 200)
        self.table.setColumnWidth(2, 140)
        self.table.itemSelectionChanged.connect(self._on_sel)
        L.addWidget(self.table, 1)

        note = QLabel(
            "  ℹ️  Пользователь 'admin' не может быть удалён. "
            "Редакторы могут добавлять и редактировать слова, но не управлять пользователями."
        )
        note.setStyleSheet(
            "background:#15191e; color:#c3cdd6; font-size:11px; padding:10px 16px; "
            "border-top:1px solid #2d3640;"
        )
        note.setWordWrap(True)
        L.addWidget(note)

    def _load(self):
        users = self.db.get_users()
        self.table.setRowCount(len(users))
        for row, u in enumerate(users):
            self.table.setItem(row, 0, QTableWidgetItem(str(u["id"])))
            self.table.setItem(row, 1, QTableWidgetItem(u["username"]))
            role_lbl = "Администратор" if u["role"] == "admin" else "Редактор"
            role_item = QTableWidgetItem(role_lbl)
            if u["role"] == "admin":
                role_item.setForeground(QColor("#2bb3a3"))
            self.table.setItem(row, 2, role_item)
            self.table.setItem(row, 3, QTableWidgetItem(u["created_at"][:10]))

    def _on_sel(self):
        row = self.table.currentRow()
        if row >= 0:
            item = self.table.item(row, 1)
            is_admin = item is not None and item.text() == "admin"
            self.btn_chpw.setEnabled(True)
            self.btn_delete.setEnabled(not is_admin)
        else:
            self.btn_chpw.setEnabled(False)
            self.btn_delete.setEnabled(False)

    def _add_user(self):
        dlg = AddUserDialog(self.db, self)
        if dlg.exec():
            self._load()

    def _change_password(self):
        row = self.table.currentRow()
        if row < 0:
            return
        uid   = int(self.table.item(row, 0).text())
        uname = self.table.item(row, 1).text()

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Сменить пароль — {uname}")
        dlg.setFixedSize(360, 220)
        L = QVBoxLayout(dlg)
        L.setContentsMargins(24, 20, 24, 20)
        L.setSpacing(12)

        title = QLabel(f"Новый пароль для «{uname}»")
        title.setStyleSheet("font-size:14px; font-weight:bold; color:#79b8ff;")
        L.addWidget(title)

        FIELD = ("QLineEdit { background:#1d232a; border:1px solid #2f5a8a; "
                 "border-radius:6px; padding:6px 10px; color:#79b8ff; }"
                 "QLineEdit:focus { border-color:#2bb3a3; }")

        pw1 = QLineEdit()
        pw1.setPlaceholderText("Новый пароль")
        pw1.setEchoMode(QLineEdit.EchoMode.Password)
        pw1.setMinimumHeight(36)
        pw1.setStyleSheet(FIELD)

        pw2 = QLineEdit()
        pw2.setPlaceholderText("Повторите пароль")
        pw2.setEchoMode(QLineEdit.EchoMode.Password)
        pw2.setMinimumHeight(36)
        pw2.setStyleSheet(FIELD)

        err = QLabel("")
        err.setStyleSheet("color:#f47067; font-size:12px;")

        L.addWidget(pw1)
        L.addWidget(pw2)
        L.addWidget(err)
        L.addStretch()

        btns = QHBoxLayout()
        btn_cancel = QPushButton("Отмена")
        btn_cancel.setStyleSheet(
            "QPushButton { background:#172a40; color:#2bb3a3; border:1px solid #2f5a8a; "
            "border-radius:7px; padding:6px 16px; }"
        )
        btn_cancel.clicked.connect(dlg.reject)

        btn_ok = QPushButton("Сохранить")
        btn_ok.setStyleSheet(
            "QPushButton { background:#2bb3a3; color:#ffffff; border:none; "
            "border-radius:7px; padding:6px 18px; font-weight:bold; }"
            "QPushButton:hover { background:#2bb3a3; }"
        )

        def do_change():
            p1 = pw1.text()
            p2 = pw2.text()
            if not p1:
                err.setText("Введите пароль")
                pw1.setFocus()
                return
            if len(p1) < 4:
                err.setText("Пароль должен быть не менее 4 символов")
                return
            if p1 != p2:
                err.setText("Пароли не совпадают")
                pw2.setFocus()
                return
            self.db.change_password(uid, p1)
            QMessageBox.information(
                self, "Готово",
                f"Пароль пользователя «{uname}» успешно изменён."
            )
            dlg.accept()

        btn_ok.clicked.connect(do_change)
        pw2.returnPressed.connect(do_change)

        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        L.addLayout(btns)
        dlg.exec()

    def _delete_user(self):
        row = self.table.currentRow()
        if row < 0:
            return
        uid = int(self.table.item(row, 0).text())
        uname = self.table.item(row, 1).text()
        reply = QMessageBox.question(
            self, "Удаление",
            f"Удалить пользователя '{uname}'?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.db.delete_user(uid)
            self._load()
