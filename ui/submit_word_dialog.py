"""
Диалог предложения нового слова от пользователя.
Поля: слово, перевод, пример/устойчивое словосочетание,
местность/село, носитель слова, имя отправителя, контакт.
"""
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QTextEdit, QComboBox,
    QPushButton, QFrame, QScrollArea, QWidget,
    QMessageBox, QCheckBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal


# ── Фоновая отправка ──────────────────────────────────────────────────────────

class SubmitWorker(QThread):
    done = pyqtSignal(bool, str)

    def __init__(self, word_data: dict):
        super().__init__()
        self.word_data = word_data

    def run(self):
        try:
            from sync.client_sync import submit_word
            ok, msg = submit_word(self.word_data)
            self.done.emit(ok, msg)
        except Exception as e:
            self.done.emit(False, str(e))


# ── Диалог ────────────────────────────────────────────────────────────────────

FIELD_STYLE = """
    QLineEdit, QTextEdit {
        background: #1d232a;
        border: 1px solid #3a4550;
        border-radius: 6px;
        padding: 7px 10px;
        font-size: 13px;
        color: #e6edf3;
    }
    QLineEdit:focus, QTextEdit:focus { border-color: #3fb950; }
"""

LABEL_STYLE = "color: #c3cdd6; font-size: 13px; font-weight: 500;"


class SubmitWordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Предложить слово для словаря")
        self.setMinimumSize(580, 600)
        self.resize(620, 660)
        self.setWindowFlags(
            Qt.Dialog | Qt.WindowCloseButtonHint
        )
        self._worker = None
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Header
        hdr = QFrame()
        hdr.setStyleSheet("background: #56d364;")
        h_lay = QVBoxLayout(hdr)
        h_lay.setContentsMargins(20, 16, 20, 16)
        h_lay.setSpacing(4)

        t1 = QLabel("📝  Предложить слово")
        t1.setStyleSheet("color: #ffffff; font-size: 17px; font-weight: bold;")
        t2 = QLabel(
            "Вы помогаете сохранить крымскотатарский язык. "
            "Слово появится в словаре после проверки."
        )
        t2.setStyleSheet("color: #56d364; font-size: 12px;")
        t2.setWordWrap(True)
        h_lay.addWidget(t1)
        h_lay.addWidget(t2)
        outer.addWidget(hdr)

        # Scrollable form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: #1d232a; }")

        body = QWidget()
        body.setStyleSheet("background: #1d232a;")
        L = QVBoxLayout(body)
        L.setContentsMargins(24, 20, 24, 20)
        L.setSpacing(14)

        # ── Блок 1: Само слово ────────────────────────────────────────────────
        L.addWidget(self._section("Слово и перевод", required=True))

        form1 = QFormLayout()
        form1.setSpacing(10)
        form1.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form1.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.direction = QComboBox()
        self.direction.addItem("Крымскотатарский → Русский", "ct_ru")
        self.direction.addItem("Русский → Крымскотатарский", "ru_ct")
        self.direction.setMinimumHeight(34)
        self.direction.currentIndexChanged.connect(self._update_labels)

        self.word_edit = QLineEdit()
        self.word_edit.setPlaceholderText("Введите слово")
        self.word_edit.setMinimumHeight(36)
        self.word_edit.setStyleSheet(FIELD_STYLE)

        self.translation_edit = QLineEdit()
        self.translation_edit.setPlaceholderText("Введите перевод")
        self.translation_edit.setMinimumHeight(36)
        self.translation_edit.setStyleSheet(FIELD_STYLE)

        self.word_label = QLabel("Слово (КТ) *")
        self.word_label.setStyleSheet(LABEL_STYLE)
        self.trans_label = QLabel("Перевод (РУ) *")
        self.trans_label.setStyleSheet(LABEL_STYLE)

        def lbl(text):
            l = QLabel(text)
            l.setStyleSheet(LABEL_STYLE)
            return l

        form1.addRow(lbl("Направление"), self.direction)
        form1.addRow(self.word_label,    self.word_edit)
        form1.addRow(self.trans_label,   self.translation_edit)
        L.addLayout(form1)

        # ── Блок 2: Пример ───────────────────────────────────────────────────
        L.addWidget(self._divider())
        L.addWidget(self._section("Пример употребления или устойчивое словосочетание"))

        self.example_edit = QTextEdit()
        self.example_edit.setPlaceholderText(
            "Напишите пример предложения, где используется это слово,\n"
            "или устойчивое словосочетание (фразеологизм, пословицу)."
        )
        self.example_edit.setMinimumHeight(80)
        self.example_edit.setMaximumHeight(110)
        self.example_edit.setStyleSheet(FIELD_STYLE)
        L.addWidget(self.example_edit)

        # ── Блок 3: Диалектная информация ────────────────────────────────────
        L.addWidget(self._divider())
        L.addWidget(self._section("Диалектная и источниковая информация"))

        form2 = QFormLayout()
        form2.setSpacing(10)
        form2.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form2.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.locality_edit = QLineEdit()
        self.locality_edit.setPlaceholderText(
            "Например: с. Ускют, Судакский район"
        )
        self.locality_edit.setMinimumHeight(34)
        self.locality_edit.setStyleSheet(FIELD_STYLE)

        self.speaker_edit = QLineEdit()
        self.speaker_edit.setPlaceholderText(
            "Имя и фамилия носителя языка"
        )
        self.speaker_edit.setMinimumHeight(34)
        self.speaker_edit.setStyleSheet(FIELD_STYLE)

        form2.addRow(lbl("Местность / село"), self.locality_edit)
        form2.addRow(lbl("Носитель слова"),   self.speaker_edit)
        L.addLayout(form2)

        # ── Блок 4: Контактная информация ────────────────────────────────────
        L.addWidget(self._divider())
        L.addWidget(self._section("Кто добавляет (для связи с вами)"))

        form3 = QFormLayout()
        form3.setSpacing(10)
        form3.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form3.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.contributor_edit = QLineEdit()
        self.contributor_edit.setPlaceholderText("Ваше имя")
        self.contributor_edit.setMinimumHeight(34)
        self.contributor_edit.setStyleSheet(FIELD_STYLE)

        self.contact_edit = QLineEdit()
        self.contact_edit.setPlaceholderText(
            "Телефон, email или другой способ связи"
        )
        self.contact_edit.setMinimumHeight(34)
        self.contact_edit.setStyleSheet(FIELD_STYLE)

        form3.addRow(lbl("Ваше имя"),   self.contributor_edit)
        form3.addRow(lbl("Контакт"),    self.contact_edit)
        L.addLayout(form3)

        # Сохранить данные о себе
        self.save_contact = QCheckBox("  Запомнить моё имя и контакт")
        self.save_contact.setStyleSheet("color: #c3cdd6; font-size: 12px;")
        self.save_contact.setChecked(True)
        L.addWidget(self.save_contact)

        L.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # ── Кнопки ────────────────────────────────────────────────────────────
        footer = QFrame()
        footer.setStyleSheet("background: #15191e; border-top: 1px solid #2d3640;")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 12, 20, 12)
        f_lay.setSpacing(10)

        # Статус отправки
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #3fb950; font-size: 12px;")
        f_lay.addWidget(self.status_label)
        f_lay.addStretch()

        btn_cancel = QPushButton("Отмена")
        btn_cancel.setMinimumHeight(36)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background: #1d232a; color: #c3cdd6;
                border: 1px solid #3a4550; border-radius: 7px; padding: 0 20px;
            }
            QPushButton:hover { background: #2a323c; }
        """)
        btn_cancel.clicked.connect(self.reject)

        self.btn_send = QPushButton("📤  Отправить слово")
        self.btn_send.setMinimumHeight(36)
        self.btn_send.setDefault(True)
        self.btn_send.setStyleSheet("""
            QPushButton {
                background: #238636; color: #ffffff; border: none;
                border-radius: 7px; padding: 0 24px; font-weight: bold;
            }
            QPushButton:hover { background: #238636; }
            QPushButton:disabled { background: #3a4550; color: #8b98a5; }
        """)
        self.btn_send.clicked.connect(self._send)

        f_lay.addWidget(btn_cancel)
        f_lay.addWidget(self.btn_send)
        outer.addWidget(footer)

        # Восстанавливаем сохранённые данные
        self._restore_saved()

    def _section(self, text: str, required: bool = False) -> QLabel:
        suffix = "" if not required else "  <span style='color:#f47067'>*обязательно</span>"
        lbl = QLabel(f"<b>{text}</b>{suffix}")
        lbl.setTextFormat(Qt.RichText)
        lbl.setStyleSheet("font-size: 13px; color: #e6edf3; padding-bottom: 2px;")
        return lbl

    def _divider(self) -> QFrame:
        d = QFrame()
        d.setFrameShape(QFrame.HLine)
        d.setStyleSheet("color: #2d3640;")
        return d

    def _update_labels(self):
        is_ru_ct = self.direction.currentData() == "ru_ct"
        self.word_label.setText( "Слово (РУ) *"  if is_ru_ct else "Слово (КТ) *")
        self.trans_label.setText("Перевод (КТ) *" if is_ru_ct else "Перевод (РУ) *")
        self.word_edit.setPlaceholderText(
            "Русское слово" if is_ru_ct else "Крымскотатарское слово"
        )
        self.translation_edit.setPlaceholderText(
            "Крымскотатарский перевод" if is_ru_ct else "Русский перевод"
        )

    def _restore_saved(self):
        """Восстанавливает имя и контакт из предыдущего сеанса."""
        try:
            from sync.client_sync import load_config
            cfg = load_config()
            saved = cfg.get("saved_contributor", {})
            if saved:
                self.contributor_edit.setText(saved.get("name", ""))
                self.contact_edit.setText(saved.get("contact", ""))
        except Exception:
            pass

    def _send(self):
        word        = self.word_edit.text().strip()
        translation = self.translation_edit.text().strip()

        if not word:
            self._flash_error(self.word_edit, "Введите слово")
            return
        if not translation:
            self._flash_error(self.translation_edit, "Введите перевод")
            return

        # Сохраняем контактные данные
        if self.save_contact.isChecked():
            try:
                from sync.client_sync import load_config, save_config
                cfg = load_config()
                cfg["saved_contributor"] = {
                    "name":    self.contributor_edit.text().strip(),
                    "contact": self.contact_edit.text().strip(),
                }
                save_config(cfg)
            except Exception:
                pass

        word_data = {
            "word":        word,
            "translation": translation,
            "example":     self.example_edit.toPlainText().strip(),
            "locality":    self.locality_edit.text().strip(),
            "speaker":     self.speaker_edit.text().strip(),
            "contributor": self.contributor_edit.text().strip(),
            "contact":     self.contact_edit.text().strip(),
            "direction":   self.direction.currentData(),
        }

        self.btn_send.setEnabled(False)
        self.btn_send.setText("Отправляем...")
        self.status_label.setText("")

        self._worker = SubmitWorker(word_data)
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_done(self, ok: bool, msg: str):
        self.btn_send.setEnabled(True)
        self.btn_send.setText("📤  Отправить слово")

        if ok:
            self.status_label.setStyleSheet("color: #3fb950; font-size: 12px;")
            self.status_label.setText(f"✓ {msg}")
            # Показываем подтверждение и закрываем через 2 сек
            QMessageBox.information(
                self, "Готово!",
                f"✅ {msg}\n\n"
                "Слово появится в словаре после проверки нашими редакторами.\n"
                "Спасибо за вклад в развитие крымскотатарского языка!"
            )
            self.accept()
        else:
            self.status_label.setStyleSheet("color: #f47067; font-size: 12px;")
            self.status_label.setText(f"✗ {msg}")

    def _flash_error(self, widget, msg: str):
        widget.setStyleSheet(
            widget.styleSheet() +
            "QLineEdit { border: 2px solid #f47067; }"
        )
        self.status_label.setStyleSheet("color: #f47067; font-size: 12px;")
        self.status_label.setText(f"⚠ {msg}")
        widget.setFocus()
