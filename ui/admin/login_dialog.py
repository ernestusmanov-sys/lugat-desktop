from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QFrame, QMessageBox
)
from PyQt5.QtCore import Qt
from database.db_manager import DatabaseManager


class LoginDialog(QDialog):
    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Вход в систему")
        self.setFixedSize(380, 280)
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint)
        self._build()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(40, 32, 40, 32)
        L.setSpacing(16)

        title = QLabel("🔐 Администратор")
        title.setStyleSheet("font-size:20px; font-weight:bold; color:#e6edf3;")
        title.setAlignment(Qt.AlignCenter)
        L.addWidget(title)

        sub = QLabel("Войдите для управления словарём")
        sub.setStyleSheet("color:#8b98a5; font-size:12px;")
        sub.setAlignment(Qt.AlignCenter)
        L.addWidget(sub)
        L.addSpacing(8)

        self.username = QLineEdit()
        self.username.setPlaceholderText("Логин")
        self.username.setText("admin")
        self.username.setMinimumHeight(38)
        L.addWidget(self.username)

        self.password = QLineEdit()
        self.password.setPlaceholderText("Пароль")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setMinimumHeight(38)
        self.password.returnPressed.connect(self._login)
        L.addWidget(self.password)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color:#f47067; font-size:12px;")
        self.error_label.setAlignment(Qt.AlignCenter)
        L.addWidget(self.error_label)

        btn = QPushButton("Войти")
        btn.setMinimumHeight(40)
        btn.setStyleSheet(
            "QPushButton{background:#1f8f82;color:#ffffff;border:none;border-radius:8px;font-size:14px;font-weight:700;}"
            "QPushButton:hover{background:#1f8f82;}"
            "QPushButton:pressed{background:#1a7a6f;}"
        )
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._login)
        L.addWidget(btn)

        hint = QLabel("Логин: admin")
        hint.setStyleSheet("color:#8b98a5; font-size:11px;")
        hint.setAlignment(Qt.AlignCenter)
        L.addWidget(hint)

        self.password.setFocus()

    def _login(self):
        user = self.username.text().strip()
        pw   = self.password.text()

        # 1. Проверяем локально
        role = self.db.verify_user(user, pw)

        # 2. Если не найден локально — проверяем через сервер
        if not role:
            try:
                from sync.client_sync import verify_user_remote
                role = verify_user_remote(user, pw)
                if role:
                    # Сохраняем пользователя локально для офлайн-входа
                    try:
                        existing = self.db.get_users()
                        if not any(u["username"] == user for u in existing):
                            self.db.add_user(user, pw, role)
                    except Exception:
                        pass
            except Exception:
                pass

        if role:
            try:
                from database.session import save_session
                from sync.client_sync import get_admin_token
                server_token = get_admin_token(user, pw) or ""
            except Exception:
                server_token = ""
            try:
                from database.session import save_session
                save_session(user, role, server_token)
            except Exception:
                pass
            try:
                self.db.log_activity(user, role, "login", "Вход в административную панель")
            except Exception:
                pass
            self.accept()
        else:
            self.error_label.setText("Неверный логин или пароль")
            self.password.clear()
            self.password.setFocus()
