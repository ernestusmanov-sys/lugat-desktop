"""Вкладка чата поддержки в админпанели."""
import json
import uuid
from pathlib import Path
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QScrollArea, QFrame,
    QLabel, QTextEdit, QPushButton, QLineEdit,
    QSizePolicy, QAbstractItemView
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QColor, QFont

ROOT = Path(__file__).parent.parent.parent
CONFIG_PATH = ROOT / "data" / "sync_config.json"
API_BASE = "https://lugat-server.onrender.com"

C = {
    "bg":         "#15191e",
    "white":      "#1d232a",
    "border":     "#2d3640",
    "accent":     "#2bb3a3",
    "accent_bg":  "#172a40",
    "amber":      "#2bb3a3",
    "amber_bg":   "#16352f",
    "text":       "#e6edf3",
    "text2":      "#8b98a5",
    "text3":      "#8b98a5",
    "bubble_admin": "#1f8f82",
    "bubble_usr":   "#1d232a",
    "unread":     "#f47067",
    "sel":        "#172a40",
    "hover":      "#15191e",
}


class _FetchConvsWorker(QThread):
    """Загружает список всех диалогов через admin endpoint."""
    done = pyqtSignal(list)

    def __init__(self, admin_token: str):
        super().__init__()
        self._token = admin_token

    def run(self):
        try:
            from urllib.request import urlopen, Request
            req = Request(
                f"{API_BASE}/api/chat/conversations",
                headers={"User-Agent": "Lugat/1.0",
                         "X-Admin-Token": self._token}
            )
            with urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, dict):
                    self.done.emit(data.get("conversations", []))
                    return
        except Exception:
            pass
        self.done.emit([])


class _LoadMsgsWorker(QThread):
    """Загружает сообщения конкретного пользователя."""
    done = pyqtSignal(str, list)  # device_id, messages

    def __init__(self, device_id: str, admin_token: str):
        super().__init__()
        self._device_id = device_id
        self._token = admin_token

    def run(self):
        try:
            from urllib.request import urlopen, Request
            url = f"{API_BASE}/api/chat?device_id={self._device_id}"
            req = Request(url, headers={"User-Agent": "Lugat/1.0",
                                        "X-Admin-Token": self._token})
            with urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, dict):
                    self.done.emit(self._device_id, data.get("messages", []))
                    return
        except Exception:
            pass
        self.done.emit(self._device_id, [])


class _SendWorker(QThread):
    """Отправляет ответ администратора через /api/chat/reply."""
    done = pyqtSignal(bool)

    def __init__(self, text: str, user_device_id: str, admin_token: str, author: str):
        super().__init__()
        self._text = text
        self._device_id = user_device_id
        self._token = admin_token
        self._author = author

    def run(self):
        try:
            from urllib.request import urlopen, Request
            body = json.dumps(
                {"message": self._text, "device_id": self._device_id,
                 "author": self._author},
                ensure_ascii=False
            ).encode("utf-8")
            req = Request(
                f"{API_BASE}/api/chat/reply",
                data=body,
                headers={"Content-Type": "application/json",
                         "User-Agent": "Lugat/1.0",
                         "X-Admin-Token": self._token},
                method="POST"
            )
            with urlopen(req, timeout=12) as resp:
                self.done.emit(resp.status in (200, 201))
                return
        except Exception:
            pass
        self.done.emit(False)


class _Bubble(QFrame):
    def __init__(self, text: str, author: str, time: str,
                 sender: str, parent=None):
        super().__init__(parent)
        is_admin = sender == "admin"

        outer = QHBoxLayout(self)
        outer.setContentsMargins(8, 2, 8, 2)
        outer.setSpacing(0)

        bubble = QFrame()
        bubble.setMaximumWidth(560)

        if is_admin:
            bubble.setStyleSheet(
                f"QFrame {{ background: {C['bubble_admin']}; border-radius: 14px;"
                f" border-bottom-right-radius: 4px; }}"
            )
        else:
            bubble.setStyleSheet(
                f"QFrame {{ background: {C['bubble_usr']}; border-radius: 14px;"
                f" border-bottom-left-radius: 4px;"
                f" border: 1px solid {C['border']}; }}"
            )

        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(12, 8, 12, 6)
        bl.setSpacing(2)

        if not is_admin and author:
            al = QLabel(author)
            al.setStyleSheet(
                f"color: {C['amber']}; font-size: 11px; font-weight: 700;"
                f" background: transparent; border: none;"
            )
            bl.addWidget(al)

        tl = QLabel(text)
        tl.setWordWrap(True)
        tl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        txt_color = "#ffffff" if is_admin else C["text"]
        tl.setStyleSheet(
            f"color: {txt_color}; font-size: 13px;"
            f" background: transparent; border: none;"
        )
        bl.addWidget(tl)

        if time:
            tl2 = QLabel(time)
            tl2.setAlignment(Qt.AlignRight)
            alpha = "rgba(255,255,255,0.65)" if is_admin else C["text3"]
            tl2.setStyleSheet(
                f"color: {alpha}; font-size: 10px;"
                f" background: transparent; border: none;"
            )
            bl.addWidget(tl2)

        if is_admin:
            outer.addStretch()
            outer.addWidget(bubble)
        else:
            outer.addWidget(bubble)
            outer.addStretch()


def _load_config_token() -> str:
    """Берём admin_token из sync_config.json — он используется как X-Admin-Token."""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return cfg.get("admin_token", "")
    except Exception:
        return ""


class ChatAdminTab(QWidget):
    def __init__(self, admin_token: str = "", admin_name: str = "Редакторы",
                 parent=None):
        super().__init__(parent)
        # X-Admin-Token — это токен из конфига (data/sync_config.json), не сессионный токен
        self._token = _load_config_token() or admin_token
        self._author_name = admin_name
        self._conversations: list = []
        self._current_device_id: str = ""
        self._fetch_worker = None
        self._load_msgs_worker = None
        self._send_worker = None
        self._build()

        self._timer = QTimer(self)
        self._timer.setInterval(15_000)
        self._timer.timeout.connect(self._fetch_conversations)
        self._timer.start()
        self._fetch_conversations()

    def reload(self):
        self._fetch_conversations()

    def _build(self):
        self.setStyleSheet(f"background: {C['bg']};")
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setStyleSheet(
            f"QSplitter::handle {{ background: {C['border']}; width: 1px; }}"
        )

        # ── Левая панель: список диалогов ─────────────────────────────────
        left = QWidget()
        left.setStyleSheet(f"background: {C['white']};")
        left.setFixedWidth(240)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)

        lhdr = QLabel("  Диалоги")
        lhdr.setFixedHeight(44)
        lhdr.setStyleSheet(
            f"background: {C['white']}; color: {C['text']};"
            f" font-size: 13px; font-weight: 700;"
            f" border-bottom: 1px solid {C['border']};"
        )
        ll.addWidget(lhdr)

        self._conv_list = QListWidget()
        self._conv_list.setStyleSheet(
            f"QListWidget {{ background: {C['white']}; border: none; outline: none; }}"
            f"QListWidget::item {{ padding: 10px 14px;"
            f" border-bottom: 1px solid {C['border']}; color: {C['text']}; }}"
            f"QListWidget::item:selected {{ background: {C['sel']};"
            f" color: {C['accent']}; border-left: 3px solid {C['accent']}; }}"
            f"QListWidget::item:hover:!selected {{ background: {C['hover']}; }}"
        )
        self._conv_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self._conv_list.currentRowChanged.connect(self._on_conv_changed)
        ll.addWidget(self._conv_list, 1)

        splitter.addWidget(left)

        # ── Правая панель: переписка + поле ввода ─────────────────────────
        right = QWidget()
        right.setStyleSheet(f"background: {C['bg']};")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)

        self._chat_hdr = QLabel("  Выберите диалог")
        self._chat_hdr.setFixedHeight(44)
        self._chat_hdr.setStyleSheet(
            f"background: {C['white']}; color: {C['text']};"
            f" font-size: 13px; font-weight: 600;"
            f" border-bottom: 1px solid {C['border']}; padding-left: 16px;"
        )
        rl.addWidget(self._chat_hdr)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(12, 6, 12, 4)
        self._refresh_btn = QPushButton("⟳  Обновить")
        self._refresh_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_btn.setFixedHeight(28)
        self._refresh_btn.setStyleSheet(
            f"QPushButton {{ background: {C['bg']}; color: {C['text2']};"
            f" border: 1px solid {C['border']}; border-radius: 6px;"
            f" padding: 0 12px; font-size: 11px; }}"
            f"QPushButton:hover {{ background: {C['accent_bg']}; color: {C['accent']}; }}"
        )
        self._refresh_btn.clicked.connect(self._reload_current)
        btn_row.addStretch()
        btn_row.addWidget(self._refresh_btn)
        rl.addLayout(btn_row)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setStyleSheet(f"background: {C['bg']};")
        self._scroll.verticalScrollBar().setStyleSheet(
            "QScrollBar:vertical { width: 6px; background: transparent; }"
            f"QScrollBar::handle:vertical {{ background: {C['border']};"
            f" border-radius: 3px; }}"
        )

        self._msgs_widget = QWidget()
        self._msgs_widget.setStyleSheet(f"background: {C['bg']};")
        self._msgs_layout = QVBoxLayout(self._msgs_widget)
        self._msgs_layout.setContentsMargins(0, 12, 0, 12)
        self._msgs_layout.setSpacing(4)
        self._msgs_layout.addStretch()
        self._scroll.setWidget(self._msgs_widget)
        rl.addWidget(self._scroll, 1)

        self._status_lbl = QLabel("")
        self._status_lbl.setAlignment(Qt.AlignCenter)
        self._status_lbl.setStyleSheet(
            f"color: {C['text3']}; font-size: 11px; padding: 3px;"
            f" background: {C['bg']}; border-top: 1px solid {C['border']};"
        )
        self._status_lbl.setVisible(False)
        rl.addWidget(self._status_lbl)

        inp_frame = QFrame()
        inp_frame.setStyleSheet(
            f"background: {C['white']}; border-top: 2px solid {C['border']};"
        )
        il = QHBoxLayout(inp_frame)
        il.setContentsMargins(14, 10, 14, 10)
        il.setSpacing(10)

        self._author_edit = QLineEdit(self._author_name)
        self._author_edit.setPlaceholderText("Имя отправителя")
        self._author_edit.setFixedWidth(140)
        self._author_edit.setFixedHeight(38)
        self._author_edit.setStyleSheet(
            f"QLineEdit {{ background: {C['bg']}; border: 1.5px solid {C['border']};"
            f" border-radius: 8px; padding: 0 10px; font-size: 12px;"
            f" color: {C['text']}; }}"
            f"QLineEdit:focus {{ border-color: {C['accent']}; }}"
        )
        il.addWidget(self._author_edit)

        self._input = QTextEdit()
        self._input.setPlaceholderText("Ответить пользователю...")
        self._input.setFixedHeight(38)
        self._input.setStyleSheet(
            f"QTextEdit {{ background: {C['bg']}; border: 1.5px solid {C['border']};"
            f" border-radius: 8px; padding: 8px 14px; font-size: 13px;"
            f" color: {C['text']}; }}"
            f"QTextEdit:focus {{ border-color: {C['accent']}; background: {C['white']}; }}"
        )
        il.addWidget(self._input, 1)

        self._send_btn = QPushButton("Отправить")
        self._send_btn.setCursor(Qt.PointingHandCursor)
        self._send_btn.setFixedHeight(38)
        self._send_btn.setStyleSheet(
            f"QPushButton {{ background: {C['accent']}; color: #ffffff;"
            f" border: none; border-radius: 10px; padding: 0 20px;"
            f" font-size: 13px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: #1f8f82; }}"
            f"QPushButton:disabled {{ background: {C['border']};"
            f" color: {C['text3']}; }}"
        )
        self._send_btn.clicked.connect(self._send)
        il.addWidget(self._send_btn)

        rl.addWidget(inp_frame)
        splitter.addWidget(right)
        splitter.setSizes([240, 700])

        L.addWidget(splitter, 1)

    # ── Загрузка диалогов ─────────────────────────────────────────────────────

    def _fetch_conversations(self):
        if self._fetch_worker and self._fetch_worker.isRunning():
            return
        self._fetch_worker = _FetchConvsWorker(self._token)
        self._fetch_worker.done.connect(self._on_convs_fetched)
        self._fetch_worker.start()

    def _on_convs_fetched(self, conversations: list):
        self._conversations = conversations
        self._rebuild_list(conversations)

    def _rebuild_list(self, conversations: list):
        current_did = self._current_device_id
        self._conv_list.clear()

        for conv in conversations:
            did = conv.get("device_id", "")
            last_msg = conv.get("last_message", "")
            unread = conv.get("unread", 0)
            label = did[:12] + "…" if len(did) > 12 else did
            preview = last_msg[:32] + ("…" if len(last_msg) > 32 else "")
            unread_str = f" [{unread}]" if unread else ""
            item = QListWidgetItem(f"{label}{unread_str}\n{preview}")
            item.setData(Qt.UserRole, did)
            f = item.font()
            f.setPointSize(10)
            if unread:
                f.setBold(True)
            item.setFont(f)
            self._conv_list.addItem(item)

        if current_did:
            for i in range(self._conv_list.count()):
                if self._conv_list.item(i).data(Qt.UserRole) == current_did:
                    self._conv_list.setCurrentRow(i)
                    return
        if self._conv_list.count() > 0:
            self._conv_list.setCurrentRow(0)

    def _on_conv_changed(self, row: int):
        if row < 0:
            return
        item = self._conv_list.item(row)
        if not item:
            return
        did = item.data(Qt.UserRole)
        self._current_device_id = did
        self._chat_hdr.setText(f"  Диалог: {did}")
        self._load_msgs(did)

    def _reload_current(self):
        if self._current_device_id:
            self._load_msgs(self._current_device_id)
        else:
            self._fetch_conversations()

    def _load_msgs(self, device_id: str):
        if self._load_msgs_worker and self._load_msgs_worker.isRunning():
            return
        self._load_msgs_worker = _LoadMsgsWorker(device_id, self._token)
        self._load_msgs_worker.done.connect(self._on_msgs_loaded)
        self._load_msgs_worker.start()

    def _on_msgs_loaded(self, device_id: str, messages: list):
        if device_id != self._current_device_id:
            return
        self._render_messages(messages)

    def _render_messages(self, messages: list):
        while self._msgs_layout.count() > 1:
            item = self._msgs_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not messages:
            lbl = QLabel("Нет сообщений")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(f"color: {C['text3']}; font-size: 13px;")
            self._msgs_layout.insertWidget(0, lbl)
        else:
            for i, m in enumerate(messages):
                text   = m.get("message", "")
                author = m.get("author", "")
                time   = m.get("created_at", "")
                sender = m.get("sender", "user")
                bubble = _Bubble(text, author, time, sender)
                self._msgs_layout.insertWidget(i, bubble)

        QTimer.singleShot(60, lambda: self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()
        ))

    # ── Отправка ──────────────────────────────────────────────────────────────

    def _send(self):
        text = self._input.toPlainText().strip()
        if not text:
            return
        if not self._current_device_id:
            self._set_status("Выберите диалог для ответа")
            return
        if self._send_worker and self._send_worker.isRunning():
            return

        author = self._author_edit.text().strip() or "Редакторы"
        self._input.clear()
        self._input.setEnabled(False)
        self._send_btn.setEnabled(False)
        self._set_status("Отправка...")

        self._send_worker = _SendWorker(
            text, self._current_device_id, self._token, author
        )
        self._send_worker.done.connect(self._on_sent)
        self._send_worker.start()

    def _on_sent(self, ok: bool):
        self._input.setEnabled(True)
        self._send_btn.setEnabled(True)
        if ok:
            self._set_status("")
            self._load_msgs(self._current_device_id)
        else:
            self._set_status("Ошибка отправки. Проверьте соединение.")

    def _set_status(self, text: str):
        if text:
            self._status_lbl.setText(text)
            self._status_lbl.setVisible(True)
        else:
            self._status_lbl.setVisible(False)
