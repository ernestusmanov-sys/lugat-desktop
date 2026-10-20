"""
Виджет для фразеологизмов и устойчивых словосочетаний.
Используется на страницах 4 (Фразеологизмы) и 5 (Словосочетания).
"""
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QComboBox, QLabel,
    QFrame, QTextBrowser, QScrollArea, QSplitter
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QThread
from PyQt5.QtGui import QColor

from database.db_manager import DatabaseManager
from models.word import SEARCH_DIRECTIONS

PAGE = 200

P = {
    "white":     "#1d232a", "bg": "#15191e", "bg2": "#222932",
    "border":    "#2d3640", "accent": "#2bb3a3", "accent_bg": "#16352f",
    "text":      "#e6edf3", "text2": "#c3cdd6", "text3": "#8b98a5",
    "sel":       "#16352f", "hover": "#15191e",
    "divider_bg":"#15191e", "divider_fg": "#2bb3a3",
}

COMBO_STYLE = (
    "QComboBox {background:#1d232a;border:2px solid #3a4550;"
    "border-radius:9px;padding:6px 14px;color:#e6edf3;"
    "font-size:13px;font-weight:600;min-height:36px;}"
    "QComboBox:focus{border-color:#2bb3a3;}"
    "QComboBox:hover{border-color:#3a4550;background:#15191e;}"
    "QComboBox::drop-down{border:none;width:22px;}"
    "QComboBox QAbstractItemView{background:#1d232a;"
    "border:2px solid #3a4550;border-radius:8px;padding:4px;"
    "selection-background-color:#16352f;color:#e6edf3;}"
)


class _Worker(QThread):
    done = pyqtSignal(list, int)

    def __init__(self, db, table, query, direction, offset, limit):
        super().__init__()
        self.db = db
        self.table = table
        self.query = query
        self.direction = direction
        self.offset = offset
        self.limit = limit

    def run(self):
        rows, total = self.db._search_extra(
            self.table, self.query, self.direction, self.limit, self.offset
        )
        self.done.emit(rows, total)


class ExtraDictWidget(QWidget):
    """Страница фразеологизмов или словосочетаний."""

    def __init__(self, db: DatabaseManager, table: str,
                 title: str, icon: str, parent=None):
        super().__init__(parent)
        self.db     = db
        self.table  = table   # "phraseology" или "collocations"
        self.title  = title
        self.icon   = icon
        self._rows  = []
        self._total = 0
        self._loading = False
        self._worker  = None
        self._timer   = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(280)
        self._timer.timeout.connect(self._search)
        self._build()
        self._search()

    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Левая панель: поиск + список ─────────────────────────────────
        left = QWidget()
        left.setStyleSheet(f"background:{P['white']};")
        left.setMinimumWidth(340)
        left.setMaximumWidth(520)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)

        # Заголовок
        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame{{background:{P['white']};"
            f"border-bottom:2px solid {P['border']};}}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 14, 16, 14)
        ico = QLabel(self.icon)
        ico.setStyleSheet(f"color:{P['accent']};font-size:20px;background:transparent;")
        ttl = QLabel(self.title)
        ttl.setStyleSheet(
            f"color:{P['text']};font-size:17px;font-weight:700;background:transparent;"
        )
        hl.addWidget(ico)
        hl.addSpacing(8)
        hl.addWidget(ttl)
        hl.addStretch()
        ll.addWidget(hdr)

        # Поисковая строка
        bar = QFrame()
        bar.setStyleSheet(
            f"QFrame{{background:{P['white']};"
            f"border-bottom:1px solid {P['border']};}}"
        )
        bl = QVBoxLayout(bar)
        bl.setContentsMargins(12, 12, 12, 10)
        bl.setSpacing(8)

        self.inp = QLineEdit()
        self.inp.setPlaceholderText(f"🔍  Поиск в «{self.title.lower()}»...")
        self.inp.setMinimumHeight(40)
        self.inp.setStyleSheet(
            f"QLineEdit{{background:{P['bg']};border:2px solid {P['border']};"
            f"border-radius:10px;padding:8px 14px;font-size:14px;color:{P['text']};}}"
            f"QLineEdit:focus{{border-color:{P['accent']};background:{P['white']};}}"
        )
        self.inp.textChanged.connect(lambda: self._timer.start())
        bl.addWidget(self.inp)

        # Фильтр направления
        dr = QVBoxLayout()
        dr.setSpacing(4)
        lbl = QLabel("НАПРАВЛЕНИЕ")
        lbl.setStyleSheet(
            f"color:{P['text3']};font-size:10px;font-weight:700;"
            f"letter-spacing:0.8px;background:transparent;"
        )
        self.dir_combo = QComboBox()
        for k, v in SEARCH_DIRECTIONS.items():
            self.dir_combo.addItem(v, k)
        self.dir_combo.setMinimumHeight(34)
        self.dir_combo.setStyleSheet(COMBO_STYLE)
        self.dir_combo.currentIndexChanged.connect(self._search)
        dr.addWidget(lbl)
        dr.addWidget(self.dir_combo)
        bl.addLayout(dr)
        ll.addWidget(bar)

        # Счётчик
        self.count_lbl = QLabel("Загрузка...")
        self.count_lbl.setStyleSheet(
            f"color:{P['text3']};font-size:11px;font-weight:600;"
            f"padding:5px 14px;background:{P['bg2']};"
            f"border-bottom:1px solid {P['border']};"
        )
        ll.addWidget(self.count_lbl)

        # Список
        self.lst = QListWidget()
        self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lst.setStyleSheet(
            f"QListWidget{{background:{P['white']};border:none;outline:none;}}"
            f"QListWidget::item{{padding:11px 16px;"
            f"border-bottom:1px solid #15191e;color:{P['text']};background:{P['white']};}}"
            f"QListWidget::item:selected{{background:{P['sel']};"
            f"color:{P['text']};border-left:3px solid {P['accent']};}}"
            f"QListWidget::item:hover{{background:{P['hover']};}}"
        )
        self.lst.currentItemChanged.connect(self._on_select)
        self.lst.verticalScrollBar().valueChanged.connect(self._on_scroll)
        ll.addWidget(self.lst, 1)

        # ── Чёрная линия ─────────────────────────────────────────────────
        vline = QFrame()
        vline.setFixedWidth(2)
        vline.setStyleSheet("background:#10141a;")
        from PyQt5.QtGui import QPalette as _P, QColor as _QC
        _pal = vline.palette()
        _pal.setColor(_P.Window, _QC("#e6edf3"))
        vline.setPalette(_pal)
        vline.setAutoFillBackground(True)

        # ── Правая панель: карточка ───────────────────────────────────────
        self.card = QScrollArea()
        self.card.setWidgetResizable(True)
        self.card.setFrameShape(QFrame.NoFrame)
        self.card.setStyleSheet(f"QScrollArea{{background:{P['white']};border:none;}}")

        self.card_content = QWidget()
        self.card_content.setStyleSheet(f"background:{P['white']};")
        self.card_lay = QVBoxLayout(self.card_content)
        self.card_lay.setContentsMargins(32, 28, 32, 36)
        self.card_lay.setSpacing(0)
        self._show_placeholder()
        self.card.setWidget(self.card_content)

        root.addWidget(left, 0)
        root.addWidget(vline, 0)
        root.addWidget(self.card, 1)

    # ── Поиск ─────────────────────────────────────────────────────────────

    def _search(self):
        self._rows   = []
        self._total  = 0
        self._loading = False
        self.lst.clear()
        self.count_lbl.setText("Загрузка...")

        if self._worker and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(200)

        self._loading = True
        self._worker = _Worker(
            self.db, self.table,
            self.inp.text().strip(),
            self.dir_combo.currentData(),
            0, PAGE
        )
        self._worker.done.connect(self._on_page1)
        self._worker.start()

    def _on_page1(self, rows, total):
        self._loading = False
        self._total  = total
        self._rows   = list(rows)
        self.lst.clear()
        self._append(rows, dividers=not self.inp.text().strip())
        self._update_count()

    def _load_more(self):
        if self._loading or len(self._rows) >= self._total:
            return
        self._loading = True
        w = _Worker(
            self.db, self.table,
            self.inp.text().strip(),
            self.dir_combo.currentData(),
            len(self._rows), PAGE
        )
        w.done.connect(self._on_more)
        w.start()
        self._worker = w

    def _on_more(self, rows, total):
        self._loading = False
        if rows:
            self._rows.extend(rows)
            self._append(rows, dividers=False)
            self._update_count()

    def _append(self, rows, dividers=False):
        prev = ""
        for row in rows:
            hw = row.get("crimean_tatar", "")
            tr = row.get("russian", "")
            tr_s = tr[:58] + "…" if len(tr) > 58 else tr

            if dividers and hw:
                first = hw[0].upper()
                if first != prev and first.isalpha():
                    prev = first
                    div = QListWidgetItem(f"   {first}")
                    div.setFlags(Qt.NoItemFlags)
                    div.setForeground(QColor(P["divider_fg"]))
                    f = div.font(); f.setBold(True); f.setPointSize(11)
                    div.setFont(f)
                    div.setBackground(QColor(P["divider_bg"]))
                    self.lst.addItem(div)

            item = QListWidgetItem()
            item.setData(Qt.UserRole, row)
            item.setText(f"{hw}\n{tr_s}")
            self.lst.addItem(item)

    def _update_count(self):
        shown = len(self._rows)
        if shown < self._total:
            self.count_lbl.setText(
                f"Загружено {shown:,} из {self._total:,}  •  прокрутите ↓"
            )
        else:
            self.count_lbl.setText(f"Найдено: {self._total:,}")

    def _on_scroll(self, val):
        bar = self.lst.verticalScrollBar()
        if bar.maximum() > 0 and val >= bar.maximum() * 0.8:
            self._load_more()

    def _on_select(self, cur, _prev):
        if not cur:
            return
        row = cur.data(Qt.UserRole)
        if row:
            self._show_card(row)

    # ── Карточка ──────────────────────────────────────────────────────────

    def _clear_card(self):
        while self.card_lay.count():
            it = self.card_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _show_placeholder(self):
        self._clear_card()
        lbl = QLabel(f"← Выберите {self.title.lower()[:-1] if self.title.endswith('и') else self.title.lower()} из списка")
        lbl.setStyleSheet(f"color:{P['text3']};font-size:16px;font-style:italic;")
        lbl.setAlignment(Qt.AlignCenter)
        self.card_lay.addStretch()
        self.card_lay.addWidget(lbl)
        self.card_lay.addStretch()

    def _show_card(self, row: dict):
        self._clear_card()
        L = self.card_lay

        # Заголовок
        hw = QLabel(row.get("crimean_tatar", ""))
        hw.setStyleSheet(
            f"color:{P['text']};font-size:26px;font-weight:700;background:transparent;"
        )
        hw.setWordWrap(True)
        L.addWidget(hw)
        L.addSpacing(8)

        # Бейдж направления
        if row.get("entry_lang") == "ru":
            b = QLabel("РУ → КТ")
            b.setStyleSheet(
                f"color:{P['accent']};font-size:11px;font-weight:700;"
                f"background:transparent;"
            )
            L.addWidget(b)
            L.addSpacing(6)

        # Перевод
        sec = QLabel("ПЕРЕВОД")
        sec.setStyleSheet(
            f"color:{P['accent']};font-size:10px;font-weight:700;"
            f"letter-spacing:2px;background:transparent;padding-top:14px;"
        )
        L.addWidget(sec)
        L.addSpacing(6)

        tr = QLabel(row.get("russian", ""))
        tr.setStyleSheet(
            f"color:{P['text']};font-size:15px;line-height:1.7;background:transparent;"
        )
        tr.setWordWrap(True)
        L.addWidget(tr)

        # Определение
        if row.get("definition"):
            self._divider(L)
            sec2 = QLabel("ПОЯСНЕНИЕ")
            sec2.setStyleSheet(
                f"color:{P['accent']};font-size:10px;font-weight:700;"
                f"letter-spacing:2px;background:transparent;padding-top:14px;"
            )
            L.addWidget(sec2)
            L.addSpacing(6)
            d = QLabel(row["definition"])
            d.setStyleSheet(
                f"color:{P['text2']};font-size:13px;background:transparent;"
            )
            d.setWordWrap(True)
            L.addWidget(d)

        # Пример
        if row.get("example"):
            self._divider(L)
            sec3 = QLabel("ПРИМЕР")
            sec3.setStyleSheet(
                f"color:{P['accent']};font-size:10px;font-weight:700;"
                f"letter-spacing:2px;background:transparent;padding-top:14px;"
            )
            L.addWidget(sec3)
            L.addSpacing(6)

            ex_frame = QFrame()
            ex_frame.setStyleSheet(
                f"QFrame{{background:#1d232a;"
                f"border-left:3px solid #58a6ff;"
                f"border-radius:0 6px 6px 0;}}"
            )
            exl = QVBoxLayout(ex_frame)
            exl.setContentsMargins(14, 10, 14, 10)
            ex_lbl = QLabel(row["example"])
            ex_lbl.setStyleSheet(
                f"color:{P['text']};font-size:13px;font-style:italic;"
                f"background:transparent;"
            )
            ex_lbl.setWordWrap(True)
            exl.addWidget(ex_lbl)
            L.addWidget(ex_frame)

        # Мета
        L.addSpacing(24)
        self._divider(L)
        meta = QLabel(
            f"ID: {row.get('id', '—')}   ·   "
            f"Добавлено: {str(row.get('created_at', ''))[:10]}"
        )
        meta.setStyleSheet(f"color:{P['text3']};font-size:11px;background:transparent;padding-top:8px;")
        L.addWidget(meta)
        L.addStretch()

    def _divider(self, layout):
        f = QFrame()
        f.setFrameShape(QFrame.HLine)
        f.setStyleSheet(f"background:{P['border']};")
        f.setFixedHeight(1)
        layout.addWidget(f)

    def reload(self):
        self._search()
