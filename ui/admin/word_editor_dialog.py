import re
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QTextEdit, QComboBox, QCheckBox,
    QPushButton, QLabel, QFrame, QScrollArea,
    QWidget, QMessageBox, QSizePolicy, QCompleter, QListWidget, QListWidgetItem
)
from PyQt5.QtCore import Qt, QStringListModel, QTimer
from PyQt5.QtGui import QTextCharFormat, QColor, QFont, QTextCursor
from database.db_manager import DatabaseManager
from models.word import Word, Example, PARTS_OF_SPEECH
from typing import List, Tuple

# Префиксы ссылок, которые мы хотим подсвечивать и делать кликабельными
LINK_PREFIXES = re.compile(
    r'\b(см\.?\s+также|см\.|ср\.|срн\.|ant\.|syn\.)\s+([^\s,;\.]+)',
    re.IGNORECASE | re.UNICODE
)

FIELD_STYLE = """
    QLineEdit, QTextEdit {
        background:#1d232a;
        border:1px solid #3a4550;
        border-radius:6px;
        padding:6px 10px;
        font-size:13px;
        color:#e6edf3;
    }
    QLineEdit:focus, QTextEdit:focus { border-color:#2bb3a3; }
"""

LABEL_STYLE = "color:#c3cdd6; font-size:13px; font-weight:500;"
SECTION_STYLE = "font-size:12px; font-weight:bold; color:#8b98a5; letter-spacing:0.5px; padding-top:4px;"


# ── Умное поле перевода ──────────────────────────────────────────────────────

class TranslationEdit(QTextEdit):
    """
    Многострочное поле перевода.
    Подсвечивает ссылки типа «см. слово», «ср. слово» и позволяет
    кликать по ним — открывает то слово в словаре.
    """
    link_clicked = None  # будет установлен снаружи: callable(word_str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText(
            "Введите перевод. Можно несколько значений через точку с запятой.\n"
            "Ссылки: «см. слово», «ср. слово» — будут подсвечены и кликабельны."
        )
        self.setMinimumHeight(90)
        self.setMaximumHeight(160)
        self.setAcceptRichText(False)
        self._highlight_timer = QTimer()
        self._highlight_timer.setSingleShot(True)
        self._highlight_timer.setInterval(400)
        self._highlight_timer.timeout.connect(self._highlight_links)
        self.textChanged.connect(lambda: self._highlight_timer.start())

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.LeftButton:
            cursor = self.cursorForPosition(event.pos())
            fmt = cursor.charFormat()
            ref = fmt.anchorHref()
            if ref and self.link_clicked:
                self.link_clicked(ref)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        cursor = self.cursorForPosition(event.pos())
        fmt = cursor.charFormat()
        if fmt.anchorHref():
            self.viewport().setCursor(Qt.PointingHandCursor)
        else:
            self.viewport().setCursor(Qt.IBeamCursor)

    def _highlight_links(self):
        """Подсвечивает ссылки в тексте без изменения позиции курсора."""
        text = self.toPlainText()
        cursor_pos = self.textCursor().position()

        # Сброс всего форматирования
        doc = self.document()
        reset_cursor = QTextCursor(doc)
        reset_cursor.select(QTextCursor.Document)
        plain_fmt = QTextCharFormat()
        reset_cursor.setCharFormat(plain_fmt)

        # Подсветка найденных ссылок
        link_fmt = QTextCharFormat()
        link_fmt.setForeground(QColor("#2bb3a3"))
        link_fmt.setFontUnderline(True)
        link_fmt.setFontWeight(QFont.Medium)

        for m in LINK_PREFIXES.finditer(text):
            # Подсвечиваем только слово-ссылку (группа 2), не префикс
            word_start = m.start(2)
            word_end   = m.end(2)
            word_text  = m.group(2)

            fmt = QTextCharFormat(link_fmt)
            fmt.setAnchor(True)
            fmt.setAnchorHref(word_text)
            fmt.setToolTip(f"Перейти к слову «{word_text}»")

            c = QTextCursor(doc)
            c.setPosition(word_start)
            c.setPosition(word_end, QTextCursor.MoveMode.KeepAnchor)
            c.setCharFormat(fmt)

        # Восстанавливаем позицию курсора
        restored = QTextCursor(doc)
        restored.setPosition(min(cursor_pos, len(text)))
        self.setTextCursor(restored)

    def get_plain_text(self) -> str:
        return self.toPlainText().strip()


# ── Строка примера ──────────────────────────────────────────────────────────

class ExampleRow(QFrame):
    def __init__(self, ct: str = "", ru: str = "", parent=None):
        super().__init__(parent)
        self.setStyleSheet(
            "QFrame { background:#15191e; border:1px solid #2d3640; border-radius:6px; }"
        )
        L = QVBoxLayout(self)
        L.setContentsMargins(10, 8, 10, 8)
        L.setSpacing(6)

        row1 = QHBoxLayout()
        lbl_ct = QLabel("КТ:")
        lbl_ct.setFixedWidth(28)
        lbl_ct.setStyleSheet("color:#8b98a5; font-size:11px; background:transparent;")
        self.ct_edit = QLineEdit(ct)
        self.ct_edit.setPlaceholderText("Пример на крымскотатарском")
        self.ct_edit.setStyleSheet(
            "QLineEdit { background:#1d232a; border:1px solid #2d3640; border-radius:5px; padding:5px 8px; }"
            "QLineEdit:focus { border-color:#2bb3a3; }"
        )
        row1.addWidget(lbl_ct)
        row1.addWidget(self.ct_edit, 1)

        row2 = QHBoxLayout()
        lbl_ru = QLabel("РУ:")
        lbl_ru.setFixedWidth(28)
        lbl_ru.setStyleSheet("color:#8b98a5; font-size:11px; background:transparent;")
        self.ru_edit = QLineEdit(ru)
        self.ru_edit.setPlaceholderText("Перевод примера на русский")
        self.ru_edit.setStyleSheet(self.ct_edit.styleSheet())

        btn_del = QPushButton("✕")
        btn_del.setFixedSize(24, 24)
        btn_del.setStyleSheet(
            "QPushButton { background:#3a1f22; color:#f47067; border:none; border-radius:4px; font-size:11px; }"
            "QPushButton:hover { background:#7a3530; }"
        )
        btn_del.setCursor(Qt.PointingHandCursor)
        btn_del.setToolTip("Удалить пример")
        btn_del.clicked.connect(self.deleteLater)

        row2.addWidget(lbl_ru)
        row2.addWidget(self.ru_edit, 1)
        row2.addWidget(btn_del)

        L.addLayout(row1)
        L.addLayout(row2)

    def get_example(self) -> Tuple[str, str]:
        return self.ct_edit.text().strip(), self.ru_edit.text().strip()


# ── Диалог редактирования слова ──────────────────────────────────────────────
# Владелец 2026-10-20: дубль при сохранении, связанная правка обеих частей, проверка текста при вводе,
# история статьи (database/history.py, database/checks.py).
from database.checks import SERIOUS, check_text  # noqa: E402
from database.history import apply_linked, history, linked_suggestions, save_edit  # noqa: E402
from database.similar import shared_index  # noqa: E402


class WordEditorDialog(QDialog):
    def __init__(self, db: DatabaseManager, word: Word = None, parent=None, prefill: Word = None):
        """prefill — новое слово с заполненными полями (сохраняется как добавление, не как правка)."""
        super().__init__(parent)
        self.db = db
        self.word = word
        self._prefill = prefill if not word else None
        # Статья РУ→КТ хранится «наоборот»: заглавие — russian, перевод — crimean_tatar. В карточке верхнее поле —
        # всегда заглавие, большое — перевод (раньше в РУ→КТ перевод стоял в «КТ слово», а заглавие — в «Переводе»).
        src = word or prefill
        self._is_ru = bool(src) and getattr(src, "entry_lang", "ct") == "ru"
        self._example_rows: List[ExampleRow] = []
        self.index = shared_index(db)
        self._orig_head = ""
        self._orig_body = ""
        self._history = []
        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(True)
        self._check_timer.setInterval(400)
        self._check_timer.timeout.connect(self._run_checks)

        title = "Редактировать слово" if word else "Добавить слово"
        self.setWindowTitle(title)
        self.setMinimumSize(660, 620)
        self.resize(720, 700)
        self.setWindowFlags(
            Qt.Dialog |
            Qt.WindowCloseButtonHint |
            Qt.WindowMaximizeButtonHint
        )

        self._build()
        if word or self._prefill:
            self._populate()
        self._orig_head = self.ct_edit.text().strip() if word else ""
        self._orig_body = self.ru_edit.get_plain_text() if word else ""
        self.ct_edit.textChanged.connect(self._check_timer.start)
        self.ru_edit.textChanged.connect(self._check_timer.start)
        self._run_checks()

    # ── Build ────────────────────────────────────────────────────────────────

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())
        outer.addWidget(self._build_form(), 1)
        outer.addWidget(self._build_footer())

    def _build_header(self) -> QFrame:
        hdr = QFrame()
        hdr.setStyleSheet("background:#10141a;")
        lay = QHBoxLayout(hdr)
        lay.setContentsMargins(20, 14, 20, 14)
        icon = "✏️" if self.word else "＋"
        title_text = "Редактировать слово" if self.word else "Добавить слово"
        title = QLabel(f"{icon}  {title_text}")
        title.setStyleSheet("color:#ffffff; font-size:16px; font-weight:bold;")
        lay.addWidget(title)
        if self.word:
            word_lbl = QLabel(f"«{self.word.russian if self._is_ru else self.word.crimean_tatar}»")
            word_lbl.setStyleSheet("color:#8b98a5; font-size:14px;")
            lay.addStretch()
            lay.addWidget(word_lbl)
        return hdr

    def _build_form(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background:#1d232a; }")

        container = QWidget()
        container.setStyleSheet("background:#1d232a;")
        L = QVBoxLayout(container)
        L.setContentsMargins(28, 20, 28, 24)
        L.setSpacing(0)

        # ── Секция 1: Основное ────────────────────────────
        L.addWidget(self._section_label("ОСНОВНЫЕ ПОЛЯ"))
        L.addSpacing(8)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        # КТ слово
        self.ct_edit = QLineEdit()
        self.ct_edit.setPlaceholderText("Слово на крымскотатарском")
        self.ct_edit.setMinimumHeight(36)
        self.ct_edit.setStyleSheet(FIELD_STYLE)

        # Перевод (многострочный с подсветкой ссылок)
        self.ru_edit = TranslationEdit()
        self.ru_edit.link_clicked = self._on_link_clicked
        self.ru_edit.setStyleSheet("""
            QTextEdit {
                background:#1d232a; border:1px solid #3a4550;
                border-radius:6px; padding:6px 10px;
                font-size:14px; color:#e6edf3; line-height:1.5;
            }
            QTextEdit:focus { border-color:#2bb3a3; }
        """)

        # Подсказка под полем перевода
        ru_hint = QLabel(
            "💡  Ссылки «<b>см. слово</b>» и «<b>ср. слово</b>» подсвечиваются синим — по ним можно кликнуть"
        )
        ru_hint.setStyleSheet("color:#8b98a5; font-size:11px; padding:2px 0 6px 0;")
        ru_hint.setTextFormat(Qt.RichText)

        # Транскрипция
        self.trans_edit = QLineEdit()
        self.trans_edit.setPlaceholderText("[транс-крип-ция]  /IPA/")
        self.trans_edit.setMinimumHeight(34)
        self.trans_edit.setStyleSheet(FIELD_STYLE)

        # Часть речи
        self.pos_combo = QComboBox()
        self.pos_combo.setMinimumHeight(34)
        self.pos_combo.addItem("— не указано —", "")
        for pos in PARTS_OF_SPEECH[1:]:
            self.pos_combo.addItem(pos.capitalize(), pos)

        # Теги
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("природа, животные, еда  (через запятую)")
        self.tags_edit.setMinimumHeight(34)
        self.tags_edit.setStyleSheet(FIELD_STYLE)

        # Проверено
        self.verified_check = QCheckBox("  Слово проверено редактором")
        self.verified_check.setStyleSheet("color:#c3cdd6; font-size:13px;")

        def lbl(text, top=False):
            l = QLabel(text)
            l.setStyleSheet(LABEL_STYLE)
            if top:
                l.setAlignment(Qt.AlignRight | Qt.AlignTop)
            return l

        if self._is_ru:
            self.ct_edit.setPlaceholderText("Русское слово (заглавие статьи)")
        form.addRow(lbl("Русское слово *" if self._is_ru else "КТ слово *"), self.ct_edit)

        # Перевод — отдельно, чтобы добавить hint
        ru_wrap = QWidget()
        ru_wrap_lay = QVBoxLayout(ru_wrap)
        ru_wrap_lay.setContentsMargins(0, 0, 0, 0)
        ru_wrap_lay.setSpacing(2)
        ru_wrap_lay.addWidget(self.ru_edit)
        ru_wrap_lay.addWidget(ru_hint)
        # Проверка текста при вводе: латиница, скобки, отсылки, украинские буквы, тильда.
        self.warn_lbl = QLabel("")
        self.warn_lbl.setWordWrap(True)
        self.warn_lbl.setStyleSheet("color:#e3b341; background:#2e2612; border:1px solid #6b5418; border-radius:6px;"
                                    " padding:6px 10px; font-size:12px;")
        self.warn_lbl.hide()
        ru_wrap_lay.addWidget(self.warn_lbl)
        form.addRow(lbl("Перевод (КТ) *" if self._is_ru else "Перевод (РУ) *", top=True), ru_wrap)

        form.addRow(lbl("Транскрипция"),   self.trans_edit)
        form.addRow(lbl("Часть речи"),     self.pos_combo)
        form.addRow(lbl("Теги"),           self.tags_edit)
        form.addRow(QLabel(""),            self.verified_check)
        L.addLayout(form)

        # ── Секция 2: Определения ──────────────────────────
        L.addSpacing(20)
        L.addWidget(self._divider())
        L.addSpacing(12)
        L.addWidget(self._section_label("ОПРЕДЕЛЕНИЯ"))
        L.addSpacing(8)

        def_form = QFormLayout()
        def_form.setSpacing(8)
        def_form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        def_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.def_ct = QTextEdit()
        self.def_ct.setPlaceholderText("Определение на крымскотатарском (необязательно)")
        self.def_ct.setMinimumHeight(60)
        self.def_ct.setMaximumHeight(90)
        self.def_ct.setStyleSheet(FIELD_STYLE + "QTextEdit { font-size:13px; }")

        self.def_ru = QTextEdit()
        self.def_ru.setPlaceholderText("Определение на русском (необязательно)")
        self.def_ru.setMinimumHeight(60)
        self.def_ru.setMaximumHeight(90)
        self.def_ru.setStyleSheet(FIELD_STYLE + "QTextEdit { font-size:13px; }")

        def_form.addRow(lbl("КТ", top=True), self.def_ct)
        def_form.addRow(lbl("РУ", top=True), self.def_ru)
        L.addLayout(def_form)

        # ── Секция 3: Примеры ──────────────────────────────
        L.addSpacing(20)
        L.addWidget(self._divider())
        L.addSpacing(12)

        ex_hdr = QHBoxLayout()
        ex_hdr.addWidget(self._section_label("ПРИМЕРЫ ПРЕДЛОЖЕНИЙ"))
        ex_hdr.addStretch()
        btn_add_ex = QPushButton("＋ Добавить пример")
        btn_add_ex.setStyleSheet("""
            QPushButton {
                background:#16352f; color:#2bb3a3; border:none;
                border-radius:6px; padding:5px 12px; font-size:12px;
            }
            QPushButton:hover { background:#172a40; }
        """)
        btn_add_ex.setCursor(Qt.PointingHandCursor)
        btn_add_ex.clicked.connect(lambda: self._add_example_row())
        ex_hdr.addWidget(btn_add_ex)
        L.addLayout(ex_hdr)
        L.addSpacing(8)

        self.examples_container = QVBoxLayout()
        self.examples_container.setSpacing(6)
        L.addLayout(self.examples_container)

        # ── Секция 4: История статьи ───────────────────────
        if self.word:
            self._history = history(self.db, self.word.id)
            L.addSpacing(20)
            L.addWidget(self._divider())
            L.addSpacing(12)
            L.addWidget(self._section_label(f"ИСТОРИЯ СТАТЬИ  ({len(self._history)})"))
            L.addSpacing(8)
            if not self._history:
                none = QLabel("Изменений через журнал ещё не было (правки до 20.10.2026 в историю не попали).")
                none.setStyleSheet("color:#8b98a5; font-size:12px;")
                L.addWidget(none)
            else:
                self.hist_list = QListWidget()
                self.hist_list.setMaximumHeight(140)
                for h in self._history:
                    what = {"updated": "до изменения", "added": "статья добавлена", "deleted": "до удаления"}.get(h["action"], h["action"])
                    self.hist_list.addItem(f"{(h['when'] or '')[:16]}  ·  {what}  ·  {h['title']}")
                self.hist_text = QTextEdit(readOnly=True)
                self.hist_text.setMaximumHeight(110)
                self.hist_text.setStyleSheet("QTextEdit{background:#15191e; border:1px solid #2d3640; border-radius:6px; font-size:12px;}")
                self.hist_list.currentRowChanged.connect(self._show_version)
                btn_back = QPushButton("↩  Подставить эту версию в поля")
                btn_back.setToolTip("Поля карточки заполнятся текстом выбранной версии; сохраняется — только по «Сохранить»")
                btn_back.setStyleSheet("QPushButton{background:#1d232a; color:#c3cdd6; border:1px solid #3a4550; border-radius:6px;"
                                       " padding:5px 12px;} QPushButton:hover{background:#2a323c;}")
                btn_back.clicked.connect(self._use_version)
                L.addWidget(self.hist_list)
                L.addSpacing(4)
                L.addWidget(self.hist_text)
                L.addSpacing(4)
                L.addWidget(btn_back, 0, Qt.AlignLeft)
        L.addStretch()

        scroll.setWidget(container)
        return scroll

    def _build_footer(self) -> QFrame:
        footer = QFrame()
        footer.setStyleSheet("background:#15191e; border-top:1px solid #2d3640;")
        lay = QHBoxLayout(footer)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(10)

        # Статус ссылок
        self.link_status = QLabel("")
        self.link_status.setStyleSheet("color:#2bb3a3; font-size:12px;")
        lay.addWidget(self.link_status)
        lay.addStretch()

        # Сравнение со словарём: заглавие и перевод из полей (и несохранённые) — по всей базе и словарям архива.
        btn_cmp = QPushButton("🔍  Сравнить со словарём")
        btn_cmp.setMinimumHeight(36)
        btn_cmp.setToolTip("Найти в словаре то же заглавие, тот же перевод, упоминания, фразеологию и статьи словарей архива")
        btn_cmp.setStyleSheet("""
            QPushButton {
                background:#172a40; color:#2bb3a3;
                border:1px solid #2f5a8a; border-radius:7px; padding:0 16px;
            }
            QPushButton:hover { background:#172a40; }
        """)
        btn_cmp.clicked.connect(self._compare)
        lay.addWidget(btn_cmp)

        btn_cancel = QPushButton("Отмена")
        btn_cancel.setMinimumHeight(36)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background:#1d232a; color:#c3cdd6;
                border:1px solid #3a4550; border-radius:7px; padding:0 20px;
            }
            QPushButton:hover { background:#2a323c; }
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_save = QPushButton("💾  Сохранить")
        btn_save.setMinimumHeight(36)
        btn_save.setDefault(True)
        btn_save.setStyleSheet("""
            QPushButton {
                background:#1f8f82; color:#ffffff; border:none;
                border-radius:7px; padding:0 24px; font-weight:bold; font-size:13px;
            }
            QPushButton:hover { background:#26a294; }
            QPushButton:pressed { background:#2bb3a3; }
        """)
        btn_save.clicked.connect(self._save)

        lay.addWidget(btn_cancel)
        lay.addWidget(btn_save)
        return footer

    def _run_checks(self):
        try:
            warns = check_text(self.ct_edit.text(), self.ru_edit.get_plain_text(), self.index)
            self.warn_lbl.setText("\n".join(f"⚠  {t}" for _k, t in warns))
            self.warn_lbl.setVisible(bool(warns))
        except RuntimeError:        # таймер сработал, когда окно уже закрыто и виджеты удалены
            return []
        return warns

    def _show_version(self, row: int):
        if 0 <= row < len(self._history):
            h = self._history[row]
            if h["action"] == "added":
                self.hist_text.setPlainText("Статья добавлена — прежней версии нет.")
                return
            head, body = (h["russian"], h["crimean_tatar"]) if self._is_ru else (h["crimean_tatar"], h["russian"])
            self.hist_text.setPlainText(f"{head}\n\n{body}")

    def _use_version(self):
        row = self.hist_list.currentRow() if hasattr(self, "hist_list") else -1
        if not (0 <= row < len(self._history)) or self._history[row]["action"] == "added":
            return
        h = self._history[row]
        head, body = (h["russian"], h["crimean_tatar"]) if self._is_ru else (h["crimean_tatar"], h["russian"])
        self.ct_edit.setText(head or "")
        self.ru_edit.setPlainText(body or "")
        self.trans_edit.setText(h["transcription"] or "")
        self.tags_edit.setText(h["tags"] or "")
        self.def_ct.setPlainText(h["definition_ct"] or "")
        self.def_ru.setPlainText(h["definition_ru"] or "")
        i = self.pos_combo.findData(h["part_of_speech"] or "")
        if i >= 0:
            self.pos_combo.setCurrentIndex(i)
        self.link_status.setText("↩  Подставлена прежняя версия — сохраните, чтобы вернуть её")

    def _duplicate_ok(self, head: str) -> bool:
        """Такое заглавие в этой части уже есть — спросить: сохранить рядом, открыть существующую или вернуться."""
        side = "ru" if self._is_ru else "ct"
        if self.word and head.strip().lower() == self._orig_head.lower():
            return True
        ids = [i for i in self.index.heads(side, head) if not self.word or i != self.word.id]
        if not ids:
            return True
        with self.db._connect() as conn:
            rows = [conn.execute("SELECT id, crimean_tatar, russian FROM words WHERE id = ?", (i,)).fetchone() for i in ids[:6]]
        rows = [r for r in rows if r]
        lines = "\n".join(f"• {(r[2] if self._is_ru else r[1])} — {(r[1] if self._is_ru else r[2])[:70]}" for r in rows)
        box = QMessageBox(self)
        box.setWindowTitle("Такое заглавие уже есть")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"В словаре уже есть статьи с заглавием «{head}» ({len(ids)}):\n\n{lines}")
        b_add = box.addButton("Сохранить рядом", QMessageBox.AcceptRole)
        b_open = box.addButton("Открыть существующую", QMessageBox.ActionRole)
        box.addButton("Вернуться к правке", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_open and rows:
            existing = self.db.get_word(rows[0][0])
            if existing:
                WordEditorDialog(self.db, word=existing, parent=self).exec()
            return False
        return box.clickedButton() is b_add

    def _offer_linked(self, head: str, body: str):
        """Новые переводы → дописать слово в статьи другой части (или создать их) — по отметкам."""
        side = "ru" if self._is_ru else "ct"
        items = linked_suggestions(self.db, self.index, side, head, self._orig_body, body)
        if not items:
            return
        other = "ct" if side == "ru" else "ru"
        dlg = QDialog(self)
        dlg.setWindowTitle("Обратная часть словаря")
        lay = QVBoxLayout(dlg)
        part = "КТ → РУ" if other == "ct" else "РУ → КТ"
        info = QLabel(f"Новые переводы «{head}» есть заглавиями в части {part}, но «{head}» там не упомянуто.\n"
                      "Отмеченное будет дописано (или создано) — одной записью в «Журнале», её можно отменить.")
        info.setWordWrap(True)
        lay.addWidget(info)
        lst = QListWidget()
        for it in items:
            text = (f"Дописать «{it['add']}» в статью «{it['target']}»" if it["kind"] == "append"
                    else f"Создать статью «{it['target']}» — {it['add']}")
            li = QListWidgetItem(text)
            li.setFlags(li.flags() | Qt.ItemIsUserCheckable)
            li.setCheckState(Qt.Checked if it["kind"] == "append" else Qt.Unchecked)
            lst.addItem(li)
        lay.addWidget(lst)
        row = QHBoxLayout()
        row.addStretch()
        b_skip = QPushButton("Пропустить")
        b_skip.clicked.connect(dlg.reject)
        b_ok = QPushButton("Применить отмеченные")
        b_ok.clicked.connect(dlg.accept)
        row.addWidget(b_skip)
        row.addWidget(b_ok)
        lay.addLayout(row)
        dlg.resize(560, 360)
        if dlg.exec() != QDialog.Accepted:
            return
        picked = [it for i, it in enumerate(items) if lst.item(i).checkState() == Qt.Checked]
        done, created = apply_linked(self.db, other, picked, f"Связанная правка: «{head}» в части {part}")
        if done or created:
            QMessageBox.information(self, "Обратная часть словаря", f"Дописано статей: {done}. Создано: {created}.")

    def _compare(self):
        from ui.admin.compare_dialog import CompareDialog
        head = self.ct_edit.text().strip()
        if not head:
            self.link_status.setText("⚠  Заполните заглавие — сравнивать нечего")
            QTimer.singleShot(3000, lambda: self.link_status.setText(""))
            return
        CompareDialog(self.db, head, self.ru_edit.get_plain_text(), "ru" if self._is_ru else "ct",
                      self.word.id if self.word else None, parent=self).exec()

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(SECTION_STYLE)
        return lbl

    def _divider(self) -> QFrame:
        d = QFrame()
        d.setFrameShape(QFrame.HLine)
        d.setStyleSheet("color:#2d3640;")
        return d

    # ── Populate ─────────────────────────────────────────────────────────────

    def _populate(self):
        w = self.word or self._prefill
        self.ct_edit.setText(w.russian if self._is_ru else w.crimean_tatar)
        self.ru_edit.setPlainText(w.crimean_tatar if self._is_ru else w.russian)
        self.trans_edit.setText(w.transcription)
        idx = self.pos_combo.findData(w.part_of_speech)
        if idx >= 0:
            self.pos_combo.setCurrentIndex(idx)
        self.tags_edit.setText(w.tags)
        self.verified_check.setChecked(w.is_verified)
        self.def_ct.setPlainText(w.definition_ct)
        self.def_ru.setPlainText(w.definition_ru)
        for ex in w.examples:
            self._add_example_row(ex.crimean_tatar, ex.russian)
        # Если РУ→КТ статья — показываем маркер в заголовке
        if w.entry_lang == "ru":
            self.setWindowTitle(f"{'Редактировать' if self.word else 'Добавить'} слово [РУ→КТ] — «{w.russian}»")
        QTimer.singleShot(100, self.ru_edit._highlight_links)

    def _add_example_row(self, ct: str = "", ru: str = ""):
        row = ExampleRow(ct, ru)
        self._example_rows.append(row)
        self.examples_container.addWidget(row)

    # ── Link click handler ────────────────────────────────────────────────────

    def _on_link_clicked(self, word_str: str):
        """Ищет слово в БД и показывает инфо или предлагает перейти."""
        results, total = self.db.search(word_str, "ct_ru", "", limit=5)
        if not results:
            results, total = self.db.search(word_str, "ru_ct", "", limit=5)

        if not results:
            self.link_status.setText(f"⚠  «{word_str}» не найдено в словаре")
            QTimer.singleShot(3000, lambda: self.link_status.setText(""))
            return

        found = results[0]
        if total == 1:
            msg = (
                f"<b>{found.crimean_tatar}</b> — {found.russian}<br>"
                f"<small style='color:#8b98a5;'>Часть речи: {found.part_of_speech or '—'}</small>"
            )
            self.link_status.setText(f"→ «{found.crimean_tatar}»: {found.russian[:60]}")
            QTimer.singleShot(4000, lambda: self.link_status.setText(""))

            reply = QMessageBox(self)
            reply.setWindowTitle(f"Слово: {found.crimean_tatar}")
            reply.setText(msg)
            reply.setTextFormat(Qt.RichText)
            reply.setStandardButtons(
                QMessageBox.Ok | QMessageBox.Open
            )
            reply.button(QMessageBox.Open).setText("Открыть для редактирования")
            reply.button(QMessageBox.Ok).setText("Закрыть")
            if reply.exec_() == QMessageBox.Open:
                full = self.db.get_word(found.id)
                if full:
                    dlg = WordEditorDialog(self.db, word=full, parent=self.parent())
                    dlg.exec()
        else:
            # Несколько результатов — показать список
            names = "\n".join(
                f"• {w.crimean_tatar} — {w.russian[:40]}" for w in results[:5]
            )
            QMessageBox.information(
                self,
                f"Результаты для «{word_str}»",
                f"Найдено {total} совпадений:\n\n{names}"
            )

    # ── Save ─────────────────────────────────────────────────────────────────

    def _save(self):
        ct = self.ct_edit.text().strip()
        ru = self.ru_edit.get_plain_text()

        if not ct:
            self.ct_edit.setStyleSheet(
                FIELD_STYLE + "QLineEdit { border:2px solid #f47067; }"
            )
            self.ct_edit.setFocus()
            return

        if not ru:
            self.ru_edit.setStyleSheet(
                "QTextEdit { border:2px solid #f47067; border-radius:6px; "
                "padding:6px 10px; font-size:14px; }"
            )
            self.ru_edit.setFocus()
            return

        serious = [t for k, t in self._run_checks() if k in SERIOUS]
        if serious and QMessageBox.question(
                self, "Проверка текста", "\n".join(serious) + "\n\nСохранить всё равно?") != QMessageBox.Yes:
            return
        if not self._duplicate_ok(ct):
            return
        head_text, body_text = ct, ru

        examples = []
        for i in range(self.examples_container.count()):
            item = self.examples_container.itemAt(i)
            if item and isinstance(item.widget(), ExampleRow):
                ex_ct, ex_ru = item.widget().get_example()
                if ex_ct:
                    examples.append(Example(
                        word_id=self.word.id if self.word else 0,
                        crimean_tatar=ex_ct,
                        russian=ex_ru,
                        sort_order=i,
                    ))

        # Верхнее поле — заглавие, большое — перевод; в РУ→КТ заглавие хранится в russian (см. __init__).
        if self._is_ru:
            ct, ru = ru, ct
        word = Word(
            id=self.word.id if self.word else 0,
            crimean_tatar=ct,
            russian=ru,
            transcription=self.trans_edit.text().strip(),
            part_of_speech=self.pos_combo.currentData() or "",
            tags=self.tags_edit.text().strip(),
            is_verified=self.verified_check.isChecked(),
            definition_ct=self.def_ct.toPlainText().strip(),
            definition_ru=self.def_ru.toPlainText().strip(),
            examples=examples,
            # Сохраняем entry_lang из исходной записи если редактируем
            entry_lang=self.word.entry_lang if self.word else (self._prefill.entry_lang if self._prefill else "ct"),
        )

        try:
            # Каждое сохранение — запись в «Журнале» со снимком «как было»: откат и история статьи.
            save_edit(self.db, word, is_new=not self.word)
            if self.word:
                action, detail = "edit_word", f"ID:{word.id} «{word.crimean_tatar}»"
            else:
                action, detail = "add_word", f"«{word.crimean_tatar}» → {word.russian[:60]}"
            try:
                self._offer_linked(head_text, body_text)
            except Exception as e:  # noqa: BLE001 — связанная правка не должна мешать сохранению
                QMessageBox.warning(self, "Обратная часть словаря", f"Не удалось предложить связанную правку:\n{e}")
            try:
                from database.session import load_session
                s = load_session()
                if s:
                    self.db.log_activity(s["username"], s["role"], action, detail)
            except Exception:
                pass
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка сохранения", str(e))
