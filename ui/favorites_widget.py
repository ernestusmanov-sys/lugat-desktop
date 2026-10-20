from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QFrame
)
from PyQt5.QtCore import Qt, pyqtSignal
from database.db_manager import DatabaseManager

P = {
    "white": "#1d232a", "bg": "#15191e", "bg2": "#222932",
    "border": "#2d3640", "accent": "#2bb3a3", "accent_bg": "#16352f",
    "text": "#e6edf3", "text2": "#c3cdd6", "text3": "#8b98a5",
    "header_bg": "#10141a", "header_txt": "#5fd0c2",
}

class FavoritesWidget(QWidget):
    word_selected = pyqtSignal(int)

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._build()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Заголовок
        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame{{background:{P['white']};"
            f"border-bottom:2px solid {P['border']};}}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(24, 18, 24, 18)
        hl.setSpacing(10)
        ico = QLabel("★")
        ico.setStyleSheet(f"color:{P['accent']};font-size:22px;background:transparent;")
        ttl = QLabel("Избранное")
        ttl.setStyleSheet(
            f"color:{P['text']};font-size:20px;font-weight:700;background:transparent;"
        )
        hint = QLabel("Двойной клик — открыть слово")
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
                padding:13px 24px;
                border-bottom:1px solid {P['bg2']};
                color:{P['text']};background:{P['white']};
            }}
            QListWidget::item:selected {{
                background:{P['accent_bg']};
                border-left:3px solid {P['accent']};
            }}
            QListWidget::item:hover {{background:#15191e;}}
        """)
        self.lst.itemDoubleClicked.connect(
            lambda i: self.word_selected.emit(i.data(Qt.UserRole))
            if i.data(Qt.UserRole) else None
        )
        L.addWidget(self.lst, 1)

        self.empty = QLabel("Нет избранных слов\n\nНажмите ★ на карточке слова")
        self.empty.setStyleSheet(
            f"color:{P['text3']};font-size:16px;background:{P['bg']};"
        )
        self.empty.setAlignment(Qt.AlignCenter)
        L.addWidget(self.empty)

    def reload(self):
        self.lst.clear()
        words = self.db.get_favorites()
        self.empty.setVisible(not words)
        self.lst.setVisible(bool(words))
        for w in words:
            item = QListWidgetItem(f"★  {w.crimean_tatar}\n    {w.russian[:65]}")
            item.setData(Qt.UserRole, w.id)
            self.lst.addItem(item)
