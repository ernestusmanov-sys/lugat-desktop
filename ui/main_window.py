"""Главное окно Canlı Lugat."""
from pathlib import Path
import sys
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QSplitter, QStatusBar,
    QStackedWidget, QFrame
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QThread
from PyQt5.QtGui import QIcon, QPixmap, QColor, QPalette, QFont

from database.db_manager import DatabaseManager
from ui.search_widget import SearchWidget
from ui.word_card import WordCard
from typing import List

ROOT  = Path(__file__).parent.parent
ICONS = ROOT / "resources" / "icons"

# ── Палитра ────────────────────────────────────────────────────────────────────
P = {
    "sidebar":      "#10141a",   # тёмный сайдбар
    "sidebar_hov":  "#1d232a",
    "sidebar_sel":  "#1f8f82",   # бирюзовый акцент — активный пункт
    "sidebar_txt":  "#8b98a5",
    "sidebar_sep":  "#222932",
    "content_bg":   "#15191e",   # фон контента
    "white":        "#1d232a",
    "accent":       "#2bb3a3",   # бирюзовый
    "accent_d":     "#26a294",
    "accent_bg":    "#16352f",
    "border":       "#2d3640",
    "text":         "#e6edf3",
    "text2":        "#c3cdd6",
    "status_bg":    "#15191e",
}


class NavBtn(QPushButton):
    """Кнопка навигации сайдбара."""
    def __init__(self, icon: str, label: str, parent=None):
        super().__init__(parent)
        self.setText(f"  {icon}   {label}")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(48)
        self._refresh(False)

    def _refresh(self, on: bool):
        if on:
            self.setStyleSheet(
                "QPushButton {"
                "  background: #1f8f82;"
                "  color: #ffffff;"
                "  border: none;"
                "  border-left: 4px solid #5fd0c2;"
                "  text-align: left;"
                "  padding: 0 16px;"
                "  font-size: 13px;"
                "  font-weight: 700;"
                "  border-radius: 0;"
                "}"
            )
        else:
            self.setStyleSheet(
                "QPushButton {"
                "  background: #10141a;"
                "  color: #e6edf3;"
                "  border: none;"
                "  border-left: 4px solid transparent;"
                "  border-bottom: 1px solid #3a4550;"
                "  text-align: left;"
                "  padding: 0 16px;"
                "  font-size: 13px;"
                "  font-weight: 500;"
                "  border-radius: 0;"
                "}"
                "QPushButton:hover {"
                "  background: #15191e;"
                "  color: #e6edf3;"
                "  border-left: 4px solid #2bb3a3;"
                "}"
            )

    def setChecked(self, v: bool):
        super().setChecked(v)
        self._refresh(v)


class Sidebar(QWidget):
    page_changed     = pyqtSignal(int)
    admin_requested  = pyqtSignal()
    submit_requested = pyqtSignal()

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self.setFixedWidth(220)
        pal = QPalette()
        pal.setColor(QPalette.Window, QColor("#10141a"))
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self._btns: List[NavBtn] = []
        self._build()

    def _sep(self) -> QFrame:
        f = QFrame()
        f.setFrameShape(QFrame.NoFrame)        # HLine рисуется цветом текста палитры — в тёмной теме белая линия
        f.setFixedHeight(1)
        f.setStyleSheet("background:#222932;")
        return f

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # ── Логотип ───────────────────────────────────────────────────────
        logo = QFrame()
        logo.setStyleSheet("background:#10141a;")
        ll = QVBoxLayout(logo)
        ll.setContentsMargins(14, 20, 14, 14)
        ll.setSpacing(3)

        # Иконка + название
        row = QHBoxLayout()
        row.setSpacing(10)
        row.setContentsMargins(0, 0, 0, 0)

        icon_lbl = QLabel()
        icon_lbl.setStyleSheet("background:transparent;")
        p = ICONS / "logo_icon.png"
        if p.exists():
            pix = QPixmap(str(p)).scaled(
                40, 40,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            icon_lbl.setPixmap(pix)
            icon_lbl.setFixedSize(40, 40)
        row.addWidget(icon_lbl)

        col = QVBoxLayout()
        col.setSpacing(1)
        col.setContentsMargins(0, 0, 0, 0)

        t1 = QLabel("CANLI LUGAT")
        t1.setStyleSheet(
            "color:#2bb3a3;font-size:13px;font-weight:800;"
            "letter-spacing:2px;background:transparent;"
        )
        t2 = QLabel("Крымскотатарский словарь")
        t2.setStyleSheet(
            "color:#8b98a5;font-size:10px;background:transparent;"
        )
        col.addWidget(t1)
        col.addWidget(t2)
        row.addLayout(col)
        row.addStretch()
        ll.addLayout(row)

        # Орнамент
        orn = QLabel()
        orn.setStyleSheet("background:transparent;")
        op = ICONS / "ornament_bar.png"
        if op.exists():
            orn.setPixmap(QPixmap(str(op)))
            orn.setFixedHeight(19)
        ll.addSpacing(8)
        ll.addWidget(orn)
        L.addWidget(logo)
        # Светлая область навигации
        nav_frame = QFrame()
        nav_frame.setStyleSheet("QFrame { background: #10141a; }")
        nfl = QVBoxLayout(nav_frame)
        nfl.setContentsMargins(0, 0, 0, 0)
        nfl.setSpacing(0)

        nav = [
            ("🔍", "Слова",              0),
            ("❝",  "Фразеологизмы",      4),
            ("⊞",  "Словосочетания",     5),
            ("★",  "Избранное",          1),
            ("◷",  "История",            2),
            ("◈",  "Статистика",         3),
            ("💬", "Чат поддержки",      6),
        ]
        for ic, lb, idx in nav:
            btn = NavBtn(ic, lb)
            btn.setProperty("page_idx", idx)   # сохраняем page_idx в кнопке
            btn.clicked.connect(lambda _, i=idx: self._nav(i))
            self._btns.append(btn)
            nfl.addWidget(btn)

        L.addWidget(nav_frame)
        L.addWidget(self._sep())

        # Предложить слово — выделенная кнопка
        bs_wrap = QFrame()
        bs_wrap.setStyleSheet("background:#10141a;")
        bs_wl = QVBoxLayout(bs_wrap)
        bs_wl.setContentsMargins(12, 8, 12, 8)

        bs = QPushButton("  ✎   Предложить слово")
        bs.setCursor(Qt.PointingHandCursor)
        bs.setFixedHeight(44)
        bs.setStyleSheet(
            "QPushButton{"
            "  background: #26a294;"
            "  color: #ffffff;"
            "  border: none;"
            "  border-radius: 10px;"
            "  text-align: left;"
            "  padding: 0 18px;"
            "  font-size: 13px;"
            "  font-weight: 400;"
            "}"
            "QPushButton:hover{ background: #1f8f82; }"
            "QPushButton:pressed{ background: #26a294; }"
        )
        bs.clicked.connect(self.submit_requested.emit)
        bs_wl.addWidget(bs)
        L.addWidget(bs_wrap)

        L.addStretch()
        L.addWidget(self._sep())

        # Статистика
        sf = QFrame()
        sf.setStyleSheet("background:#10141a;")
        sfl = QVBoxLayout(sf)
        sfl.setContentsMargins(16, 12, 16, 10)
        sfl.setSpacing(2)
        self.stats_num = QLabel("—")
        self.stats_num.setStyleSheet(
            "color:#5fd0c2;font-size:22px;font-weight:800;background:transparent;"
        )
        self.stats_lbl = QLabel("слов в словаре")
        self.stats_lbl.setStyleSheet(
            "color:#8b98a5;font-size:10px;background:transparent;"
        )
        self.verified_lbl = QLabel("")
        self.verified_lbl.setStyleSheet(
            "color:#3fb950;font-size:10px;background:transparent;"
        )
        sfl.addWidget(self.stats_num)
        sfl.addWidget(self.stats_lbl)
        sfl.addWidget(self.verified_lbl)
        L.addWidget(sf)
        L.addWidget(self._sep())

        # Администратор
        ba = QPushButton("  ⚙   Администратор")
        ba.setCursor(Qt.PointingHandCursor)
        ba.setFixedHeight(48)
        ba.setStyleSheet(
            "QPushButton {"
            "  background: #10141a;"
            "  color: #e6edf3;"
            "  border: none;"
            "  border-top: 1px solid #3a4550;"
            "  border-left: 4px solid transparent;"
            "  text-align: left;"
            "  padding: 0 16px;"
            "  font-size: 13px;"
            "  font-weight: 500;"
            "  border-radius: 0;"
            "}"
            "QPushButton:hover {"
            "  background: #15191e;"
            "  color: #e6edf3;"
            "  border-left: 4px solid #2bb3a3;"
            "}"
        )
        ba.clicked.connect(self.admin_requested.emit)
        L.addWidget(ba)

        self._nav(0)
        self._update_stats()

    def _nav(self, idx: int):
        for b in self._btns:
            b.setChecked(b.property("page_idx") == idx)
        self.page_changed.emit(idx)

    def refresh_stats(self):
        self._update_stats()

    def _update_stats(self):
        try:
            s = self.db.get_stats()
            self.stats_num.setText(f"{s['total']:,}")
            terms = s.get('terms', 0)
            suffix = f"слов в словаре (+ {terms:,} терминов)" if terms else "слов в словаре"
            self.stats_lbl.setText(suffix)
            pct = int(s['verified'] / s['total'] * 100) if s['total'] else 0
            self.verified_lbl.setText(f"Проверено: {s['verified']:,} ({pct}%)")
        except Exception:
            pass


# ── Главное окно ───────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Canlı Lugat — Крымскотатарский словарь")
        self.setMinimumSize(960, 600)
        self.resize(1280, 780)

        ico = ICONS / "app_icon.ico"
        if not ico.exists():
            ico = ICONS / "app_icon.png"
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        self.db = DatabaseManager()
        self._build()
        self._start_auto_update()

    def _build(self):
        central = QWidget()
        central.setStyleSheet(f"QWidget{{background:{P['content_bg']};}}")
        self.setCentralWidget(central)

        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Сайдбар
        self.sidebar = Sidebar(self.db)
        self.sidebar.page_changed.connect(self._on_page)
        self.sidebar.admin_requested.connect(self._open_admin)
        self.sidebar.submit_requested.connect(self._open_submit)
        root.addWidget(self.sidebar)

        # Вертикальная граница
        vline = QFrame()
        vline.setFrameShape(QFrame.VLine)
        vline.setFixedWidth(2)
        vline.setStyleSheet("QFrame{background:#10141a;border:none;}")
        root.addWidget(vline)

        # Стек страниц
        self.stack = QStackedWidget()
        self.stack.setStyleSheet(f"background:{P['content_bg']};")

        # Страница 0: поиск + карточка
        search_page = QWidget()
        search_page.setStyleSheet(f"background:{P['content_bg']};")
        sp_lay = QHBoxLayout(search_page)
        sp_lay.setContentsMargins(0, 0, 0, 0)
        sp_lay.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setStyleSheet(
            f"QSplitter::handle{{background:{P['border']};width:1px;}}"
        )

        left = QWidget()
        left.setStyleSheet(f"background:{P['white']};")
        left.setMinimumWidth(360)
        left.setMaximumWidth(520)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)

        self.search_widget = SearchWidget(self.db)
        self.search_widget.word_selected.connect(self._on_word)
        self.search_widget.status_message.connect(
            lambda m: self.status.showMessage(m))
        ll.addWidget(self.search_widget)

        self.word_card = WordCard(self.db)
        self.word_card.word_changed.connect(self.sidebar.refresh_stats)
        self.word_card.navigate_to_word.connect(
            lambda w: self.search_widget.set_search(w, "ct_ru"))
        self.word_card.setStyleSheet(f"background:{P['white']};")

        # Список слов — в сплиттере (пока только один виджет)
        splitter.addWidget(left)
        splitter.setSizes([400])

        # Чёрная линия между списком и карточкой
        vline2 = QFrame()
        vline2.setFixedWidth(2)
        vline2.setStyleSheet("background:#10141a;")
        from PyQt5.QtGui import QPalette as _Pal, QColor as _QC
        _p2 = vline2.palette()
        _p2.setColor(_Pal.Window, _QC("#e6edf3"))
        vline2.setPalette(_p2)
        vline2.setAutoFillBackground(True)

        # Компоновка: сплиттер | чёрная линия | карточка
        sp_lay.addWidget(splitter, 0)
        sp_lay.addWidget(vline2, 0)
        sp_lay.addWidget(self.word_card, 1)
        self.stack.addWidget(search_page)

        # Страница 1: Избранное
        from ui.favorites_widget import FavoritesWidget
        self.fav = FavoritesWidget(self.db)
        self.fav.word_selected.connect(self._goto_word)
        self.stack.addWidget(self.fav)

        # Страница 2: История
        from ui.history_widget import HistoryWidget
        self.hist = HistoryWidget(self.db)
        self.hist.search_requested.connect(self._on_hist)
        self.stack.addWidget(self.hist)

        # Страница 3: Статистика
        from ui.stats_widget import StatsWidget
        self.stats = StatsWidget(self.db)
        self.stack.addWidget(self.stats)

        # Страница 4: Фразеологизмы
        from ui.extra_dict_widget import ExtraDictWidget
        self.phraseology = ExtraDictWidget(
            self.db, "phraseology", "Фразеологизмы", "❝"
        )
        self.stack.addWidget(self.phraseology)

        # Страница 5: Устойчивые словосочетания
        self.collocations = ExtraDictWidget(
            self.db, "collocations", "Словосочетания", "⊞"
        )
        self.stack.addWidget(self.collocations)

        # Страница 6: Чат поддержки
        from ui.chat_widget import ChatWidget
        self.chat = ChatWidget()
        self.stack.addWidget(self.chat)

        root.addWidget(self.stack, 1)

        # Статус-бар
        self.status = QStatusBar()
        self.status.setStyleSheet(
            f"background:{P['status_bg']};color:{P['text2']};"
            f"font-size:12px;border-top:1px solid {P['border']};"
        )
        self.setStatusBar(self.status)

        for w in [self.search_widget, self.word_card]:
            w.setAttribute(Qt.WA_OpaquePaintEvent, False)

    def _on_page(self, idx: int):
        if idx < self.stack.count():
            self.stack.setCurrentIndex(idx)
        if idx == 1: self.fav.reload()
        elif idx == 2: self.hist.reload()
        elif idx == 3: self.stats.reload()
        elif idx == 4: self.phraseology.reload()
        elif idx == 5: self.collocations.reload()
        elif idx == 6: self.chat.reload()

    def _on_word(self, word_id: int):
        self.word_card.load_word(word_id)

    def _goto_word(self, word_id: int):
        self.sidebar._nav(0)
        QTimer.singleShot(80, lambda: self.word_card.load_word(word_id))

    def _on_hist(self, query: str, direction: str):
        self.sidebar._nav(0)
        QTimer.singleShot(80, lambda: self.search_widget.set_search(query, direction))

    def _open_submit(self):
        from ui.submit_word_dialog import SubmitWordDialog
        SubmitWordDialog(self).exec()

    def _open_admin(self):
        # Проверяем сохранённую сессию
        try:
            from database.session import load_session
            session = load_session()
        except Exception:
            session = None

        if session:
            # Сессия активна — сразу открываем
            self._launch_admin()
        else:
            from ui.admin.login_dialog import LoginDialog
            if LoginDialog(self.db, self).exec():
                self._launch_admin()

    def _launch_admin(self):
        from ui.admin.admin_window import AdminWindow
        role  = "admin"
        token = ""
        try:
            from database.session import load_session
            s = load_session()
            if s:
                role  = s.get("role", "admin")
                token = s.get("token", "")
        except Exception:
            pass
        win = AdminWindow(self.db, self, role=role, admin_token=token)
        win.words_changed.connect(self.search_widget.refresh)
        win.words_changed.connect(self.sidebar.refresh_stats)
        win.show()

    def _start_auto_update(self):
        QTimer.singleShot(4000,  self._check_app_update)
        QTimer.singleShot(8000,  self._check_notifications)

        t_upd = QTimer(self)
        t_upd.setInterval(6 * 60 * 60 * 1000)   # каждые 6 часов
        t_upd.timeout.connect(self._check_app_update)
        t_upd.start()

        t_notif = QTimer(self)
        t_notif.setInterval(15 * 60 * 1000)      # каждые 15 минут
        t_notif.timeout.connect(self._check_notifications)
        t_notif.start()

    # ── Проверка обновления приложения ────────────────────────────────────────

    def _check_app_update(self):
        class _W(QThread):
            done = pyqtSignal(bool, dict)
            def run(self):
                try:
                    from sync.client_sync import check_app_update
                    has, info = check_app_update()
                    self.done.emit(has, info)
                except Exception:
                    self.done.emit(False, {})
        self._upd_w = _W(self)
        self._upd_w.done.connect(self._on_app_update)
        self._upd_w.start()

    def _on_app_update(self, has_update: bool, info: dict):
        if not has_update or info.get("error"):
            return
        from PyQt5.QtWidgets import QMessageBox
        ver = info.get("version", "")
        url = info.get("download_url", "")
        changelog = info.get("changelog", "")
        msg = f"Доступна новая версия {ver}."
        if changelog:
            msg += f"\n\nЧто нового:\n{changelog}"
        if url:
            msg += f"\n\nСсылка для скачивания:\n{url}"
        box = QMessageBox(self)
        box.setWindowTitle("Обновление приложения")
        box.setText(msg)
        box.setIcon(QMessageBox.Information)
        box.exec()

    # ── Проверка новых уведомлений ────────────────────────────────────────────

    def _check_notifications(self):
        try:
            from database.session import load_session
            session = load_session()
            token = session.get("token", "") if session else ""
        except Exception:
            token = ""
        if not token:
            return

        class _W(QThread):
            done = pyqtSignal(list)
            def __init__(self, t):
                super().__init__()
                self._t = t
            def run(self):
                try:
                    from sync.client_sync import get_new_notifications
                    self.done.emit(get_new_notifications(self._t))
                except Exception:
                    self.done.emit([])

        self._notif_w = _W(token)
        self._notif_w.done.connect(self._on_notifications)
        self._notif_w.start()

    def _on_notifications(self, notifs: list):
        if not notifs:
            return
        try:
            from database.session import load_session
            session = load_session()
            token = session.get("token", "") if session else ""
        except Exception:
            token = ""

        ids = [n.get("id") for n in notifs if n.get("id")]
        titles = [n.get("title", "") for n in notifs]
        messages = [n.get("message", "") for n in notifs]

        text = "\n\n".join(
            f"📣 {t}\n{m}" for t, m in zip(titles, messages)
        )
        from PyQt5.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setWindowTitle(f"Уведомления ({len(notifs)})")
        box.setText(text)
        box.setIcon(QMessageBox.Information)
        box.exec()

        if token and ids:
            try:
                from sync.client_sync import mark_notifications_seen
                mark_notifications_seen(token, ids)
            except Exception:
                pass
