from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTableWidget, QTableWidgetItem, QPushButton,
    QFrame, QHeaderView, QLineEdit, QComboBox
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor
from database.db_manager import DatabaseManager

ACTION_LABELS = {
    "login":       ("Вход",          "#56d364", "#17301f"),
    "logout":      ("Выход",         "#e3b341", "#2e2612"),
    "edit_word":   ("Изменение",     "#79b8ff", "#172a40"),
    "add_word":    ("Добавление",    "#56d364", "#17301f"),
    "delete_word": ("Удаление",      "#ff938a", "#3a1f22"),
    "import":      ("Импорт",        "#bc8cff", "#2a2140"),
    "moderate":    ("Модерация",     "#2bb3a3", "#172a40"),
    "rollback":    ("Откат",         "#e3b341", "#16352f"),
}

ROLE_COLORS = {
    "admin":  ("#bc8cff", "#2a2140"),
    "editor": ("#2bb3a3", "#172a40"),
}


class ActivityTab(QWidget):
    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._records: list = []
        self._build()
        self.reload()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # ── Панель фильтров ──────────────────────────────────────────────────
        bar = QFrame()
        bar.setStyleSheet("background:#15191e; border-bottom:1px solid #2d3640;")
        bar_l = QHBoxLayout(bar)
        bar_l.setContentsMargins(16, 10, 16, 10)
        bar_l.setSpacing(10)

        bar_l.addWidget(QLabel("Поиск:"))
        self.search_inp = QLineEdit()
        self.search_inp.setPlaceholderText("Пользователь или действие...")
        self.search_inp.setFixedWidth(220)
        self.search_inp.setMinimumHeight(30)
        self.search_inp.textChanged.connect(self._apply_filter)
        bar_l.addWidget(self.search_inp)

        bar_l.addWidget(QLabel("Действие:"))
        self.action_combo = QComboBox()
        self.action_combo.setFixedWidth(140)
        self.action_combo.addItem("Все", "")
        for key, (label, _, _) in ACTION_LABELS.items():
            self.action_combo.addItem(label, key)
        self.action_combo.currentIndexChanged.connect(self._apply_filter)
        bar_l.addWidget(self.action_combo)

        bar_l.addStretch()

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color:#8b98a5; font-size:12px;")
        bar_l.addWidget(self.status_lbl)

        btn_refresh = QPushButton("↻ Обновить")
        btn_refresh.setFixedHeight(30)
        btn_refresh.setStyleSheet(
            "QPushButton{background:#1f8f82;color:#ffffff;border:none;"
            "border-radius:6px;padding:0 14px;font-size:12px;font-weight:600;}"
            "QPushButton:hover{background:#1f8f82;}"
        )
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.clicked.connect(self.reload)
        bar_l.addWidget(btn_refresh)

        L.addWidget(bar)

        # ── Таблица ──────────────────────────────────────────────────────────
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "Дата / Время", "Пользователь", "Роль", "Действие", "Подробности"
        ])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setAlternatingRowColors(True)
        # Компактные строки (владелец 2026-10-20): одна строка текста, длинное — многоточием, целиком — в подсказке.
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        for i, w in enumerate([150, 130, 90, 120]):
            self.table.setColumnWidth(i, w)

        self.table.setStyleSheet("""
            QTableWidget{background:#1d232a;border:none;
                alternate-background-color:#20272f;
                selection-background-color:#16352f;selection-color:#e6edf3;}
            QTableWidget::item{padding:4px 10px;border-bottom:1px solid #222932;color:#e6edf3;}
            QTableWidget::item:selected{background:#16352f;color:#e6edf3;}
            QHeaderView::section{background:#2a323c;color:#8b98a5;font-size:11px;
                font-weight:700;padding:8px 12px;border:none;border-bottom:2px solid #2d3640;}
        """)
        L.addWidget(self.table)

    def reload(self):
        self._records = self.db.get_activity_log(limit=1000)
        self._apply_filter()

    def _apply_filter(self):
        text = self.search_inp.text().strip().lower()
        action_filter = self.action_combo.currentData()

        filtered = []
        for r in self._records:
            if action_filter and r.get("action") != action_filter:
                continue
            if text:
                haystack = (
                    r.get("username", "") + " " +
                    r.get("action", "") + " " +
                    r.get("details", "")
                ).lower()
                if text not in haystack:
                    continue
            filtered.append(r)

        self._fill_table(filtered)
        self.status_lbl.setText(f"Записей: {len(filtered)}")

    def _fill_table(self, records: list):
        self.table.setRowCount(len(records))

        for row, r in enumerate(records):
            # Дата
            dt = r.get("created_at", "")[:16].replace("T", " ")
            dt_item = QTableWidgetItem(dt)
            dt_item.setForeground(QColor("#8b98a5"))
            dt_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 0, dt_item)

            # Пользователь
            user_item = QTableWidgetItem(r.get("username", ""))
            user_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, user_item)

            # Роль
            role = r.get("role", "")
            role_item = QTableWidgetItem(role.capitalize())
            role_item.setTextAlignment(Qt.AlignCenter)
            fg, bg = ROLE_COLORS.get(role, ("#e6edf3", "#15191e"))
            role_item.setForeground(QColor(fg))
            role_item.setBackground(QColor(bg))
            self.table.setItem(row, 2, role_item)

            # Действие
            action = r.get("action", "")
            label, fg, bg = ACTION_LABELS.get(action, (action, "#e6edf3", "#15191e"))
            act_item = QTableWidgetItem(label)
            act_item.setTextAlignment(Qt.AlignCenter)
            act_item.setForeground(QColor(fg))
            act_item.setBackground(QColor(bg))
            self.table.setItem(row, 3, act_item)

            # Подробности
            details = r.get("details", "") or ""
            details_item = QTableWidgetItem(" ".join(details.split()))
            if len(details) > 60:
                details_item.setToolTip(details)
            details_item.setForeground(QColor("#c3cdd6"))
            self.table.setItem(row, 4, details_item)

