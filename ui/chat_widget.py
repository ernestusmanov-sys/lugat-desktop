"""Виджет чата поддержки."""
import uuid
import json
from pathlib import Path

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea,
    QLabel, QLineEdit, QPushButton, QFrame, QSizePolicy
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QSize
from PyQt5.QtGui import QColor, QPalette, QFont

ROOT = Path(__file__).parent.parent
CONFIG_PATH = ROOT / "data" / "sync_config.json"

P = {
    "accent":    "#2bb3a3",
    "accent_bg": "#16352f",
    "white":     "#1d232a",
    "bg":        "#15191e",
    "bg2":       "#222932",
    "border":    "#2d3640",
    "text":      "#e6edf3",
    "text2":     "#c3cdd6",
    "text3":     "#8b98a5",
    "bubble_me": "#1f8f82",
    "bubble_other": "#1d232a",
}


def _get_or_create_device_id() -> str:
    try:
        cfg = {}
        if CONFIG_PATH.exists():
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if "device_id" not in cfg:
            cfg["device_id"] = uuid.uuid4().hex
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(
                json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return cfg["device_id"]
    except Exception:
        return uuid.uuid4().hex


class _LoadWorker(QThread):
    done = pyqtSignal(list)

    def __init__(self, device_id: str):
        super().__init__()
        self._device_id = device_id

    def run(self):
        try:
            from urllib.request import urlopen, Request
            url = f"https://lugat-server.onrender.com/api/chat?device_id={self._device_id}"
            req = Request(url, headers={"User-Agent": "Lugat/1.0"})
            with urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, dict):
                    self.done.emit(data.get("messages", []))
                    return
        except Exception:
            pass
        self.done.emit([])


class _SendWorker(QThread):
    done = pyqtSignal(bool)

    def __init__(self, text: str, device_id: str):
        super().__init__()
        self._text = text
        self._device_id = device_id

    def run(self):
        try:
            from urllib.request import urlopen, Request
            body = json.dumps(
                {"message": self._text, "device_id": self._device_id},
                ensure_ascii=False
            ).encode("utf-8")
            req = Request(
                "https://lugat-server.onrender.com/api/chat",
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "Lugat/1.0"},
                method="POST"
            )
            with urlopen(req, timeout=12) as resp:
                self.done.emit(resp.status in (200, 201))
                return
        except Exception:
            pass
        self.done.emit(False)


class _Bubble(QFrame):
    """Один пузырь сообщения."""

    def __init__(self, text: str, author: str, time: str,
                 is_mine: bool, parent=None):
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(8, 2, 8, 2)
        outer.setSpacing(0)

        bubble = QFrame()
        bubble.setMaximumWidth(520)

        if is_mine:
            bubble.setStyleSheet(
                f"QFrame {{ background: {P['bubble_me']}; border-radius: 14px;"
                f" border-bottom-right-radius: 4px; }}"
            )
        else:
            bubble.setStyleSheet(
                f"QFrame {{ background: {P['bubble_other']};"
                f" border-radius: 14px; border-bottom-left-radius: 4px;"
                f" border: 1px solid {P['border']}; }}"
            )

        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(12, 8, 12, 6)
        bl.setSpacing(2)

        if not is_mine and author:
            al = QLabel(author)
            al.setStyleSheet(
                f"color: {P['accent']}; font-size: 11px; font-weight: 700;"
                f" background: transparent; border: none;"
            )
            bl.addWidget(al)

        tl = QLabel(text)
        tl.setWordWrap(True)
        tl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        tl.setStyleSheet(
            f"color: {'#ffffff' if is_mine else P['text']};"
            f" font-size: 13px; background: transparent; border: none;"
        )
        bl.addWidget(tl)

        if time:
            ttml = QLabel(time)
            ttml.setAlignment(Qt.AlignRight)
            ttml.setStyleSheet(
                f"color: {'rgba(255,255,255,0.65)' if is_mine else P['text3']};"
                f" font-size: 10px; background: transparent; border: none;"
            )
            bl.addWidget(ttml)

        if is_mine:
            outer.addStretch()
            outer.addWidget(bubble)
        else:
            outer.addWidget(bubble)
            outer.addStretch()


class ChatWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._device_id = _get_or_create_device_id()
        self._messages: list = []
        self._load_worker = None
        self._send_worker = None
        self._build()

        self._timer = QTimer(self)
        self._timer.setInterval(15_000)
        self._timer.timeout.connect(self._load)
        self._timer.start()

        self._load()

    def reload(self):
        self._load()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # ── Заголовок ─────────────────────────────────────────────────────────
        hdr = QFrame()
        hdr.setStyleSheet(
            f"background: {P['white']};"
            f" border-bottom: 1px solid {P['border']};"
        )
        hdr.setFixedHeight(52)
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(20, 0, 16, 0)

        title = QLabel("💬  Чат с поддержкой")
        title.setStyleSheet(
            f"color: {P['text']}; font-size: 15px; font-weight: 700;"
            f" background: transparent;"
        )
        hl.addWidget(title)
        hl.addStretch()

        self._refresh_btn = QPushButton("⟳  Обновить")
        self._refresh_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_btn.setFixedHeight(32)
        self._refresh_btn.setStyleSheet(
            f"QPushButton {{ background: {P['bg2']}; color: {P['text2']};"
            f" border: 1px solid {P['border']}; border-radius: 8px;"
            f" padding: 0 14px; font-size: 12px; }}"
            f"QPushButton:hover {{ background: {P['accent_bg']}; color: {P['accent']}; }}"
        )
        self._refresh_btn.clicked.connect(self._load)
        hl.addWidget(self._refresh_btn)

        L.addWidget(hdr)

        # ── Область сообщений ─────────────────────────────────────────────────
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setStyleSheet(f"background: {P['bg']};")
        self._scroll.verticalScrollBar().setStyleSheet(
            "QScrollBar:vertical { width: 6px; background: transparent; }"
            f"QScrollBar::handle:vertical {{ background: {P['border']}; border-radius: 3px; }}"
        )

        self._msgs_widget = QWidget()
        self._msgs_widget.setStyleSheet(f"background: {P['bg']};")
        self._msgs_layout = QVBoxLayout(self._msgs_widget)
        self._msgs_layout.setContentsMargins(0, 12, 0, 12)
        self._msgs_layout.setSpacing(4)
        self._msgs_layout.addStretch()

        self._scroll.setWidget(self._msgs_widget)
        L.addWidget(self._scroll, 1)

        # ── Статус ────────────────────────────────────────────────────────────
        self._status_lbl = QLabel("")
        self._status_lbl.setAlignment(Qt.AlignCenter)
        self._status_lbl.setStyleSheet(
            f"color: {P['text3']}; font-size: 11px; padding: 4px;"
            f" background: {P['bg2']}; border-top: 1px solid {P['border']};"
        )
        self._status_lbl.setVisible(False)
        L.addWidget(self._status_lbl)

        # ── Поле ввода ────────────────────────────────────────────────────────
        inp_frame = QFrame()
        inp_frame.setStyleSheet(
            f"background: {P['white']};"
            f" border-top: 2px solid {P['border']};"
        )
        il = QHBoxLayout(inp_frame)
        il.setContentsMargins(14, 10, 14, 10)
        il.setSpacing(10)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Напишите сообщение...")
        self._input.setMinimumHeight(40)
        self._input.setStyleSheet(
            f"QLineEdit {{ background: {P['bg']}; border: 1.5px solid {P['border']};"
            f" border-radius: 20px; padding: 0 16px; font-size: 13px; color: {P['text']}; }}"
            f"QLineEdit:focus {{ border-color: {P['accent']}; background: {P['white']}; }}"
        )
        self._input.returnPressed.connect(self._send)
        il.addWidget(self._input, 1)

        self._send_btn = QPushButton("Отправить")
        self._send_btn.setCursor(Qt.PointingHandCursor)
        self._send_btn.setFixedHeight(40)
        self._send_btn.setStyleSheet(
            f"QPushButton {{ background: {P['accent']}; color: #ffffff;"
            f" border: none; border-radius: 20px; padding: 0 24px;"
            f" font-size: 13px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: #26a294; }}"
            f"QPushButton:disabled {{ background: {P['border']}; color: {P['text3']}; }}"
        )
        self._send_btn.clicked.connect(self._send)
        il.addWidget(self._send_btn)

        L.addWidget(inp_frame)

    # ── Логика ────────────────────────────────────────────────────────────────

    def _load(self):
        if self._load_worker and self._load_worker.isRunning():
            return
        self._load_worker = _LoadWorker(self._device_id)
        self._load_worker.done.connect(self._on_loaded)
        self._load_worker.start()

    def _on_loaded(self, messages: list):
        if messages == self._messages:
            return
        self._messages = messages
        self._render()

    def _render(self):
        # Очищаем старые пузыри (кроме финального stretch)
        while self._msgs_layout.count() > 1:
            item = self._msgs_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self._messages:
            empty = QLabel("Сообщений пока нет.\nНапишите нам — мы ответим.")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                f"color: {P['text3']}; font-size: 13px; background: transparent;"
            )
            self._msgs_layout.insertWidget(0, empty)
        else:
            for i, m in enumerate(self._messages):
                text   = m.get("message", "")
                author = m.get("author", "")
                time   = m.get("created_at", "")
                is_mine = m.get("sender", "user") == "user"
                bubble = _Bubble(text, author, time, is_mine)
                self._msgs_layout.insertWidget(i, bubble)

        # Прокрутка вниз
        QTimer.singleShot(50, lambda: self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()
        ))

    def _send(self):
        text = self._input.text().strip()
        if not text:
            return
        if self._send_worker and self._send_worker.isRunning():
            return

        self._input.clear()
        self._input.setEnabled(False)
        self._send_btn.setEnabled(False)
        self._set_status("Отправка...")

        self._send_worker = _SendWorker(text, self._device_id)
        self._send_worker.done.connect(self._on_sent)
        self._send_worker.start()

    def _on_sent(self, ok: bool):
        self._input.setEnabled(True)
        self._send_btn.setEnabled(True)
        if ok:
            self._set_status("")
            self._load()
        else:
            self._set_status("Ошибка отправки. Проверьте соединение.")

    def _set_status(self, text: str):
        if text:
            self._status_lbl.setText(text)
            self._status_lbl.setVisible(True)
        else:
            self._status_lbl.setVisible(False)
