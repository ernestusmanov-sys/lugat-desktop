"""Административная панель."""
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QStatusBar, QLabel, QPushButton, QFrame
)
from PyQt5.QtCore import pyqtSignal, Qt
from database.db_manager import DatabaseManager
from ui.admin.words_tab import WordsTab
from ui.admin.import_tab import ImportTab
from ui.admin.log_tab import LogTab
from ui.admin.users_activity_tab import UsersActivityTab

C = {
    "header":   "#10141a",
    "tabs_bg":  "#15191e",
    "white":    "#1d232a",
    "border":   "#2d3640",
    "accent":   "#2bb3a3",
    "text":     "#e6edf3",
    "text2":    "#8b98a5",
    "tab_sel":  "#1d232a",
    "tab_bg":   "#15191e",
}


class AdminWindow(QMainWindow):
    words_changed = pyqtSignal()

    def __init__(self, db: DatabaseManager, parent=None, role: str = "admin",
                 admin_token: str = ""):
        super().__init__(parent)
        self.db = db
        self.role = role
        self._token = admin_token
        self.setWindowTitle("Административная панель — Canlı Lugat")
        self.resize(1150, 750)
        self._build()

    def _build(self):
        central = QWidget()
        central.setStyleSheet(f"background:{C['tabs_bg']};")
        self.setCentralWidget(central)
        L = QVBoxLayout(central)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # ── Шапка ─────────────────────────────────────────────────────────
        hdr = QWidget()
        hdr.setStyleSheet(f"background:{C['header']};")
        hdr.setFixedHeight(64)
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(24, 0, 24, 0)

        icon_lbl = QLabel("⚙")
        icon_lbl.setStyleSheet(
            "color:#2bb3a3;font-size:20px;background:transparent;"
        )
        title_lbl = QLabel("Административная панель")
        title_lbl.setStyleSheet(
            "color:#e6edf3;font-size:16px;font-weight:700;background:transparent;"
        )
        sub_lbl = QLabel("Управление словарём")
        sub_lbl.setStyleSheet(
            "color:#c3cdd6;font-size:12px;background:transparent;"
        )

        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(title_lbl)
        col.addWidget(sub_lbl)

        from PyQt5.QtWidgets import QPushButton as _PB
        btn_logout = _PB("🔓  Выйти")
        btn_logout.setFixedSize(90, 32)
        btn_logout.setCursor(Qt.PointingHandCursor)
        btn_logout.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.1);color:#ffffff;"
            "border:1.5px solid rgba(255,255,255,0.25);border-radius:8px;"
            "font-size:12px;font-weight:600;}"
            "QPushButton:hover{background:rgba(220,38,38,0.7);border-color:#f47067;}"
        )
        btn_logout.clicked.connect(self._logout)

        hl.addWidget(icon_lbl)
        hl.addSpacing(10)
        hl.addLayout(col)
        hl.addStretch()
        hl.addWidget(btn_logout)
        L.addWidget(hdr)

        # ── Вкладки ───────────────────────────────────────────────────────
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(f"""
            QTabWidget::pane {{
                border: none;
                background: {C['white']};
            }}
            QTabBar {{
                background: {C['tab_bg']};
            }}
            QTabBar::tab {{
                background: {C['tab_bg']};
                color: {C['text2']};
                padding: 12px 22px;
                border: none;
                border-bottom: 3px solid transparent;
                font-size: 13px;
                font-weight: 500;
                min-width: 120px;
            }}
            QTabBar::tab:selected {{
                background: {C['white']};
                color: {C['accent']};
                border-bottom: 3px solid {C['accent']};
                font-weight: 700;
            }}
            QTabBar::tab:hover:!selected {{
                background: {C['white']};
                color: {C['text']};
            }}
        """)

        self.words_tab = WordsTab(self.db)
        self.words_tab.words_changed.connect(self.words_changed.emit)

        self.import_tab = ImportTab(self.db)
        self.import_tab.import_done.connect(self._on_import_done)

        self.log_tab = LogTab(self.db)
        self.log_tab.words_changed.connect(self.words_changed.emit)
        self.log_tab.words_changed.connect(self.words_tab.reload)

        from ui.admin.moderation_tab import ModerationTab
        self.moderation_tab = ModerationTab()
        self.moderation_tab.words_changed.connect(self.words_changed.emit)

        # Объединённая вкладка: пользователи + сервер + активность
        self.users_activity_tab = UsersActivityTab(self.db, admin_token=self._token)

        self.tabs.addTab(self.words_tab,          "  📝  Слова  ")
        self.tabs.addTab(self.import_tab,         "  📥  Импорт  ")
        self.tabs.addTab(self.moderation_tab,     "  🌐  Модерация  ")
        self.tabs.addTab(self.log_tab,            "  📋  Журнал  ")
        self.tabs.addTab(self.users_activity_tab, "  👥  Пользователи  ")

        # Фразеологизмы и словосочетания
        from ui.admin.extra_import_tab import ExtraImportTab

        self.phraseology_tab = ExtraImportTab(
            self.db, "phraseology", "Фразеологизмы", admin_token=self._token
        )
        self.phraseology_tab.data_changed.connect(self.words_changed.emit)
        self.tabs.addTab(self.phraseology_tab, "  ❝  Фразеологизмы  ")

        # Сверка с Qırım Tilim: статьи печатных редакций, которых нет в словаре
        from ui.admin.qirim_sync_tab import QirimSyncTab
        self.qirim_sync_tab = QirimSyncTab(self.db)
        self.qirim_sync_tab.import_done.connect(self._on_import_done)

        self.collocations_tab = ExtraImportTab(
            self.db, "collocations", "Устойчивые словосочетания", admin_token=self._token
        )
        self.collocations_tab.data_changed.connect(self.words_changed.emit)
        self.tabs.addTab(self.collocations_tab, "  ⊞  Словосочетания  ")
        self.tabs.addTab(self.qirim_sync_tab, "  ⇄  Сверка с Qırım Tilim  ")

        # Проверка всей базы: дубли и нелогичные элементы (database/audit.py)
        from ui.admin.audit_tab import AuditTab
        self.audit_tab = AuditTab(self.db)
        self.audit_tab.words_changed.connect(self.words_changed.emit)
        self.tabs.addTab(self.audit_tab, "  ✔  Проверка базы  ")

        # Уведомления (только для admin)
        from ui.admin.notifications_tab import NotificationsTab
        self.notifications_tab = NotificationsTab(admin_token=self._token)
        self.tabs.addTab(self.notifications_tab, "  📣  Уведомления  ")

        # Чат поддержки
        from ui.admin.chat_tab import ChatAdminTab
        try:
            from database.session import load_session
            s = load_session()
            admin_name = s.get("username", "Редакторы").capitalize() if s else "Редакторы"
        except Exception:
            admin_name = "Редакторы"
        self.chat_tab = ChatAdminTab(admin_token=self._token, admin_name=admin_name)
        self.tabs.addTab(self.chat_tab, "  💬  Чат  ")

        # Для редакторов скрываем вкладки только для admin
        if self.role != "admin":
            for tab in [self.log_tab, self.users_activity_tab, self.notifications_tab]:
                idx = self.tabs.indexOf(tab)
                if idx >= 0:
                    self.tabs.setTabVisible(idx, False)
            try:
                self.moderation_tab.btn_publish.setVisible(False)
            except Exception:
                pass

        self.tabs.currentChanged.connect(self._on_tab_changed)
        # Для редакторов чат доступен тоже
        L.addWidget(self.tabs)

        # Статус-бар
        self.status = QStatusBar()
        self.status.setStyleSheet(
            f"background:{C['white']};color:{C['text2']};"
            f"font-size:12px;border-top:1px solid {C['border']};"
        )
        self.setStatusBar(self.status)
        self.status.showMessage("Готово")

    def _on_tab_changed(self, idx: int):
        w = self.tabs.widget(idx)
        if w is self.users_activity_tab:
            self.users_activity_tab.reload()
        elif w is self.chat_tab:
            self.chat_tab.reload()

    def _logout(self):
        """Выход — сброс сессии и закрытие окна."""
        try:
            from database.session import load_session, clear_session
            s = load_session()
            if s:
                self.db.log_activity(s["username"], s["role"], "logout", "Выход из системы")
            clear_session()
        except Exception:
            pass
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.information(
            self, "Выход выполнен",
            "Сессия завершена. При следующем входе потребуется пароль."
        )
        self.close()

    def _on_import_done(self, added, updated, failed):
        self.words_changed.emit()
        self.words_tab.reload()
        self.log_tab.reload()
        self.users_activity_tab.reload()
        self.status.showMessage(
            f"Импорт завершён: добавлено {added}, обновлено {updated}, ошибок {failed}"
        )
