"""
Вкладка отправки уведомлений редакторам и администраторам.
"""
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QTextEdit, QComboBox, QPushButton, QFrame, QSplitter,
    QTableWidget, QTableWidgetItem, QAbstractItemView,
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QColor

P = {
    "white":    "#1d232a",
    "bg2":      "#222932",
    "border":   "#2d3640",
    "accent":   "#2bb3a3",
    "text":     "#e6edf3",
    "text2":    "#c3cdd6",
    "text3":    "#8b98a5",
    "green":    "#3fb950",
    "green_bg": "#17301f",
    "red":      "#f47067",
    "red_bg":   "#3a1f22",
    "header":   "#10141a",
}

TARGET_LABELS = {
    "all":     "Всем пользователям",
    "editors": "Только редакторам",
    "admins":  "Только администраторам",
}

TEXT = {k: f"color:{v}" for k, v in P.items()}

FIELD = (
    f"QLineEdit{{background:{P['white']};border:1.5px solid {P['border']};"
    f"border-radius:7px;padding:7px 12px;color:{P['text']};font-size:13px;}}"
    f"QLineEdit:focus{{border-color:{P['accent']};background:{P['white']}}}"
)
TEXTAREA = (
    f"QTextEdit{{background:{P['white']};border:1.5px solid {P['border']};"
    f"border-radius:7px;padding:7px 12px;color:{P['text']};font-size:13px;}}"
    f"QTextEdit:focus{{border-color:{P['accent']}}}"
)


class _SendWorker(QThread):
    done = pyqtSignal(bool, str)

    def __init__(self, admin_token: str, title: str, message: str, target: str):
        super().__init__()
        self._token   = admin_token
        self._title   = title
        self._message = message
        self._target  = target

    def run(self):
        try:
            from sync.client_sync import send_notification
            result = send_notification(self._token, self._title, self._message, self._target)
            if result.get("ok"):
                self.done.emit(True, "Отправлено")
            else:
                self.done.emit(False, result.get("error", "Ошибка сервера"))
        except Exception as e:
            self.done.emit(False, str(e))


class _HistoryLoader(QThread):
    done = pyqtSignal(list)

    def __init__(self, admin_token: str):
        super().__init__()
        self._token = admin_token

    def run(self):
        try:
            from sync.client_sync import get_notifications_sent
            self.done.emit(get_notifications_sent(self._token))
        except Exception:
            self.done.emit([])


class NotificationsTab(QWidget):
    def __init__(self, admin_token: str, parent=None):
        super().__init__(parent)
        self._token      = admin_token
        self._send_w     = None
        self._hist_loader = None
        self._build()

    def _btn(self, text: str, primary=True) -> QPushButton:
        b = QPushButton(text)
        if primary:
            b.setStyleSheet(
                f"QPushButton{{background:{P['accent']};color:#ffffff;border:none;"
                f"border-radius:8px;padding:0 20px;font-weight:700;}}"
                f"QPushButton:hover{{background:{P['text2']};}}"
                f"QPushButton:disabled{{background:#2d3640;color:#8b98a5;}}"
            )
        else:
            b.setStyleSheet(
                f"QPushButton{{background:{P['bg2']};color:{P['text']};"
                f"border:1.5px solid {P['border']};border-radius:8px;padding:0 14px;}}"
                f"QPushButton:hover{{background:{P['white']}}}"
            )
        b.setFixedHeight(36)
        return b

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Vertical)
        splitter.setStyleSheet("QSplitter::handle{background:#2d3640;height:2px;}")

        # ── Верхняя панель: форма отправки ───────────────────────────────────
        top = QWidget()
        tl  = QVBoxLayout(top)
        tl.setContentsMargins(20, 16, 20, 16)
        tl.setSpacing(12)

        hdr = QLabel("📣  Уведомления")
        hdr.setStyleSheet(f"color:{P['text']};font-size:15px;font-weight:700;background:transparent;")
        sub = QLabel("Отправьте сообщение редакторам или администраторам приложения.")
        sub.setStyleSheet(f"color:{P['text3']};font-size:12px;background:transparent;")
        tl.addWidget(hdr)
        tl.addWidget(sub)

        # Заголовок уведомления
        self._title_edit = QLineEdit()
        self._title_edit.setPlaceholderText("Краткий заголовок...")
        self._title_edit.setStyleSheet(FIELD)
        lbl_t = QLabel("Заголовок *:")
        lbl_t.setStyleSheet(f"color:{P['text2']};font-size:13px;font-weight:600;background:transparent;")
        tl.addWidget(lbl_t)
        tl.addWidget(self._title_edit)

        # Текст уведомления
        self._msg_edit = QTextEdit()
        self._msg_edit.setPlaceholderText("Текст уведомления...")
        self._msg_edit.setFixedHeight(90)
        self._msg_edit.setStyleSheet(TEXTAREA)
        lbl_m = QLabel("Сообщение *:")
        lbl_m.setStyleSheet(f"color:{P['text2']};font-size:13px;font-weight:600;background:transparent;")
        tl.addWidget(lbl_m)
        tl.addWidget(self._msg_edit)

        # Получатели
        lbl_r = QLabel("Получатели:")
        lbl_r.setStyleSheet(f"color:{P['text2']};font-size:13px;font-weight:600;background:transparent;")
        self._target_combo = QComboBox()
        for key, label in TARGET_LABELS.items():
            self._target_combo.addItem(label, key)
        self._target_combo.setStyleSheet(
            f"QComboBox{{background:{P['white']};border:1.5px solid {P['border']};"
            f"border-radius:7px;padding:6px 12px;color:{P['text']};font-size:13px;}}"
            f"QComboBox:focus{{border-color:{P['accent']};}}"
            f"QComboBox::drop-down{{border:none;width:20px;}}"
        )
        tl.addWidget(lbl_r)
        tl.addWidget(self._target_combo)

        # Кнопка отправки
        btn_row = QHBoxLayout()
        self._send_btn = self._btn("📣  Отправить")
        self._send_btn.clicked.connect(self._send)
        self._status_lbl = QLabel()
        self._status_lbl.setStyleSheet(f"color:{P['text3']};font-size:12px;background:transparent;")
        btn_row.addWidget(self._send_btn)
        btn_row.addWidget(self._status_lbl)
        btn_row.addStretch()
        tl.addLayout(btn_row)

        # ── Секция публикации релиза приложения ───────────────────────────────
        rel_frame = QFrame()
        rel_frame.setStyleSheet(
            f"QFrame{{background:{P['bg2']};border:1.5px solid {P['border']};"
            f"border-radius:10px;padding:4px;}}"
        )
        rl = QVBoxLayout(rel_frame)
        rl.setContentsMargins(14, 10, 14, 10)
        rl.setSpacing(8)
        rl_hdr = QLabel("🚀  Публикация обновления приложения")
        rl_hdr.setStyleSheet(f"color:{P['text']};font-size:13px;font-weight:700;background:transparent;")
        rl.addWidget(rl_hdr)

        row1 = QHBoxLayout()
        self._ver_edit = QLineEdit()
        self._ver_edit.setPlaceholderText("Версия (напр. 1.1.0)")
        self._ver_edit.setStyleSheet(FIELD)
        self._url_edit = QLineEdit()
        self._url_edit.setPlaceholderText("Ссылка Яндекс Диска для скачивания…")
        self._url_edit.setStyleSheet(FIELD)
        row1.addWidget(self._ver_edit)
        row1.addWidget(self._url_edit)
        rl.addLayout(row1)

        self._changelog_edit = QTextEdit()
        self._changelog_edit.setPlaceholderText("Список изменений (необязательно)…")
        self._changelog_edit.setFixedHeight(60)
        self._changelog_edit.setStyleSheet(TEXTAREA)
        rl.addWidget(self._changelog_edit)

        pub_row = QHBoxLayout()
        self._pub_btn = self._btn("📤  Опубликовать")
        self._pub_btn.clicked.connect(self._publish_release)
        self._pub_status = QLabel()
        self._pub_status.setStyleSheet(f"color:{P['text3']};font-size:12px;background:transparent;")
        pub_row.addWidget(self._pub_btn)
        pub_row.addWidget(self._pub_status)
        pub_row.addStretch()
        rl.addLayout(pub_row)
        tl.addWidget(rel_frame)

        splitter.addWidget(top)

        # ── Нижняя панель: история ────────────────────────────────────────────
        bot = QWidget()
        bl  = QVBoxLayout(bot)
        bl.setContentsMargins(20, 12, 20, 16)
        bl.setSpacing(8)

        hist_hdr = QHBoxLayout()
        hist_lbl = QLabel("История отправленных")
        hist_lbl.setStyleSheet(f"color:{P['text']};font-size:13px;font-weight:700;background:transparent;")
        self._refresh_btn = self._btn("🔄  Обновить", primary=False)
        self._refresh_btn.clicked.connect(self._load_history)
        hist_hdr.addWidget(hist_lbl)
        hist_hdr.addStretch()
        hist_hdr.addWidget(self._refresh_btn)
        bl.addLayout(hist_hdr)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["#", "Получатели", "Заголовок", "Сообщение", "Дата"])
        self._table.horizontalHeader().setStretchLastSection(False)
        self._table.horizontalHeader().setSectionResizeMode(2, self._table.horizontalHeader().Stretch)
        self._table.horizontalHeader().setSectionResizeMode(3, self._table.horizontalHeader().Stretch)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setAlternatingRowColors(True)
        self._table.setStyleSheet(
            f"QTableWidget{{background:{P['white']};border:1px solid {P['border']};"
            f"border-radius:8px;alternate-background-color:{P['bg2']};}}"
            f"QTableWidget::item{{padding:8px 12px;border-bottom:1px solid {P['border']};}}"
            f"QHeaderView::section{{background:{P['bg2']};color:{P['text3']};"
            f"font-size:11px;font-weight:700;padding:8px 12px;border:none;"
            f"border-bottom:1px solid {P['border']}}}"
            f"background:{P['white']};border:none;"
        )
        bl.addWidget(self._table)
        splitter.addWidget(bot)

        root.addWidget(splitter)
        self._load_history()

    def _send(self):
        title   = self._title_edit.text().strip()
        message = self._msg_edit.toPlainText().strip()
        if not title:
            self._status_lbl.setText("Введите заголовок")
            self._status_lbl.setStyleSheet(f"color:{P['red']};font-size:12px;background:transparent;")
            return
        if not message:
            self._status_lbl.setText("Введите текст сообщения")
            self._status_lbl.setStyleSheet(f"color:{P['red']};font-size:12px;background:transparent;")
            return
        target = self._target_combo.currentData()
        self._send_btn.setEnabled(False)
        self._status_lbl.setText("Отправка...")
        self._status_lbl.setStyleSheet(f"color:{P['text3']};font-size:12px;background:transparent;")
        self._send_w = _SendWorker(self._token, title, message, target)
        self._send_w.done.connect(self._on_sent)
        self._send_w.start()

    def _on_sent(self, ok: bool, msg: str):
        self._send_btn.setEnabled(True)
        if ok:
            self._status_lbl.setText("📣  Отправить")
            self._status_lbl.setStyleSheet(f"color:{P['green']};font-size:12px;background:transparent;")
            self._title_edit.clear()
            self._msg_edit.clear()
            self._load_history()
        else:
            self._status_lbl.setText(f"Ошибка: {msg}")
            self._status_lbl.setStyleSheet(f"color:{P['red']};font-size:12px;background:transparent;")

    def _load_history(self):
        self._refresh_btn.setEnabled(False)
        self._hist_loader = _HistoryLoader(self._token)
        self._hist_loader.done.connect(self._on_history)
        self._hist_loader.start()

    def _on_history(self, notifs: list):
        self._refresh_btn.setEnabled(True)
        self._table.setRowCount(0)
        for i, n in enumerate(notifs):
            self._table.insertRow(i)
            target_label = TARGET_LABELS.get(n.get("target", "all"), n.get("target", ""))
            for col, val in enumerate([
                str(n.get("id", "")),
                target_label,
                n.get("title", ""),
                n.get("message", ""),
                (n.get("created_at") or "")[:16],
            ]):
                item = QTableWidgetItem(val)
                self._table.setItem(i, col, item)

    def _publish_release(self):
        version = self._ver_edit.text().strip()
        url     = self._url_edit.text().strip()
        if not version:
            self._pub_status.setText("⚠ Укажите версию")
            return
        if not url:
            self._pub_status.setText("⚠ Укажите ссылку")
            return
        changelog = self._changelog_edit.toPlainText().strip()
        self._pub_btn.setEnabled(False)
        self._pub_status.setText("Публикация…")

        class _W(QThread):
            done = pyqtSignal(bool, str)

            def __init__(self, token, ver, dl_url, chlog):
                super().__init__()
                self._t, self._v, self._u, self._c = token, ver, dl_url, chlog

            def run(self):
                try:
                    from sync.client_sync import publish_app_release
                    r = publish_app_release(self._t, self._v, self._u, self._c)
                    if r.get("ok"):
                        self.done.emit(True, f"Версия {self._v} опубликована")
                    else:
                        self.done.emit(False, r.get("error", "Ошибка"))
                except Exception as e:
                    self.done.emit(False, str(e))

        self._pub_w = _W(self._token, version, url, changelog)
        self._pub_w.done.connect(self._on_release_done)
        self._pub_w.start()

    def _on_release_done(self, ok: bool, msg: str):
        self._pub_btn.setEnabled(True)
        color = P["green"] if ok else P["red"]
        self._pub_status.setText(msg)
        self._pub_status.setStyleSheet(f"color:{color};font-size:12px;background:transparent;")
        if ok:
            self._ver_edit.clear()
            self._url_edit.clear()
            self._changelog_edit.clear()
