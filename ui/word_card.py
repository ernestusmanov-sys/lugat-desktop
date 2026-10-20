"""Карточка слова."""
import re
from urllib.parse import unquote
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QFrame, QTextBrowser
)
from PyQt5.QtCore import Qt, pyqtSignal, QUrl, QTimer
from database.db_manager import DatabaseManager
from database.similar import shared_index
from models.word import Word
from typing import Optional

LINK_RE = re.compile(
    r'\b(см\.?\s+также|см\.|ср\.|срн\.)\s+([^\s,;]+)',
    re.IGNORECASE | re.UNICODE
)
_STRIP = '.,;:!?)(\'"'

C = {
    "white":    "#1d232a",
    "bg":       "#15191e",
    "bg2":      "#222932",
    "border":   "#2d3640",
    "accent":   "#2bb3a3",
    "accent2":  "#26a294",
    "text":     "#e6edf3",
    "text2":    "#c3cdd6",
    "text3":    "#8b98a5",
    "green":    "#3fb950",
    "green_bg": "#17301f",
    "teal":     "#2bb3a3",
    "teal_bg":  "#172a40",
    "amber":    "#e3b341",
    "amber_bg": "#2e2612",
    "blue_bg":  "#16352f",
    "ex_border":"#2bb3a3",
    "ex_bg":    "#15191e",
    "link":     "#2bb3a3",
}


def _clean(w):
    return w.strip(_STRIP)


def _build_html(text):
    def rep(m):
        pfx = m.group(1)
        raw = m.group(2)
        word = _clean(raw)
        suf  = raw[len(word):]
        if not word:
            return m.group(0)
        return (
            f'{pfx}\u00a0'
            f'<a href="#{word}" title="{word}">{word}</a>{suf}'
        )
    return LINK_RE.sub(rep, text)


class WordCard(QWidget):
    word_changed     = pyqtSignal()
    navigate_to_word = pyqtSignal(str)

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._word: Optional[Word] = None
        # Слова с похожим переводом: указатель собирается в фоне при запуске (~3 с).
        self.similar = shared_index(db)
        self._build()

    def _build(self):
        L = QVBoxLayout(self)
        L.setContentsMargins(0, 0, 0, 0)
        L.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(f"QScrollArea{{background:{C['white']};border:none;}}")

        self.content = QWidget()
        self.content.setStyleSheet(f"background:{C['white']};")
        self.cl = QVBoxLayout(self.content)
        self.cl.setContentsMargins(32, 28, 32, 36)
        self.cl.setSpacing(0)

        self._show_placeholder()
        self.scroll.setWidget(self.content)
        L.addWidget(self.scroll)

    def _reset_content(self):
        """Полностью заменяет content-виджет, чтобы не было наложения."""
        old = self.scroll.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        self.content = QWidget()
        self.content.setStyleSheet(f"background:{C['white']};")
        self.cl = QVBoxLayout(self.content)
        self.cl.setContentsMargins(32, 28, 32, 36)
        self.cl.setSpacing(0)
        self.scroll.setWidget(self.content)

    def _clear(self):
        while self.cl.count():
            it = self.cl.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()

    def _show_placeholder(self):
        self._reset_content()
        lbl = QLabel("← Выберите слово из списка")
        lbl.setStyleSheet(
            f"color:{C['text3']};font-size:16px;font-style:italic;"
        )
        lbl.setAlignment(Qt.AlignCenter)
        self.cl.addStretch()
        self.cl.addWidget(lbl)
        self.cl.addStretch()

    def load_word(self, word_id: int):
        word = self.db.get_word(word_id)
        if not word:
            return
        self._word = word
        self._render(word)

    def _render(self, word: Word):
        self._reset_content()
        L = self.cl

        # ── Направление ───────────────────────────────────────────────────
        if word.entry_lang == "ru":
            dir_lbl = QLabel("РУ → КТ")
            dir_lbl.setStyleSheet(
                f"color:{C['teal']};font-size:11px;font-weight:700;"
                f"letter-spacing:1px;background:transparent;"
            )
            L.addWidget(dir_lbl)
            L.addSpacing(4)

        # ── Заголовок ─────────────────────────────────────────────────────
        hrow = QHBoxLayout()
        hrow.setSpacing(12)

        title = QLabel(word.headword)
        title.setStyleSheet(
            f"color:{C['text']};font-size:28px;font-weight:700;background:transparent;"
        )
        title.setWordWrap(True)
        hrow.addWidget(title, 1)

        # Кнопка избранного
        self.fav_btn = QPushButton()
        self._update_fav_btn(word.is_favorite)
        self.fav_btn.setCheckable(True)
        self.fav_btn.setChecked(word.is_favorite)
        self.fav_btn.setFixedSize(110, 34)
        self.fav_btn.setCursor(Qt.PointingHandCursor)
        self.fav_btn.clicked.connect(self._toggle_fav)
        hrow.addWidget(self.fav_btn, 0, Qt.AlignTop)

        # Кнопка редактирования — только для авторизованных (не для терминов)
        from database.db_manager import TERM_ID_OFFSET
        from database.session import load_session
        session = load_session()
        if session and word.id < TERM_ID_OFFSET:
            self._edit_btn = QPushButton("✏")
            self._edit_btn.setFixedSize(34, 34)
            self._edit_btn.setCursor(Qt.PointingHandCursor)
            self._edit_btn.setToolTip("Редактировать слово")
            self._edit_btn.setStyleSheet(
                "QPushButton{background:#2e2612;color:#e3b341;"
                "border:1.5px solid #e3b341;border-radius:8px;"
                "font-size:16px;font-weight:700;}"
                "QPushButton:hover{background:#6b5418;border-color:#e3b341;}"
            )
            self._edit_btn.clicked.connect(self._open_editor)
            hrow.addWidget(self._edit_btn, 0, Qt.AlignTop)

        L.addLayout(hrow)

        # Транскрипция
        if word.transcription:
            tr = QLabel(f"/{word.transcription}/")
            tr.setStyleSheet(
                f"color:{C['text3']};font-size:14px;"
                f"font-style:italic;background:transparent;"
            )
            L.addSpacing(4)
            L.addWidget(tr)

        # Бейджи
        L.addSpacing(10)
        brow = QHBoxLayout()
        brow.setSpacing(6)
        if word.part_of_speech:
            self._badge(brow, word.part_of_speech.capitalize(),
                        C["accent"], C["blue_bg"])
        if word.is_verified:
            self._badge(brow, "✓ Проверено", C["green"], C["green_bg"])
        for tag in word.tags_list[:3]:
            self._badge(brow, f"#{tag}", C["text2"], C["bg2"])
        brow.addStretch()
        L.addLayout(brow)

        L.addSpacing(20)
        self._divider(L)
        L.addSpacing(16)

        # ── Перевод ───────────────────────────────────────────────────────
        sec = QLabel(word.translation_label.upper())
        sec.setStyleSheet(
            f"color:{C['accent']};font-size:10px;font-weight:700;"
            f"letter-spacing:2px;background:transparent;"
        )
        L.addWidget(sec)
        L.addSpacing(8)

        if LINK_RE.search(word.translation):
            tb = self._trans_browser(word.translation)
            L.addWidget(tb)
            hint = QLabel("↑ Синие слова — ссылки на другие статьи")
            hint.setStyleSheet(
                f"color:{C['text3']};font-size:11px;"
                f"background:transparent;padding-top:4px;"
            )
            L.addWidget(hint)
        else:
            txt = QLabel(word.translation)
            txt.setStyleSheet(
                f"color:{C['text']};font-size:15px;"
                f"line-height:1.8;background:transparent;"
            )
            txt.setWordWrap(True)
            L.addWidget(txt)

        # ── Определение ───────────────────────────────────────────────────
        if word.definition_ct or word.definition_ru:
            L.addSpacing(20)
            self._divider(L)
            L.addSpacing(16)
            sec2 = QLabel("ОПРЕДЕЛЕНИЕ")
            sec2.setStyleSheet(
                f"color:{C['accent']};font-size:10px;font-weight:700;"
                f"letter-spacing:2px;background:transparent;"
            )
            L.addWidget(sec2)
            L.addSpacing(8)
            for txt, italic in [
                (word.definition_ct, False),
                (word.definition_ru, True),
            ]:
                if txt:
                    d = QLabel(txt)
                    style = f"color:{C['text2']};font-size:13px;background:transparent;"
                    if italic:
                        style += "font-style:italic;"
                    d.setStyleSheet(style)
                    d.setWordWrap(True)
                    L.addWidget(d)
                    L.addSpacing(4)

        # ── Примеры ───────────────────────────────────────────────────────
        if word.examples:
            L.addSpacing(20)
            self._divider(L)
            L.addSpacing(16)
            sec3 = QLabel(f"ПРИМЕРЫ  ({len(word.examples)})")
            sec3.setStyleSheet(
                f"color:{C['accent']};font-size:10px;font-weight:700;"
                f"letter-spacing:2px;background:transparent;"
            )
            L.addWidget(sec3)
            L.addSpacing(8)
            for ex in word.examples:
                fr = QFrame()
                fr.setStyleSheet(
                    f"QFrame{{background:{C['ex_bg']};"
                    f"border-left:3px solid {C['ex_border']};"
                    f"border-radius:0 6px 6px 0;margin-bottom:8px;}}"
                )
                fl = QVBoxLayout(fr)
                fl.setContentsMargins(14, 10, 14, 10)
                fl.setSpacing(4)
                ct_l = QLabel(ex.crimean_tatar)
                ct_l.setStyleSheet(
                    f"color:{C['text']};font-size:13px;"
                    f"font-style:italic;background:transparent;"
                )
                ct_l.setWordWrap(True)
                ru_l = QLabel(ex.russian)
                ru_l.setStyleSheet(
                    f"color:{C['text2']};font-size:12px;background:transparent;"
                )
                ru_l.setWordWrap(True)
                fl.addWidget(ct_l)
                fl.addWidget(ru_l)
                L.addWidget(fr)

        # ── С похожим переводом ───────────────────────────────────────────
        from database.db_manager import TERM_ID_OFFSET as _TERMS
        if word.id < _TERMS:
            self._similar_section(L, word)

        # ── Мета ──────────────────────────────────────────────────────────
        L.addSpacing(24)
        self._divider(L)
        L.addSpacing(10)
        meta = QLabel(
            f"ID: {word.id}   ·   "
            f"Добавлено: {word.created_at[:10] if word.created_at else '—'}"
        )
        meta.setStyleSheet(
            f"color:{C['text3']};font-size:11px;background:transparent;"
        )
        L.addWidget(meta)
        L.addStretch()

    def _similar_section(self, L, word: Word):
        """Другие статьи с общим переводом и статьи другой части с заглавием-переводом (database/similar.py)."""
        L.addSpacing(20)
        self._divider(L)
        L.addSpacing(16)
        found = self.similar.similar(word.id)
        if found is None:
            wait = QLabel("С ПОХОЖИМ ПЕРЕВОДОМ — готовлю список…")
            wait.setStyleSheet(f"color:{C['text3']};font-size:10px;font-weight:700;letter-spacing:2px;background:transparent;")
            L.addWidget(wait)
            wid = word.id
            QTimer.singleShot(700, lambda: self.load_word(wid) if self._word and self._word.id == wid else None)
            return
        same = [x for x in found if x["how"] == "same"]
        rev = [x for x in found if x["how"] == "reverse"]
        sec = QLabel(f"С ПОХОЖИМ ПЕРЕВОДОМ  ({len(same) + len(rev)})")
        sec.setStyleSheet(f"color:{C['accent']};font-size:10px;font-weight:700;letter-spacing:2px;background:transparent;")
        L.addWidget(sec)
        L.addSpacing(8)
        if not found:
            none = QLabel("Других статей с таким переводом нет.")
            none.setStyleSheet(f"color:{C['text3']};font-size:13px;background:transparent;")
            L.addWidget(none)
            return

        def esc(t):
            return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        def item(x):
            return (f'<a href="word:{x["id"]}">{esc(x["head"])}</a>'
                    f' <span style="color:{C["text3"]}">— {esc(", ".join(x["shared"]))}</span>')
        rows = []
        if same:
            rows.append(f'<div style="color:{C["text2"]};font-size:12px">С тем же переводом:</div>'
                        + "<br>".join(item(x) for x in same))
        if rev:
            part = "КТ → РУ" if word.entry_lang == "ru" else "РУ → КТ"
            rows.append(f'<div style="color:{C["text2"]};font-size:12px;margin-top:8px">Этот перевод заглавием в части {part}:</div>'
                        + ", ".join(f'<a href="word:{x["id"]}">{esc(x["head"])}</a>' for x in rev))
        tb = QTextBrowser()
        tb.setOpenLinks(False)
        tb.setReadOnly(True)
        tb.setFrameShape(QFrame.NoFrame)
        tb.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tb.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tb.setStyleSheet("QTextBrowser{background:transparent;border:none;padding:0;}")
        tb.setHtml(f"""<html><head><style>
body{{font-family:'Segoe UI',Tahoma,Arial,sans-serif;font-size:14px;color:{C['text']};line-height:1.7;margin:0;}}
a{{color:{C['link']};text-decoration:none;}}
</style></head><body>{"".join(rows)}</body></html>""")
        tb.document().setTextWidth(600)
        tb.document().adjustSize()
        tb.setFixedHeight(max(int(tb.document().size().height()) + 10, 40))
        tb.anchorClicked.connect(lambda url: self.load_word(int(url.toString().split(":", 1)[1]))
                                 if url.toString().startswith("word:") else None)
        L.addWidget(tb)

    def _badge(self, row, text, fg, bg):
        b = QLabel(text)
        b.setStyleSheet(
            f"color:{fg};background:{bg};border-radius:10px;"
            f"padding:3px 12px;font-size:11px;font-weight:600;"
        )
        row.addWidget(b)

    def _divider(self, layout):
        f = QFrame()
        f.setFrameShape(QFrame.HLine)
        f.setStyleSheet(f"color:{C['border']};background:{C['border']};")
        f.setFixedHeight(1)
        layout.addWidget(f)

    def _update_fav_btn(self, is_fav: bool):
        if is_fav:
            self.fav_btn.setText("★ В избранном")
            self.fav_btn.setStyleSheet(
                f"QPushButton{{background:{C['amber_bg']};color:{C['amber']};"
                f"border:1.5px solid #e3b341;border-radius:8px;"
                f"font-size:12px;font-weight:600;}}"
                f"QPushButton:hover{{background:#2e2612;}}"
            )
        else:
            self.fav_btn.setText("☆ Избранное")
            self.fav_btn.setStyleSheet(
                f"QPushButton{{background:{C['bg2']};color:{C['text2']};"
                f"border:1.5px solid {C['border']};border-radius:8px;"
                f"font-size:12px;font-weight:500;}}"
                f"QPushButton:hover{{border-color:#e3b341;color:{C['amber']};"
                f"background:{C['amber_bg']};}}"
            )

    def _trans_browser(self, text: str) -> QTextBrowser:
        tb = QTextBrowser()
        tb.setOpenLinks(False)
        tb.setReadOnly(True)
        tb.setFrameShape(QFrame.NoFrame)
        tb.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tb.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tb.setStyleSheet(
            f"QTextBrowser{{background:transparent;border:none;padding:0;}}"
        )
        body = _build_html(text).replace('\n', '<br>')
        tb.setHtml(f"""<!DOCTYPE html>
<html><head><style>
body{{font-family:'Segoe UI',Tahoma,Arial,sans-serif;
     font-size:15px;color:{C['text']};line-height:1.8;margin:0;padding:0;}}
a{{color:{C['link']};text-decoration:none;border-bottom:1px solid #2f5a8a;}}
a:hover{{color:{C['accent2']};border-color:{C['accent2']};}}
</style></head><body>{body}</body></html>""")
        tb.document().setTextWidth(600)
        tb.document().adjustSize()
        h = int(tb.document().size().height())
        tb.setFixedHeight(max(h + 10, 40))
        tb.anchorClicked.connect(self._on_link)
        return tb

    def _on_link(self, url: QUrl):
        w = url.fragment().strip()
        if not w:
            raw = url.toString()
            if '#' in raw:
                w = unquote(raw.split('#', 1)[1]).strip()
        w = _clean(w)
        if w:
            self.navigate_to_word.emit(w)

    def _toggle_fav(self):
        if not self._word:
            return
        is_fav = self.db.toggle_favorite(self._word.id)
        self._word.is_favorite = is_fav
        self.fav_btn.setChecked(is_fav)
        self._update_fav_btn(is_fav)
        self.word_changed.emit()

    def _open_editor(self):
        if not self._word:
            return
        from PyQt5.QtWidgets import QDialog
        from ui.admin.word_editor_dialog import WordEditorDialog
        word = self.db.get_word(self._word.id)
        if not word:
            return
        dlg = WordEditorDialog(self.db, word=word, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.load_word(self._word.id)
            self.word_changed.emit()
