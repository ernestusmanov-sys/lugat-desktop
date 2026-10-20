"""
Диалог настройки сервера и обновления словаря.
"""
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QFrame, QProgressBar,
    QMessageBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal


class UpdateWorker(QThread):
    progress = pyqtSignal(int)
    done     = pyqtSignal(bool, str)

    def run(self):
        try:
            from sync.client_sync import download_update
            ok, msg = download_update(progress_cb=self.progress.emit)
            self.done.emit(ok, msg)
        except Exception as e:
            self.done.emit(False, str(e))


class CheckWorker(QThread):
    done = pyqtSignal(bool, dict)

    def run(self):
        try:
            from sync.client_sync import check_for_updates
            has_update, info = check_for_updates()
            self.done.emit(has_update, info)
        except Exception as e:
            self.done.emit(False, {"error": str(e)})


class PingWorker(QThread):
    done = pyqtSignal(bool, str)

    def __init__(self, url: str):
        super().__init__()
        self.url = url

    def run(self):
        try:
            from sync.client_sync import ping_server
            ok, msg = ping_server(self.url)
            self.done.emit(ok, msg)
        except Exception as e:
            self.done.emit(False, str(e))


class UpdateDialog(QDialog):
    update_applied = pyqtSignal()   # испускается когда БД обновлена

    def __init__(self, parent=None, auto_check: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Обновление словаря")
        self.setMinimumSize(480, 340)
        self.setFixedWidth(500)
        self.setWindowFlags(
            Qt.Dialog | Qt.WindowCloseButtonHint
        )
        self._worker = None
        self._build()
        if auto_check:
            self._check()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Header
        hdr = QFrame()
        hdr.setStyleSheet("background: #79b8ff;")
        h_lay = QVBoxLayout(hdr)
        h_lay.setContentsMargins(20, 14, 20, 14)
        t = QLabel("🔄  Обновление словаря")
        t.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: bold;")
        h_lay.addWidget(t)
        L.addWidget(hdr)

        # Body
        body = QFrame()
        body.setStyleSheet("background: #1d232a;")
        b = QVBoxLayout(body)
        b.setContentsMargins(24, 20, 24, 20)
        b.setSpacing(14)

        # Сервер — URL зафиксирован, показываем как информацию
        from sync.client_sync import get_server_url
        srv_url = get_server_url() or "https://lugat-server.onrender.com"
        srv_frame = QFrame()
        srv_frame.setStyleSheet(
            "QFrame { background: #172a40; border: 1px solid #2f5a8a; border-radius: 6px; }"
        )
        srv_lay = QHBoxLayout(srv_frame)
        srv_lay.setContentsMargins(12, 8, 12, 8)
        srv_icon = QLabel("🌐")
        srv_icon.setStyleSheet("background: transparent; border: none; font-size: 16px;")
        srv_text = QLabel(srv_url)
        srv_text.setStyleSheet("color: #58a6ff; font-size: 12px; background: transparent; border: none;")
        srv_lay.addWidget(srv_icon)
        srv_lay.addWidget(srv_text, 1)
        b.addWidget(srv_frame)

        # Ping статус
        self.ping_label = QLabel("")
        self.ping_label.setStyleSheet("color: #8b98a5; font-size: 12px;")
        b.addWidget(self.ping_label)

        # Разделитель
        div = QFrame()
        div.setFrameShape(QFrame.HLine)
        div.setStyleSheet("color: #2d3640;")
        b.addWidget(div)

        # Статус версии
        self.version_label = QLabel("Нажмите «Проверить» для поиска обновлений")
        self.version_label.setStyleSheet("color: #8b98a5; font-size: 13px;")
        self.version_label.setWordWrap(True)
        b.addWidget(self.version_label)

        # Прогресс
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setStyleSheet("""
            QProgressBar {
                background: #15191e; border: none;
                border-radius: 4px; height: 10px;
                color: #e6edf3;
            }
            QProgressBar::chunk { background: #1f6feb; border-radius: 4px; }
        """)
        b.addWidget(self.progress)

        b.addStretch()
        L.addWidget(body, 1)

        # Footer
        footer = QFrame()
        footer.setStyleSheet("background: #15191e; border-top: 1px solid #2d3640;")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 12, 20, 12)
        f_lay.setSpacing(10)
        f_lay.addStretch()

        self.btn_check = QPushButton("🔍  Проверить обновления")
        self.btn_check.setMinimumHeight(36)
        self.btn_check.setStyleSheet("""
            QPushButton {
                background: #172a40; color: #58a6ff;
                border: 1px solid #2f5a8a; border-radius: 7px; padding: 0 16px;
            }
            QPushButton:hover { background: #172a40; }
        """)
        self.btn_check.clicked.connect(self._check)

        self.btn_update = QPushButton("⬇  Обновить словарь")
        self.btn_update.setMinimumHeight(36)
        self.btn_update.setEnabled(False)
        self.btn_update.setStyleSheet("""
            QPushButton {
                background: #1f6feb; color: #ffffff; border: none;
                border-radius: 7px; padding: 0 18px; font-weight: bold;
            }
            QPushButton:hover { background: #58a6ff; }
            QPushButton:disabled { background: #2d3640; color: #8b98a5; }
        """)
        self.btn_update.clicked.connect(self._download)

        btn_close = QPushButton("Закрыть")
        btn_close.setMinimumHeight(36)
        btn_close.setStyleSheet("""
            QPushButton {
                background: #1d232a; color: #e6edf3;
                border: 1px solid #3a4550; border-radius: 7px; padding: 0 16px;
            }
            QPushButton:hover { background: #2a323c; }
        """)
        btn_close.clicked.connect(self.reject)

        f_lay.addWidget(self.btn_check)
        f_lay.addWidget(self.btn_update)
        f_lay.addWidget(btn_close)
        L.addWidget(footer)

        # URL зафиксирован в sync_config.json

    def _check(self):
        self.btn_check.setEnabled(False)
        self.btn_update.setEnabled(False)
        self.version_label.setText("Проверяем обновления...")
        self.version_label.setStyleSheet("color: #8b98a5; font-size: 13px;")

        self._worker = CheckWorker()
        self._worker.done.connect(self._on_check_done)
        self._worker.start()

    def _on_check_done(self, has_update: bool, info: dict):
        self.btn_check.setEnabled(True)

        if "error" in info:
            self.version_label.setStyleSheet("color: #f47067; font-size: 13px;")
            self.version_label.setText(f"Ошибка: {info['error']}")
            return

        version    = info.get("version",     "—")
        words      = info.get("words_count", "—")
        released   = str(info.get("released_at", ""))[:10]

        if has_update:
            self.version_label.setStyleSheet("color: #e3b341; font-size: 13px;")
            self.version_label.setText(
                f"⬆  Доступна новая версия словаря!\n"
                f"   Версия: {version}  •  Слов: {words:,}  •  Дата: {released}"
                if isinstance(words, int) else
                f"⬆  Доступна новая версия {version} (от {released})"
            )
            self.btn_update.setEnabled(True)
        else:
            self.version_label.setStyleSheet("color: #3fb950; font-size: 13px;")
            self.version_label.setText(
                f"✓  Словарь актуален\n"
                f"   Версия: {version}  •  Слов: {words:,}" if isinstance(words, int)
                else f"✓  Словарь актуален (версия {version})"
            )

    def _download(self):
        self.btn_update.setEnabled(False)
        self.btn_check.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.version_label.setText("Загружаем обновление...")
        self.version_label.setStyleSheet("color: #58a6ff; font-size: 13px;")

        self._worker = UpdateWorker()
        self._worker.progress.connect(self.progress.setValue)
        self._worker.done.connect(self._on_update_done)
        self._worker.start()

    def _on_update_done(self, ok: bool, msg: str):
        self.progress.setVisible(False)
        self.btn_check.setEnabled(True)

        if ok:
            self.version_label.setStyleSheet("color: #3fb950; font-size: 13px;")
            self.version_label.setText(f"✓  {msg}")
            self.update_applied.emit()
            QMessageBox.information(
                self, "Словарь обновлён",
                f"✅ {msg}\n\nПерезапустите приложение для применения изменений."
            )
        else:
            self.btn_update.setEnabled(True)
            self.version_label.setStyleSheet("color: #f47067; font-size: 13px;")
            self.version_label.setText(f"✗  {msg}")
