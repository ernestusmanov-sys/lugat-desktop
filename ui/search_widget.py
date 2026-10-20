"""Виджет поиска с ленивой загрузкой."""
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QComboBox, QLabel, QFrame
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QThread
from PyQt5.QtGui import QColor, QFont

from database.db_manager import DatabaseManager
from models.word import PARTS_OF_SPEECH, SEARCH_DIRECTIONS

PAGE = 200   # слов за раз

P = {
    "white":      "#1d232a",
    "bg":         "#15191e",
    "bg2":        "#222932",
    "border":     "#2d3640",
    "accent":     "#2bb3a3",
    "accent_bg":  "#16352f",
    "text":       "#e6edf3",
    "text2":      "#c3cdd6",
    "text3":      "#8b98a5",
    "sel":        "#16352f",
    "hover":      "#15191e",
    "divider_bg": "#15191e",
    "divider_fg": "#2bb3a3",
}

COMBO_STYLE = (
    "QComboBox {background:#1d232a;border:2px solid #3a4550;"
    "border-radius:9px;padding:6px 14px;color:#e6edf3;"
    "font-size:13px;font-weight:600;min-height:36px;}"
    "QComboBox:focus{border-color:#2bb3a3;}"
    "QComboBox:hover{border-color:#2bb3a3;background:#15191e;}"
    "QComboBox::drop-down{border:none;width:22px;}"
    "QComboBox QAbstractItemView{background:#1d232a;"
    "border:2px solid #3a4550;border-radius:8px;padding:4px;"
    "selection-background-color:#16352f;color:#e6edf3;}"
)


class _Worker(QThread):
    done = pyqtSignal(list, int)

    def __init__(self, db, query, direction, pos, offset, limit):
        super().__init__()
        self.db = db
        self.query = query
        self.direction = direction
        self.pos = pos
        self.offset = offset
        self.limit = limit

    def run(self):
        if self.query:
            try:
                words, total = self.db.search(
                    self.query, self.direction, self.pos,
                    self.limit, self.offset
                )
            except Exception:
                words, total = [], 0
        else:
            d = self.direction if self.direction != "both" else "ct_ru"
            words, total = self.db.get_all(
                self.pos, self.limit, self.offset, direction=d
            )
        self.done.emit(words, total)


class SearchWidget(QWidget):
    word_selected  = pyqtSignal(int)
    status_message = pyqtSignal(str)

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._words   = []
        self._total   = 0
        self._loading = False
        self._worker  = None
        self._timer   = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(280)
        self._timer.timeout.connect(self._search)
        self._build()
        self._search()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # ── Поисковая строка ──────────────────────────────────────────────
        bar = QFrame()
        bar.setStyleSheet(
            f"QFrame{{background:{P['white']};"
            f"border-bottom:1px solid {P['border']};}}"
        )
        bl = QVBoxLayout(bar)
        bl.setContentsMargins(14, 14, 14, 12)
        bl.setSpacing(10)

        self.inp = QLineEdit()
        self.inp.setPlaceholderText("🔍  Поиск слова...")
        self.inp.setMinimumHeight(42)
        self.inp.setStyleSheet(
            f"QLineEdit{{background:{P['bg']};border:2px solid {P['border']};"
            f"border-radius:10px;padding:8px 14px;font-size:15px;color:{P['text']};}}"
            f"QLineEdit:focus{{border-color:{P['accent']};background:{P['white']};}}"
            f"QLineEdit:hover{{border-color:#3a4550;}}"
        )
        self.inp.textChanged.connect(self._on_text)
        bl.addWidget(self.inp)

        # Фильтры — две колонки, полная ширина
        fr = QHBoxLayout()
        fr.setSpacing(10)

        def labeled_combo(label_txt, combo):
            col = QVBoxLayout()
            col.setSpacing(4)
            col.setContentsMargins(0, 0, 0, 0)
            lbl = QLabel(label_txt)
            lbl.setStyleSheet(
                f"color:{P['text3']};font-size:10px;font-weight:700;"
                f"letter-spacing:0.8px;background:transparent;"
            )
            col.addWidget(lbl)
            col.addWidget(combo)
            return col

        self.dir_combo = QComboBox()
        for k, v in SEARCH_DIRECTIONS.items():
            self.dir_combo.addItem(v, k)
        self.dir_combo.setMinimumHeight(36)
        self.dir_combo.setStyleSheet(COMBO_STYLE)
        self.dir_combo.currentIndexChanged.connect(self._on_filter)

        self.pos_combo = QComboBox()
        self.pos_combo.addItem("Все части речи", "")
        for pos in PARTS_OF_SPEECH[1:]:
            self.pos_combo.addItem(pos.capitalize(), pos)
        self.pos_combo.setMinimumHeight(36)
        self.pos_combo.setStyleSheet(COMBO_STYLE)
        self.pos_combo.currentIndexChanged.connect(self._on_filter)

        fr.addLayout(labeled_combo("НАПРАВЛЕНИЕ", self.dir_combo), 1)
        fr.addLayout(labeled_combo("ЧАСТЬ РЕЧИ", self.pos_combo), 1)
        bl.addLayout(fr)
        L.addWidget(bar)

        # ── Счётчик ───────────────────────────────────────────────────────
        self.count_lbl = QLabel("Загрузка...")
        self.count_lbl.setStyleSheet(
            f"color:{P['text3']};font-size:11px;font-weight:600;"
            f"padding:5px 14px;background:{P['bg2']};"
            f"border-bottom:1px solid {P['border']};"
        )
        L.addWidget(self.count_lbl)

        # ── Список ────────────────────────────────────────────────────────
        self.lst = QListWidget()
        self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lst.setStyleSheet(
            f"QListWidget{{background:{P['white']};border:none;"
            f"border-right:1px solid {P['border']};outline:none;}}"
            f"QListWidget::item{{padding:11px 16px;"
            f"border-bottom:1px solid #15191e;"
            f"color:{P['text']};background:{P['white']};}}"
            f"QListWidget::item:selected{{background:{P['sel']};"
            f"color:{P['text']};border-left:3px solid {P['accent']};}}"
            f"QListWidget::item:hover{{background:{P['hover']};}}"
        )
        self.lst.currentItemChanged.connect(self._on_select)
        self.lst.verticalScrollBar().valueChanged.connect(self._on_scroll)
        L.addWidget(self.lst, 1)

    # ── Логика ────────────────────────────────────────────────────────────

    def _on_text(self):
        self._timer.start()

    def _on_filter(self):
        self._search()

    def _search(self):
        """Новый поиск — сброс и загрузка первой страницы."""
        self._words   = []
        self._total   = 0
        self._loading = False
        self.lst.clear()
        self.count_lbl.setText("Загрузка...")

        if self._worker and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(200)

        self._loading = True
        query = self.inp.text().strip()
        direction = self.dir_combo.currentData()
        pos = self.pos_combo.currentData()

        self._worker = _Worker(self.db, query, direction, pos, 0, PAGE)
        self._worker.done.connect(self._on_page1)
        self._worker.start()

        if query:
            self.db.add_to_history(query, direction)

    def _on_page1(self, words, total):
        self._loading = False
        self._total   = total
        self._words   = list(words)
        self.lst.clear()
        no_query = not self.inp.text().strip()
        self._append(words, dividers=no_query)
        self._update_count()

    def _load_more(self):
        if self._loading or len(self._words) >= self._total:
            return
        self._loading = True
        query = self.inp.text().strip()
        direction = self.dir_combo.currentData()
        pos = self.pos_combo.currentData()

        w = _Worker(self.db, query, direction, pos, len(self._words), PAGE)
        w.done.connect(self._on_more)
        w.start()
        self._worker = w

    def _on_more(self, words, total):
        self._loading = False
        if not words:
            return
        self._words.extend(words)
        self._append(words, dividers=False)
        self._update_count()

    def _append(self, words, dividers=False):
        prev = ""
        if dividers and self.lst.count():
            last = self.lst.item(self.lst.count() - 1)
            txt  = last.text()
            prev = txt[0].upper() if txt else ""

        for word in words:
            hw   = word.headword
            tr   = word.translation
            tr_s = tr[:58] + "…" if len(tr) > 58 else tr
            pos  = f"  [{word.part_of_speech}]" if word.part_of_speech else ""
            fav  = " ★" if word.is_favorite else ""
            ru   = "  ●" if word.entry_lang == "ru" else ""

            if dividers and hw:
                first = hw[0].upper()
                if first != prev and first.isalpha():
                    prev = first
                    div = QListWidgetItem(f"  {first}")
                    div.setFlags(Qt.NoItemFlags)
                    div.setForeground(QColor(P["divider_fg"]))
                    f = div.font()
                    f.setBold(True)
                    f.setPointSize(11)
                    div.setFont(f)
                    div.setBackground(QColor(P["divider_bg"]))
                    self.lst.addItem(div)

            item = QListWidgetItem()
            item.setData(Qt.UserRole, word.id)
            item.setText(f"{hw}{fav}{ru}\n{tr_s}{pos}")
            self.lst.addItem(item)

    def _update_count(self):
        shown = len(self._words)
        total = self._total
        if shown < total:
            self.count_lbl.setText(
                f"Загружено {shown:,} из {total:,}  •  прокрутите ↓ для загрузки ещё"
            )
        else:
            self.count_lbl.setText(f"Найдено: {total:,} слов")
        self.status_message.emit(f"Найдено: {total}")

    def _on_scroll(self, val: int):
        bar = self.lst.verticalScrollBar()
        if bar.maximum() > 0 and val >= bar.maximum() * 0.8:
            self._load_more()

    def _on_select(self, cur, _prev):
        if cur:
            wid = cur.data(Qt.UserRole)
            if wid:
                self.word_selected.emit(wid)

    def set_search(self, query: str, direction: str):
        idx = self.dir_combo.findData(direction)
        if idx >= 0:
            self.dir_combo.setCurrentIndex(idx)
        self.inp.setText(query)

    def refresh(self):
        self._search()
