from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QFrame, QScrollArea
)
from PyQt5.QtCore import Qt
from database.db_manager import DatabaseManager

P = {
    "white": "#1d232a", "bg": "#15191e", "bg2": "#222932",
    "border": "#2d3640", "accent": "#2bb3a3", "accent_bg": "#16352f",
    "accent2": "#26a294", "green": "#3fb950", "green_bg": "#17301f",
    "amber": "#e3b341", "amber_bg": "#2e2612",
    "text": "#e6edf3", "text2": "#c3cdd6", "text3": "#8b98a5",
}


class StatCard(QFrame):
    def __init__(self, value, label, sub="", color=P["accent"], parent=None):
        super().__init__(parent)
        self.setStyleSheet(
            f"QFrame{{background:{P['white']};border:1.5px solid {P['border']};"
            f"border-radius:14px;padding:4px;}}"
        )
        L = QVBoxLayout(self)
        L.setContentsMargins(20, 18, 20, 18)
        L.setSpacing(3)

        v = QLabel(str(value))
        v.setStyleSheet(
            f"color:{color};font-size:34px;font-weight:800;background:transparent;"
        )
        v.setAlignment(Qt.AlignCenter)

        lb = QLabel(label)
        lb.setStyleSheet(
            f"color:{P['text']};font-size:13px;font-weight:600;background:transparent;"
        )
        lb.setAlignment(Qt.AlignCenter)

        L.addWidget(v)
        L.addWidget(lb)

        if sub:
            s = QLabel(sub)
            s.setStyleSheet(
                f"color:{P['text3']};font-size:11px;background:transparent;"
            )
            s.setAlignment(Qt.AlignCenter)
            L.addWidget(s)


class StatsWidget(QWidget):
    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        hdr = QFrame()
        hdr.setStyleSheet(
            f"QFrame{{background:{P['white']};"
            f"border-bottom:2px solid {P['border']};}}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(24, 18, 24, 18)
        ico = QLabel("◈")
        ico.setStyleSheet(f"color:{P['accent']};font-size:22px;background:transparent;")
        ttl = QLabel("Статистика словаря")
        ttl.setStyleSheet(
            f"color:{P['text']};font-size:20px;font-weight:700;background:transparent;"
        )
        hl.addWidget(ico)
        hl.addWidget(ttl)
        hl.addStretch()
        outer.addWidget(hdr)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setStyleSheet(f"QScrollArea{{background:{P['bg']};border:none;}}")

        self.content = QWidget()
        self.content.setStyleSheet(f"background:{P['bg']};")
        self.cl = QVBoxLayout(self.content)
        self.cl.setContentsMargins(28, 28, 28, 28)
        self.cl.setSpacing(20)
        sc.setWidget(self.content)
        outer.addWidget(sc, 1)

    def reload(self):
        while self.cl.count():
            it = self.cl.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._clear_layout(it.layout())

        stats = self.db.get_stats()
        total = stats["total"] or 1
        ver   = stats["verified"]
        unver = total - ver
        pct   = int(ver / total * 100) if total else 0

        # Карточки
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(StatCard(f"{total:,}", "Всего слов", color=P["accent"]))
        row.addWidget(StatCard(f"{ver:,}",   "Проверено",
                               sub=f"{pct}% от общего", color=P["green"]))
        row.addWidget(StatCard(f"{unver:,}", "На проверке", color=P["amber"]))
        self.cl.addLayout(row)

        # График по частям речи
        if stats["pos_counts"]:
            box = QFrame()
            box.setStyleSheet(
                f"QFrame{{background:{P['white']};"
                f"border:1.5px solid {P['border']};"
                f"border-radius:14px;}}"
            )
            bl = QVBoxLayout(box)
            bl.setContentsMargins(22, 20, 22, 22)
            bl.setSpacing(12)

            sec = QLabel("По частям речи")
            sec.setStyleSheet(
                f"color:{P['text']};font-size:15px;"
                f"font-weight:700;background:transparent;"
            )
            bl.addWidget(sec)

            for pos, cnt in stats["pos_counts"][:14]:
                rw = QHBoxLayout()
                rw.setSpacing(12)

                nm = QLabel(pos.capitalize() if pos else "—")
                nm.setFixedWidth(170)
                nm.setStyleSheet(
                    f"color:{P['text2']};font-size:13px;background:transparent;"
                )
                rw.addWidget(nm)

                bg = QFrame()
                bg.setFixedHeight(10)
                bg.setStyleSheet(
                    f"background:{P['bg2']};"
                    f"border-radius:5px;"
                )
                inner = QFrame(bg)
                inner.setFixedHeight(10)
                w = max(int(cnt / total * 280), 6)
                inner.setFixedWidth(w)
                inner.setStyleSheet(
                    f"background:{P['accent']};border-radius:5px;"
                )
                rw.addWidget(bg, 1)

                cn = QLabel(f"{cnt:,}")
                cn.setFixedWidth(65)
                cn.setStyleSheet(
                    f"color:{P['text3']};font-size:12px;background:transparent;"
                )
                cn.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                rw.addWidget(cn)

                bl.addLayout(rw)

            self.cl.addWidget(box)

        self.cl.addStretch()

    def _clear_layout(self, layout):
        while layout.count():
            it = layout.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
