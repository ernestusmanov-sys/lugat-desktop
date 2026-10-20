"""Объединённая вкладка: локальные пользователи + пользователи сервера + активность."""
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QTabWidget
from database.db_manager import DatabaseManager
from ui.admin.users_tab import UsersTab
from ui.admin.server_users_tab import ServerUsersTab
from ui.admin.activity_tab import ActivityTab


class UsersActivityTab(QWidget):
    def __init__(self, db: DatabaseManager, admin_token: str = "", parent=None):
        super().__init__(parent)
        self.db = db

        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        self._tabs = QTabWidget()
        self._tabs.setDocumentMode(True)
        self._tabs.setStyleSheet("""
            QTabWidget::pane { border: none; background: #1d232a; }
            QTabBar::tab {
                background: #2a323c; color: #8b98a5;
                padding: 8px 20px; border: none;
                border-right: 1px solid #2d3640;
                font-size: 12px; font-weight: 600;
            }
            QTabBar::tab:selected {
                background: #1d232a; color: #e6edf3;
                border-bottom: 2px solid #2bb3a3;
            }
            QTabBar::tab:hover:!selected { background: #2d3640; }
        """)

        self.local_users = UsersTab(db)
        self.server_users = ServerUsersTab()
        self.activity = ActivityTab(db)

        self._tabs.addTab(self.local_users,   "  👥  Локальные пользователи  ")
        self._tabs.addTab(self.server_users,  "  🌐  Пользователи сервера  ")
        self._tabs.addTab(self.activity,      "  👁  Активность  ")

        self._tabs.currentChanged.connect(self._on_tab)
        L.addWidget(self._tabs)

    def _on_tab(self, idx: int):
        widget = self._tabs.widget(idx)
        if widget is self.activity:
            self.activity.reload()
        elif widget is self.server_users:
            try:
                self.server_users.refresh()
            except Exception:
                pass

    def reload(self):
        self.activity.reload()
