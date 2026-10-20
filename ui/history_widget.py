from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget,
    QListWidgetItem, QLabel, QFrame, QPushButton
)
from PyQt5.QtCore import Qt, pyqtSignal
from database.db_manager import DatabaseManager

P = {
    "white": "#1d232a", "bg": "#15191e", "bg2": "#222932",
    "border": "#2d3640", "accent": "#2bb3a3", "accent_bg": "#16352f",
    "text": "#e6edf3", "text2": "#c3cdd6", "text3": "#8b98a5",
}

class HistoryWidget(QWidget):
    search_requested = pyqtSignal(str, str)

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._build()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame{{background:{P['white']};"
            f"border-bottom:2px solid {P['border']};}}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(24, 18, 24, 18)
        ico = QLabel("◷")
        ico.setStyleSheet(f"color:{P['accent']};font-size:22px;background:transparent;")
        ttl = QLabel("История поиска")
        ttl.setStyleSheet(
            f"color:{P['text']};font-size:20px;font-weight:700;background:transparent;"
        )
        hint = QLabel("Двойной клик — повторить поиск")
        hint.setStyleSheet(f"color:{P['text3']};font-size:12px;background:transparent;")
        hl.addWidget(ico)
        hl.addWidget(ttl)
        hl.addStretch()
        hl.addWidget(hint)
        L.addWidget(hdr)

        self.lst = QListWidget()
        self.lst.setStyleSheet(f"""
            QListWidget {{background:{P['white']};border:none;outline:none;}}
            QListWidget::item {{
                padding:12px 24px;
                border-bottom:1px solid {P['bg2']};
                color:{P['text']};background:{P['white']};
            }}
            QListWidget::item:hover {{background:#15191e;cursor:pointer;}}
            QListWidget::item:selected {{background:{P['accent_bg']};}}
        """)
        self.lst.itemDoubleClicked.connect(self._on_item)
        L.addWidget(self.lst, 1)

    def reload(self):
        self.lst.clear()
        items = self.db.get_history(60)
        dm = {"ct_ru": "КТ → РУ", "ru_ct": "РУ → КТ", "both": "Оба"}
        for h in items:
            d = dm.get(h["direction"], h["direction"])
            item = QListWidgetItem(f"🔍  {h['query']}     [{d}]")
            item.setData(Qt.UserRole, (h["query"], h["direction"]))
            self.lst.addItem(item)

    def _on_item(self, item):
        data = item.data(Qt.UserRole)
        if data:
            self.search_requested.emit(data[0], data[1])
