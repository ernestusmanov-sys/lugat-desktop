import os
from pathlib import Path
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QProgressBar, QTextEdit,
    QFileDialog, QTabWidget, QSizePolicy, QScrollArea
)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QDragEnterEvent, QDropEvent

from database.db_manager import DatabaseManager
from importers.xlsx_importer import import_xlsx
from importers.docx_importer import import_docx
from typing import Optional


# ── Фоновый поток импорта ─────────────────────────────────────────────────────

class ImportWorker(QThread):
    progress = pyqtSignal(int, int)
    log_line = pyqtSignal(str)
    finished = pyqtSignal(int, int, int)

    def __init__(
        self,
        db: DatabaseManager,
        filepath: str,
        file_type: str,
        direction: str,          # "ct_ru" или "ru_ct"
    ):
        super().__init__()
        self.db        = db
        self.filepath  = filepath
        self.file_type = file_type
        self.direction = direction

    def run(self):
        name = Path(self.filepath).name
        dir_label = "КТ→РУ" if self.direction == "ct_ru" else "РУ→КТ"
        self.log_line.emit(f"📂 Файл: {name}")
        self.log_line.emit(f"🔄 Направление: {dir_label}")
        self.log_line.emit("─" * 44)

        try:
            if self.file_type == "xlsx":
                words, errors = import_xlsx(
                    self.filepath,
                    direction=self.direction,
                    progress_cb=lambda c, t: self.progress.emit(c, t),
                )
            else:
                words, errors = import_docx(
                    self.filepath,
                    direction=self.direction,
                    progress_cb=lambda c, t: self.progress.emit(c, t),
                )
        except Exception as e:
            self.log_line.emit(f"❌ Ошибка чтения файла: {e}")
            self.finished.emit(0, 0, 1)
            return

        self.log_line.emit(f"✅ Прочитано строк: {len(words):,}")

        if errors:
            shown = min(len(errors), 15)
            for err in errors[:shown]:
                self.log_line.emit(f"  ⚠  {err}")
            if len(errors) > shown:
                self.log_line.emit(f"  ... и ещё {len(errors) - shown} предупреждений")

        self.log_line.emit("💾 Записываем в базу данных...")

        # Сначала создаём запись импорта, чтобы получить import_id для снимков
        import_id = self.db.create_import_record(name, self.file_type, direction=self.direction)
        added, updated, failed = self.db.bulk_insert(words, import_id=import_id, direction=self.direction)
        self.db.rebuild_fts()
        self.db.finish_import_record(import_id, added, updated, failed)

        self.log_line.emit("─" * 44)
        self.log_line.emit(f"✅ Добавлено новых слов: {added:,}")
        self.log_line.emit(f"🔄 Обновлено существующих: {updated:,}")
        if failed:
            self.log_line.emit(f"❌ Пропущено (ошибки): {failed:,}")
        self.log_line.emit("✔  Импорт завершён!")
        self.finished.emit(added, updated, failed)


# ── Зона перетаскивания файла ────────────────────────────────────────────────

class DropZone(QFrame):
    file_dropped = pyqtSignal(str)

    _STYLE_IDLE = """
        QFrame {
            background: #15191e;
            border: 2px dashed #2f5a8a;
            border-radius: 12px;
        }
        QFrame:hover {
            background: #16352f;
            border-color: #2bb3a3;
        }
    """
    _STYLE_OVER = """
        QFrame {
            background: #16352f;
            border: 2px solid #2bb3a3;
            border-radius: 12px;
        }
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumHeight(130)
        self.setStyleSheet(self._STYLE_IDLE)
        self.setCursor(Qt.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(6)

        for text, style in [
            ("📥", "font-size:28px; background:transparent; border:none;"),
            ("Перетащите файл сюда или нажмите", "color:#2bb3a3; font-size:13px; font-weight:bold; background:transparent; border:none;"),
            (".xlsx  •  .xls  •  .docx", "color:#8b98a5; font-size:11px; background:transparent; border:none;"),
        ]:
            lbl = QLabel(text)
            lbl.setStyleSheet(style)
            lbl.setAlignment(Qt.AlignCenter)
            lay.addWidget(lbl)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            f = event.mimeData().urls()[0].toLocalFile()
            if f.lower().endswith((".xlsx", ".xls", ".docx")):
                event.acceptProposedAction()
                self.setStyleSheet(self._STYLE_OVER)

    def dragLeaveEvent(self, event):
        self.setStyleSheet(self._STYLE_IDLE)

    def dropEvent(self, event: QDropEvent):
        f = event.mimeData().urls()[0].toLocalFile()
        self.setStyleSheet(self._STYLE_IDLE)
        self.file_dropped.emit(f)

    def mousePressEvent(self, event):
        self.file_dropped.emit("")   # пустая строка → открыть диалог


# ── Панель одного направления импорта ────────────────────────────────────────

class DirectionPane(QWidget):
    """
    Одна вкладка импорта (КТ→РУ или РУ→КТ).
    Содержит: описание, drop-зону, прогресс, лог, кнопку старта.
    """
    import_done = pyqtSignal(int, int, int)

    def __init__(self, db: DatabaseManager, direction: str, parent=None):
        super().__init__(parent)
        self.db        = db
        self.direction = direction      # "ct_ru" или "ru_ct"
        self._filepath = ""
        self._worker: Optional[ImportWorker] = None
        self._build()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(20, 16, 20, 16)
        L.setSpacing(12)

        # ── Описание ──────────────────────────────────────────────────────────
        if self.direction == "ct_ru":
            col1, col2 = "Крымскотатарский", "Русский"
            hint_color = "#2bb3a3"
            badge_text = "КТ → РУ"
            badge_bg   = "#16352f"
            badge_fg   = "#2bb3a3"
        else:
            col1, col2 = "Русский", "Крымскотатарский"
            hint_color = "#2bb3a3"
            badge_text = "РУ → КТ"
            badge_bg   = "#16352f"
            badge_fg   = "#2bb3a3"

        # Бейдж направления
        badge = QLabel(f"  {badge_text}  ")
        badge.setStyleSheet(
            f"background:{badge_bg}; color:{badge_fg}; font-weight:bold;"
            f"font-size:13px; border-radius:8px; padding:4px 10px;"
        )
        badge.setFixedHeight(30)
        badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        badge_row = QHBoxLayout()
        badge_row.addWidget(badge)
        badge_row.addStretch()
        L.addLayout(badge_row)

        # Описание колонок
        desc = QLabel(
            f"<b>Колонка 1</b> — {col1}&nbsp;&nbsp;|&nbsp;&nbsp;"
            f"<b>Колонка 2</b> — {col2}<br>"
            f"<span style='color:#8b98a5; font-size:11px;'>"
            f"Если файл содержит заголовки (крымскотатарский, русский и т.д.) — "
            f"колонки определятся автоматически.</span>"
        )
        desc.setTextFormat(Qt.RichText)
        desc.setWordWrap(True)
        desc.setStyleSheet("color:#c3cdd6; font-size:12px; line-height:1.6;")
        L.addWidget(desc)

        # Правила формата
        fmt_frame = QFrame()
        fmt_frame.setStyleSheet(
            f"QFrame {{ background:#15191e; border-left:3px solid {hint_color};"
            f"border-radius:0 6px 6px 0; padding:2px; }}"
        )
        fmt_lay = QVBoxLayout(fmt_frame)
        fmt_lay.setContentsMargins(12, 8, 12, 8)
        fmt_lay.setSpacing(2)

        rules = [
            f"Excel: строка заголовка не обязательна. Кол.1={col1}, Кол.2={col2}",
            "Word таблица: аналогично Excel",
            f"Word абзацы: «{col1} — {col2}» (разделитель — тире или дефис)",
        ]
        for r in rules:
            rl = QLabel(f"• {r}")
            rl.setStyleSheet(f"color:{hint_color}; font-size:11px; background:transparent;")
            rl.setWordWrap(True)
            fmt_lay.addWidget(rl)
        L.addWidget(fmt_frame)

        # ── Drop зона ─────────────────────────────────────────────────────────
        self.drop_zone = DropZone()
        self.drop_zone.file_dropped.connect(self._on_drop)
        L.addWidget(self.drop_zone)

        # Строка файла
        file_row = QHBoxLayout()
        self.file_label = QLabel("Файл не выбран")
        self.file_label.setStyleSheet("color:#8b98a5; font-size:12px;")
        file_row.addWidget(self.file_label, 1)

        btn_browse = QPushButton("📂 Выбрать файл")
        btn_browse.setMinimumHeight(32)
        btn_browse.setStyleSheet("""
            QPushButton {
                background:#2a323c; color:#c3cdd6;
                border:1px solid #3a4550; border-radius:6px; padding:0 14px;
            }
            QPushButton:hover { background:#2d3640; }
        """)
        btn_browse.clicked.connect(self._browse)
        file_row.addWidget(btn_browse)
        L.addLayout(file_row)

        # Прогресс-бар
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setTextVisible(True)
        self.progress.setStyleSheet("""
            QProgressBar {
                background:#2a323c; border:none; border-radius:4px; height:10px;
            }
            QProgressBar::chunk { background:#1f8f82; border-radius:4px; }
        """)
        L.addWidget(self.progress)

        # Кнопка старта
        self.btn_import = QPushButton(f"▶  Импортировать {badge_text}")
        self.btn_import.setMinimumHeight(42)
        self.btn_import.setEnabled(False)
        self.btn_import.setStyleSheet(f"""
            QPushButton {{
                background:{badge_fg}; color:#ffffff; border:none;
                border-radius:8px; font-size:14px; font-weight:bold;
            }}
            QPushButton:hover {{ background:#2bb3a3; }}
            QPushButton:disabled {{ background:#2d3640; color:#8b98a5; }}
        """)
        self.btn_import.clicked.connect(self._start)
        L.addWidget(self.btn_import)

        # Лог
        log_hdr = QHBoxLayout()
        log_lbl = QLabel("Журнал")
        log_lbl.setStyleSheet("font-size:12px; font-weight:bold; color:#c3cdd6;")
        log_hdr.addWidget(log_lbl)
        log_hdr.addStretch()
        btn_clear = QPushButton("Очистить")
        btn_clear.setStyleSheet(
            "QPushButton { background:transparent; color:#8b98a5; border:none; font-size:11px; }"
            "QPushButton:hover { color:#c3cdd6; }"
        )
        btn_clear.clicked.connect(lambda: self.log.clear())
        log_hdr.addWidget(btn_clear)
        L.addLayout(log_hdr)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(160)
        self.log.setStyleSheet("""
            QTextEdit {
                background:#10141a; color:#2d3640;
                border:none; border-radius:8px;
                font-family: Consolas, 'Courier New', monospace;
                font-size:12px;
                padding:12px;
            }
        """)
        L.addWidget(self.log, 1)

    # ── Файловые операции ─────────────────────────────────────────────────────

    def _on_drop(self, path: str):
        if not path:
            self._browse()
        else:
            self._set_file(path)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите файл",
            str(Path.home()),
            "Таблицы и документы (*.xlsx *.xls *.docx);;"
            "Excel (*.xlsx *.xls);;Word (*.docx)"
        )
        if path:
            self._set_file(path)

    def _set_file(self, path: str):
        self._filepath = path
        name    = Path(path).name
        size_kb = os.path.getsize(path) // 1024
        self.file_label.setText(f"📄 {name}  ({size_kb:,} KB)")
        self.file_label.setStyleSheet("color:#c3cdd6; font-size:12px; font-weight:500;")
        self.btn_import.setEnabled(True)
        self.log.clear()
        self.log.append(f"Файл выбран: {name}")
        self.log.append(
            f"Режим: {'КТ→РУ (кол.1=КТ)' if self.direction == 'ct_ru' else 'РУ→КТ (кол.1=РУ)'}"
        )

    # ── Импорт ────────────────────────────────────────────────────────────────

    def _start(self):
        if not self._filepath:
            return

        ext       = Path(self._filepath).suffix.lower()
        file_type = "xlsx" if ext in (".xlsx", ".xls") else "docx"

        self.btn_import.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.log.clear()

        self._worker = ImportWorker(
            self.db, self._filepath, file_type, self.direction
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.log_line.connect(self.log.append)
        self._worker.finished.connect(self._on_finished)
        self._worker.start()

    def _on_progress(self, current: int, total: int):
        if total > 0:
            pct = int(current / total * 100)
            self.progress.setValue(pct)
            self.progress.setFormat(f"{current:,} / {total:,}  ({pct}%)")

    def _on_finished(self, added: int, updated: int, failed: int):
        self.progress.setValue(100)
        self.btn_import.setEnabled(True)
        self.import_done.emit(added, updated, failed)


# ── Главная вкладка импорта (две под-вкладки) ─────────────────────────────────

class ImportTab(QWidget):
    import_done = pyqtSignal(int, int, int)

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._build()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        # Заголовок
        header = QFrame()
        header.setStyleSheet("background:#1d232a; border-bottom:1px solid #2d3640;")
        h_lay = QVBoxLayout(header)
        h_lay.setContentsMargins(20, 14, 20, 14)
        h_lay.setSpacing(2)

        h1 = QLabel("📥 Импорт слов из файла")
        h1.setStyleSheet("font-size:16px; font-weight:bold; color:#e6edf3;")
        h2 = QLabel(
            "Выберите направление словаря перед загрузкой файла. "
            "Это определяет какая колонка считается крымскотатарской, а какая русской."
        )
        h2.setStyleSheet("color:#c3cdd6; font-size:12px;")
        h2.setWordWrap(True)
        h_lay.addWidget(h1)
        h_lay.addWidget(h2)
        L.addWidget(header)

        # Две вкладки: КТ→РУ и РУ→КТ
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: none;
                background: #15191e;
            }
            QTabBar::tab {
                padding: 10px 28px;
                font-size: 13px;
                font-weight: bold;
                border: none;
                background: #15191e;
                color: #c3cdd6;
                min-width: 160px;
            }
            QTabBar::tab:selected {
                background: #1d232a;
                color: #2bb3a3;
                border-bottom: 3px solid #2bb3a3;
            }
            QTabBar::tab:hover:!selected {
                background: #2a323c;
                color: #c3cdd6;
            }
        """)

        # Вкладка 1: КТ → РУ
        self.pane_ct_ru = DirectionPane(self.db, "ct_ru")
        self.pane_ct_ru.import_done.connect(self.import_done.emit)

        # Вкладка 2: РУ → КТ
        self.pane_ru_ct = DirectionPane(self.db, "ru_ct")
        self.pane_ru_ct.import_done.connect(self.import_done.emit)

        # Оборачиваем в ScrollArea
        for pane, label, icon in [
            (self.pane_ct_ru, "КТ → РУ", "🔵"),
            (self.pane_ru_ct, "РУ → КТ", "🟢"),
        ]:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setStyleSheet("QScrollArea { background:#15191e; }")
            scroll.setWidget(pane)
            self.tabs.addTab(scroll, f"{icon}  {label}")

        L.addWidget(self.tabs, 1)
