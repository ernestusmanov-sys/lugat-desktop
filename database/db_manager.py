from pathlib import Path
from typing import List, Tuple, Optional

# Кириллический collation для правильной сортировки А-Я (заглавные + строчные вместе)
_RU_ALPHA = "аАбБвВгГдДеЕёЁжЖзЗиИйЙкКлЛмМнНоОпПрРсСтТуУфФхХцЦчЧшШщЩъЪыЫьЬэЭюЮяЯ"
_ALPHA_ORDER = {ch: i for i, ch in enumerate(_RU_ALPHA)}

def _cyrillic_key(s: str) -> list:
    result = []
    for c in s.lower()[:30]:
        if c in _ALPHA_ORDER:
            result.append(_ALPHA_ORDER[c])
        elif c.isdigit():
            # Цифры нумерации омонимов (аба1, аба2):
            # Меньше любой буквы алфавита (мин=0) → омонимы идут сразу
            # после базового слова: аба < аба1 < аба2 < абагъа
            result.append(-(10 - int(c)))
        elif c in ' ,;:-()[]./\'" ':
            # Знаки препинания и пробел — сортируются РАНЬШЕ букв
            result.append(-100)
        else:
            result.append(1000 + ord(c))
    return result

def _collate_cyrillic(a: str, b: str) -> int:
    ka, kb = _cyrillic_key(a), _cyrillic_key(b)
    return (ka > kb) - (ka < kb)

import sqlite3
import hashlib
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple
from models.word import Word, Example


def _resolve_db_path() -> Path:
    if getattr(sys, "frozen", False):
        # Рабочая БД рядом с exe — пользователь может её редактировать
        exe_dir = Path(sys.executable).parent
        db_path = exe_dir / "data" / "dictionary.db"
        if not db_path.exists():
            # Первый запуск — копируем из бандла
            import shutil
            bundled = Path(sys._MEIPASS) / "data" / "dictionary.db"  # type: ignore[attr-defined]
            db_path.parent.mkdir(parents=True, exist_ok=True)
            if bundled.exists():
                shutil.copy2(bundled, db_path)
        return db_path
    else:
        return Path(__file__).parent.parent / "data" / "dictionary.db"


def _resolve_schema_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)  # type: ignore[attr-defined]
        return base / "database" / "schema.sql"
    else:
        return Path(__file__).parent / "schema.sql"


DB_PATH = _resolve_db_path()
SCHEMA_PATH = _resolve_schema_path()

TERM_ID_OFFSET = 10_000_000  # смещение ID терминов в результатах поиска


class DatabaseManager:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.create_collation("CYRILLIC", _collate_cyrillic)
        return conn

    def _init_db(self):
        with self._connect() as conn:
            schema = SCHEMA_PATH.read_text(encoding="utf-8")
            conn.executescript(schema)
            self._ensure_admin(conn)
            self._migrate(conn)

    def _migrate(self, conn):
        """Применяет миграции схемы если нужно."""
        cols = [r[1] for r in conn.execute("PRAGMA table_info(words)").fetchall()]
        if "import_id" not in cols:
            conn.execute(
                "ALTER TABLE words ADD COLUMN import_id INTEGER DEFAULT NULL"
            )
        if "entry_lang" not in cols:
            conn.execute(
                "ALTER TABLE words ADD COLUMN entry_lang TEXT DEFAULT 'ct'"
            )
        imp_cols = [r[1] for r in conn.execute(
            "PRAGMA table_info(import_log)"
        ).fetchall()]
        if "direction" not in imp_cols:
            conn.execute(
                "ALTER TABLE import_log ADD COLUMN direction TEXT DEFAULT 'ct_ru'"
            )
        vtables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' OR type='shadow'"
        ).fetchall()]
        all_obj = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master"
        ).fetchall()]
        if "examples_fts" not in all_obj:
            conn.executescript("""
                CREATE VIRTUAL TABLE IF NOT EXISTS examples_fts
                USING fts5(crimean_tatar, russian, content='examples', content_rowid='id', tokenize='unicode61');

                CREATE TRIGGER IF NOT EXISTS examples_fts_insert AFTER INSERT ON examples BEGIN
                    INSERT INTO examples_fts(rowid, crimean_tatar, russian) VALUES (new.id, new.crimean_tatar, new.russian);
                END;
                CREATE TRIGGER IF NOT EXISTS examples_fts_delete AFTER DELETE ON examples BEGIN
                    INSERT INTO examples_fts(examples_fts, rowid, crimean_tatar, russian) VALUES ('delete', old.id, old.crimean_tatar, old.russian);
                END;
                CREATE TRIGGER IF NOT EXISTS examples_fts_update AFTER UPDATE ON examples BEGIN
                    INSERT INTO examples_fts(examples_fts, rowid, crimean_tatar, russian) VALUES ('delete', old.id, old.crimean_tatar, old.russian);
                    INSERT INTO examples_fts(rowid, crimean_tatar, russian) VALUES (new.id, new.crimean_tatar, new.russian);
                END;

                INSERT INTO examples_fts(rowid, crimean_tatar, russian)
                SELECT id, crimean_tatar, russian FROM examples;
            """)

        if "activity_log" not in all_obj:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS activity_log (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    username   TEXT NOT NULL,
                    role       TEXT NOT NULL DEFAULT '',
                    action     TEXT NOT NULL,
                    details    TEXT DEFAULT '',
                    created_at TEXT DEFAULT (datetime('now'))
                )
            """)

        if "terms" not in all_obj:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS terms (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    crimean_tatar TEXT NOT NULL,
                    russian       TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS terms_fts
                USING fts5(crimean_tatar, russian, content='terms', content_rowid='id', tokenize='unicode61');
                CREATE TRIGGER IF NOT EXISTS terms_fts_insert AFTER INSERT ON terms BEGIN
                    INSERT INTO terms_fts(rowid, crimean_tatar, russian) VALUES (new.id, new.crimean_tatar, new.russian);
                END;
                CREATE TRIGGER IF NOT EXISTS terms_fts_delete AFTER DELETE ON terms BEGIN
                    INSERT INTO terms_fts(terms_fts, rowid, crimean_tatar, russian) VALUES ('delete', old.id, old.crimean_tatar, old.russian);
                END;
                CREATE TRIGGER IF NOT EXISTS terms_fts_update AFTER UPDATE ON terms BEGIN
                    INSERT INTO terms_fts(terms_fts, rowid, crimean_tatar, russian) VALUES ('delete', old.id, old.crimean_tatar, old.russian);
                    INSERT INTO terms_fts(rowid, crimean_tatar, russian) VALUES (new.id, new.crimean_tatar, new.russian);
                END;
            """)

        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        if "import_snapshots" not in tables:
            conn.executescript("""
                CREATE TABLE import_snapshots (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    import_id           INTEGER NOT NULL,
                    word_id             INTEGER NOT NULL,
                    action              TEXT NOT NULL,
                    prev_crimean_tatar  TEXT,
                    prev_russian        TEXT,
                    prev_part_of_speech TEXT,
                    prev_definition_ct  TEXT,
                    prev_definition_ru  TEXT,
                    prev_transcription  TEXT,
                    prev_tags           TEXT,
                    prev_is_verified    INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_import
                    ON import_snapshots(import_id);
            """)
        # Направление и примеры статьи в снимке — чтобы откат возвращал статью целиком
        snap_cols = {r[1] for r in conn.execute("PRAGMA table_info(import_snapshots)")}
        if "prev_entry_lang" not in snap_cols:
            conn.execute("ALTER TABLE import_snapshots ADD COLUMN prev_entry_lang TEXT")
        if "prev_examples" not in snap_cols:
            conn.execute("ALTER TABLE import_snapshots ADD COLUMN prev_examples TEXT")

    def _ensure_admin(self, conn):
        # Создаём admin только если его нет — НЕ перезаписываем пароль!
        row = conn.execute("SELECT id FROM users WHERE username='admin'").fetchone()
        if not row:
            pw_hash = self._hash_password("admin123")
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES ('admin', ?, 'admin')",
                (pw_hash,)
            )

    def _hash_password(self, password: str) -> str:
        salt = "ctat_dict_salt_2024"
        return hashlib.sha256(f"{salt}{password}".encode()).hexdigest()

    def verify_user(self, username: str, password: str) -> Optional[str]:
        """Returns user role if credentials valid, else None."""
        pw_hash = self._hash_password(password)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT role FROM users WHERE username=? AND password_hash=?",
                (username, pw_hash)
            ).fetchone()
        return row["role"] if row else None

    # ─── SEARCH ──────────────────────────────────────────────────────────────

    @staticmethod
    def _make_fts_query(q: str) -> str:
        """Безопасный FTS5-запрос: экранируем кавычки, оборачиваем в "...*"."""
        q_clean = q.strip().strip('.,;:')
        q_escaped = q_clean.replace('"', '""'  )
        return f'"{q_escaped}"*'

    def search(
        self,
        query: str,
        direction: str = "both",
        part_of_speech: str = "",
        limit: int = 0,           # 0 = без лимита для просмотра, число = лимит поиска
        offset: int = 0,
        letter: str = "",
    ) -> Tuple[List[Word], int]:
        """
        Поиск с приоритетом точного совпадения:
        1. Точное совпадение (= запрос)
        2. Начинается с запроса (LIKE q%)
        3. Содержит запрос (FTS5 по всем полям)
        Returns (results, total_count).
        """
        if not query.strip():
            return self.get_all(part_of_speech, limit, offset, letter=letter, direction=direction)

        q = query.strip().strip('.,;:')
        fts_query = self._make_fts_query(q)

        pos_filter_sql = "AND w.part_of_speech = ?" if part_of_speech else ""
        pos_param      = [part_of_speech] if part_of_speech else []
        seen_ids: set  = set()
        results: list  = []

        with self._connect() as conn:
            fav_sql = "EXISTS(SELECT 1 FROM favorites fv WHERE fv.word_id=w.id) as is_favorite"

            # ── 1. Точное совпадение ─────────────────────────────────────────
            if direction in ("ct_ru", "both"):
                rows = conn.execute(f"""
                    SELECT w.*, {fav_sql} FROM words w
                    WHERE w.crimean_tatar = ? COLLATE NOCASE {pos_filter_sql}
                """, [q] + pos_param).fetchall()
                for r in rows:
                    if r["id"] not in seen_ids:
                        seen_ids.add(r["id"])
                        results.append(r)

            if direction in ("ru_ct", "both"):
                rows = conn.execute(f"""
                    SELECT w.*, {fav_sql} FROM words w
                    WHERE w.russian = ? COLLATE NOCASE {pos_filter_sql}
                """, [q] + pos_param).fetchall()
                for r in rows:
                    if r["id"] not in seen_ids:
                        seen_ids.add(r["id"])
                        results.append(r)

            # ── 2. Начинается с запроса ──────────────────────────────────────
            like_q = q.replace("%", "\\%").replace("_", "\\_") + "%"

            if direction in ("ct_ru", "both"):
                rows = conn.execute(f"""
                    SELECT w.*, {fav_sql} FROM words w
                    WHERE w.crimean_tatar LIKE ? ESCAPE '\\' COLLATE NOCASE
                      AND w.crimean_tatar != ? COLLATE NOCASE
                      {pos_filter_sql}
                    ORDER BY length(w.crimean_tatar), w.crimean_tatar COLLATE CYRILLIC
                    LIMIT {limit if limit > 0 else 10000}
                """, [like_q, q] + pos_param).fetchall()
                for r in rows:
                    if r["id"] not in seen_ids:
                        seen_ids.add(r["id"])
                        results.append(r)

            if direction in ("ru_ct", "both"):
                rows = conn.execute(f"""
                    SELECT w.*, {fav_sql} FROM words w
                    WHERE w.russian LIKE ? ESCAPE '\\' COLLATE NOCASE
                      AND w.russian != ? COLLATE NOCASE
                      {pos_filter_sql}
                    ORDER BY length(w.russian), w.russian COLLATE CYRILLIC
                    LIMIT {limit if limit > 0 else 10000}
                """, [like_q, q] + pos_param).fetchall()
                for r in rows:
                    if r["id"] not in seen_ids:
                        seen_ids.add(r["id"])
                        results.append(r)

            # ── 3. FTS5 по всем полям (вхождение в перевод/определение) ──────
            try:
                fts_rows = conn.execute(f"""
                    SELECT w.*, {fav_sql}
                    FROM words_fts f
                    JOIN words w ON w.id = f.rowid
                    WHERE words_fts MATCH ? {pos_filter_sql}
                    ORDER BY rank
                    LIMIT {limit if limit > 0 else 10000}
                """, [fts_query] + pos_param).fetchall()
                for r in fts_rows:
                    if r["id"] not in seen_ids:
                        seen_ids.add(r["id"])
                        results.append(r)
            except Exception:
                pass   # FTS ошибка не роняет всё приложение

            # ── 4. FTS5 по примерам (поиск внутри карточек) ─────────────────
            try:
                ex_rows = conn.execute(f"""
                    SELECT w.*, {fav_sql}
                    FROM examples_fts ef
                    JOIN examples e ON e.id = ef.rowid
                    JOIN words w ON w.id = e.word_id
                    WHERE examples_fts MATCH ? {pos_filter_sql}
                    LIMIT {limit if limit > 0 else 10000}
                """, [fts_query] + pos_param).fetchall()
                for r in ex_rows:
                    if r["id"] not in seen_ids:
                        seen_ids.add(r["id"])
                        results.append(r)
            except Exception:
                pass

        # ── 5. Термины ───────────────────────────────────────────────────────
        term_results: list = []
        seen_term_ids: set = set()
        with self._connect() as conn:
            try:
                # точное совпадение
                for col in ("crimean_tatar", "russian"):
                    rows = conn.execute(
                        f"SELECT * FROM terms WHERE {col} = ? COLLATE NOCASE", [q]
                    ).fetchall()
                    for r in rows:
                        if r["id"] not in seen_term_ids:
                            seen_term_ids.add(r["id"])
                            term_results.append(r)
                # начинается с запроса
                like_q = q.replace("%", "\\%").replace("_", "\\_") + "%"
                for col in ("crimean_tatar", "russian"):
                    rows = conn.execute(
                        f"SELECT * FROM terms WHERE {col} LIKE ? ESCAPE '\\' COLLATE NOCASE"
                        f" AND {col} != ? COLLATE NOCASE"
                        f" ORDER BY length({col}), {col} COLLATE NOCASE",
                        [like_q, q]
                    ).fetchall()
                    for r in rows:
                        if r["id"] not in seen_term_ids:
                            seen_term_ids.add(r["id"])
                            term_results.append(r)
                # FTS по терминам
                fts_rows = conn.execute(f"""
                    SELECT t.*
                    FROM terms_fts tf
                    JOIN terms t ON t.id = tf.rowid
                    WHERE terms_fts MATCH ?
                    ORDER BY rank
                    LIMIT {limit if limit > 0 else 10000}
                """, [fts_query]).fetchall()
                for r in fts_rows:
                    if r["id"] not in seen_term_ids:
                        seen_term_ids.add(r["id"])
                        term_results.append(r)
            except Exception:
                pass

        word_count = len(results)
        total = word_count + len(term_results)
        combined = results + term_results
        if limit > 0:
            page = combined[offset: offset + limit]
        else:
            page = combined[offset:]
        words = []
        for i, r in enumerate(page):
            global_idx = offset + i
            if global_idx >= word_count:
                words.append(self._row_to_term(r))
            else:
                words.append(self._row_to_word(r))
        return words, total

    def get_words_admin(
        self,
        query: str = "",
        part_of_speech: str = "",
        limit: int = 500,
        offset: int = 0,
    ) -> Tuple[List[Word], int]:
        """Быстрая загрузка для AdminWindow — без медленного CYRILLIC collation."""
        with self._connect() as conn:
            fav = "EXISTS(SELECT 1 FROM favorites fv WHERE fv.word_id=w.id) as is_favorite"
            conditions: list = []
            params:     list = []

            if query:
                like_q = query.replace("%", r"\%").replace("_", r"\_") + "%"
                conditions.append(
                    "(w.crimean_tatar LIKE ? COLLATE NOCASE "
                    "OR w.russian LIKE ? COLLATE NOCASE)"
                )
                params.extend([like_q, like_q])

            if part_of_speech:
                conditions.append("w.part_of_speech=?")
                params.append(part_of_speech)

            where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

            total = conn.execute(
                f"SELECT COUNT(*) FROM words w {where}", params
            ).fetchone()[0]

            rows = conn.execute(f"""
                SELECT w.*, {fav} FROM words w
                {where}
                ORDER BY w.id
                LIMIT ? OFFSET ?
            """, params + [limit, offset]).fetchall()

        return [self._row_to_word(r) for r in rows], total

    def _search_paged(
        self,
        query: str,
        direction: str,
        part_of_speech: str,
        limit: int,
        offset: int,
    ) -> tuple:
        """Быстрый постраничный поиск напрямую через SQL с LIMIT/OFFSET."""
        with self._connect() as conn:
            fav = "EXISTS(SELECT 1 FROM favorites fv WHERE fv.word_id=w.id) as is_favorite"
            conditions = []
            params: list = []

            if direction == "ct_ru":
                conditions.append(
                    "(w.entry_lang='ct' OR w.entry_lang IS NULL OR w.entry_lang='')"
                )
                order_col = "LOWER(w.crimean_tatar)"
            elif direction == "ru_ct":
                conditions.append("w.entry_lang='ru'")
                order_col = "LOWER(w.russian)"
            else:  # both
                order_col = "LOWER(w.crimean_tatar)"

            if part_of_speech:
                conditions.append("w.part_of_speech=?")
                params.append(part_of_speech)

            like_q = query.replace("%", r"\%").replace("_", r"\_") + "%"
            conditions.append(
                "(w.crimean_tatar LIKE ? ESCAPE '\\' COLLATE NOCASE "
                "OR w.russian LIKE ? ESCAPE '\\' COLLATE NOCASE)"
            )
            params.extend([like_q, like_q])

            where = "WHERE " + " AND ".join(conditions)

            total = conn.execute(
                f"SELECT COUNT(*) FROM words w {where}", params
            ).fetchone()[0]

            rows = conn.execute(f"""
                SELECT w.*, {fav} FROM words w
                {where}
                ORDER BY {order_col} COLLATE CYRILLIC
                LIMIT ? OFFSET ?
            """, params + [limit, offset]).fetchall()

        return [self._row_to_word(r) for r in rows], total

    def get_all(
        self,
        part_of_speech: str = "",
        limit: int = 0,          # 0 = без лимита
        offset: int = 0,
        letter: str = "",
        direction: str = "ct_ru",
    ) -> Tuple[List[Word], int]:
        with self._connect() as conn:
            fav = "EXISTS(SELECT 1 FROM favorites fv WHERE fv.word_id=w.id) as is_favorite"
            conditions = []
            params: list = []

            # Фильтр по направлению
            if direction == "ct_ru":
                conditions.append(
                    "(w.entry_lang='ct' OR w.entry_lang IS NULL OR w.entry_lang='')"
                )
            elif direction == "ru_ct":
                conditions.append("w.entry_lang='ru'")
            # both = все слова, без фильтра

            if part_of_speech:
                conditions.append("w.part_of_speech=?")
                params.append(part_of_speech)

            if letter:
                # Фильтр по первой букве заголовка
                if direction == "ru_ct":
                    conditions.append(
                        "UPPER(SUBSTR(w.russian, 1, 1))=?"
                    )
                else:
                    conditions.append(
                        "UPPER(SUBSTR(w.crimean_tatar, 1, 1))=?"
                    )
                params.append(letter.upper())

            where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

            total = conn.execute(
                f"SELECT COUNT(*) FROM words w {where}", params
            ).fetchone()[0]

            # Сортировка по заголовку статьи
            if direction == "ru_ct":
                order_col = "LOWER(w.russian)"
            else:
                order_col = "LOWER(w.crimean_tatar)"
            # Для both используем КТ поле как основу сортировки

            # Лимит: 0 = все записи
            limit_sql = f"LIMIT {limit if limit > 0 else 10000} OFFSET {offset}" if limit > 0 else ""

            rows = conn.execute(f"""
                SELECT w.*, {fav}
                FROM words w
                {where}
                ORDER BY {order_col} COLLATE CYRILLIC
                {limit_sql}
            """, params).fetchall()

        return [self._row_to_word(r) for r in rows], total

    def get_word(self, word_id: int) -> Optional[Word]:
        if word_id >= TERM_ID_OFFSET:
            real_id = word_id - TERM_ID_OFFSET
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM terms WHERE id=?", (real_id,)
                ).fetchone()
            return self._row_to_term(row) if row else None

        with self._connect() as conn:
            row = conn.execute("""
                SELECT w.*,
                       EXISTS(SELECT 1 FROM favorites fv WHERE fv.word_id=w.id) as is_favorite
                FROM words w WHERE w.id=?
            """, (word_id,)).fetchone()
            if not row:
                return None
            word = self._row_to_word(row)
            ex_rows = conn.execute(
                "SELECT * FROM examples WHERE word_id=? ORDER BY sort_order",
                (word_id,)
            ).fetchall()
            word.examples = [self._row_to_example(e) for e in ex_rows]
        return word


    # ── Фразеологизмы ─────────────────────────────────────────────────────────

    def search_phraseology(self, query: str = "", direction: str = "ct_ru",
                           limit: int = 200, offset: int = 0) -> Tuple[list, int]:
        return self._search_extra("phraseology", query, direction, limit, offset)

    def search_collocations(self, query: str = "", direction: str = "ct_ru",
                            limit: int = 200, offset: int = 0) -> Tuple[list, int]:
        return self._search_extra("collocations", query, direction, limit, offset)

    def _search_extra(self, table: str, query: str, direction: str,
                      limit: int, offset: int) -> Tuple[list, int]:
        with self._connect() as conn:
            conditions = []
            params: list = []

            if direction == "ct_ru":
                conditions.append("(entry_lang='ct' OR entry_lang IS NULL OR entry_lang='')")
            elif direction == "ru_ct":
                conditions.append("entry_lang='ru'")

            if query:
                like_q = query + "%"
                conditions.append(
                    "(crimean_tatar LIKE ? COLLATE NOCASE OR russian LIKE ? COLLATE NOCASE)"
                )
                params.extend([like_q, like_q])

            where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

            total = conn.execute(
                f"SELECT COUNT(*) FROM {table} {where}", params
            ).fetchone()[0]

            rows = conn.execute(f"""
                SELECT * FROM {table} {where}
                ORDER BY crimean_tatar COLLATE CYRILLIC
                LIMIT ? OFFSET ?
            """, params + [limit, offset]).fetchall()

        return [dict(r) for r in rows], total

    def add_extra_entry(self, table: str, ct: str, ru: str,
                        definition: str = "", example: str = "",
                        category: str = "", entry_lang: str = "ct") -> int:
        with self._connect() as conn:
            cur = conn.execute(f"""
                INSERT INTO {table} (crimean_tatar, russian, definition, example,
                                     category, entry_lang)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (ct, ru, definition, example, category, entry_lang))
            return cur.lastrowid

    def delete_extra_entry(self, table: str, entry_id: int):
        with self._connect() as conn:
            conn.execute(f"DELETE FROM {table} WHERE id=?", (entry_id,))

    def get_extra_count(self, table: str) -> int:
        with self._connect() as conn:
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def import_extra_from_file(self, table: str, filepath: str,
                                direction: str = "ct_ru") -> Tuple[int, int, int]:
        """
        Импорт в phraseology / collocations.
        Поддерживает простой формат: 2 колонки (КТ | РУ) без заголовков,
        а также стандартный формат основного словаря.
        """
        from pathlib import Path
        ext = Path(filepath).suffix.lower()
        added = failed = 0
        entry_lang = "ru" if direction == "ru_ct" else "ct"

        try:
            if ext in (".xlsx", ".xls"):
                import openpyxl
                wb = openpyxl.load_workbook(filepath, data_only=True)
                ws = wb.active
                for row in ws.iter_rows(values_only=True):
                    try:
                        # Колонка 0 — КТ (или РУ если direction=ru_ct)
                        # Колонка 1 — перевод
                        col0 = str(row[0] or "").strip().replace("\xa0", " ").strip()
                        col1 = str(row[1] or "").strip().replace("\xa0", " ").strip() if len(row) > 1 else ""
                        if not col0 or not col1:
                            continue
                        if direction == "ru_ct":
                            ct, ru = col1, col0
                        else:
                            ct, ru = col0, col1
                        # Колонка 2 — пояснение (опционально)
                        defn = str(row[2] or "").strip() if len(row) > 2 else ""
                        self.add_extra_entry(table, ct, ru, defn, "", "", entry_lang)
                        added += 1
                    except Exception:
                        failed += 1

            elif ext in (".docx", ".doc"):
                import docx
                doc = docx.Document(filepath)
                for para in doc.paragraphs:
                    text = para.text.strip()
                    if not text or "—" not in text and "-" not in text:
                        continue
                    # Разделитель: — или -
                    for sep in [" — ", " - ", "—", "-"]:
                        if sep in text:
                            parts = text.split(sep, 1)
                            ct = parts[0].strip()
                            ru = parts[1].strip()
                            if ct and ru:
                                self.add_extra_entry(table, ct, ru, "", "", "", entry_lang)
                                added += 1
                            break
            else:
                return 0, 0, 1

        except Exception as e:
            return added, 0, failed + 1

        return added, 0, failed

    def get_favorites(self) -> List[Word]:
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT w.*, 1 as is_favorite
                FROM favorites f
                JOIN words w ON w.id = f.word_id
                ORDER BY f.added_at DESC
            """).fetchall()
        return [self._row_to_word(r) for r in rows]

    def get_stats(self) -> dict:
        with self._connect() as conn:
            words_total = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
            terms_total = conn.execute("SELECT COUNT(*) FROM terms").fetchone()[0]
            verified = conn.execute("SELECT COUNT(*) FROM words WHERE is_verified=1").fetchone()[0]
            pos_counts = conn.execute("""
                SELECT part_of_speech, COUNT(*) as cnt
                FROM words GROUP BY part_of_speech ORDER BY cnt DESC
            """).fetchall()
        return {
            "total": words_total + terms_total,
            "words": words_total,
            "terms": terms_total,
            "verified": verified,
            "pos_counts": [(r["part_of_speech"] or "—", r["cnt"]) for r in pos_counts],
        }

    def get_word_of_day(self) -> Optional[Word]:
        """Возвращает слово дня — детерминировано по дате."""
        import datetime
        day_num = (datetime.date.today() - datetime.date(2024, 1, 1)).days
        with self._connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM words"
            ).fetchone()[0]
            if not total:
                return None
            offset = day_num % total
            row = conn.execute(
                "SELECT * FROM words LIMIT 1 OFFSET ?",
                (offset,)
            ).fetchone()
        return self._row_to_word(row) if row else None

    # ─── CRUD ────────────────────────────────────────────────────────────────

    def add_word(self, word: Word) -> int:
        with self._connect() as conn:
            cur = conn.execute("""
                INSERT INTO words
                    (crimean_tatar, russian, part_of_speech, definition_ct,
                     definition_ru, transcription, tags, is_verified, entry_lang)
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (
                word.crimean_tatar, word.russian, word.part_of_speech,
                word.definition_ct, word.definition_ru, word.transcription,
                word.tags, int(word.is_verified),
                # раньше не сохранялось: статья РУ→КТ из карточки становилась КТ→РУ
                getattr(word, "entry_lang", "ct") or "ct",
            ))
            word_id = cur.lastrowid
            for ex in word.examples:
                conn.execute(
                    "INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                    (word_id, ex.crimean_tatar, ex.russian, ex.sort_order)
                )
        return word_id

    def update_word(self, word: Word) -> bool:
        with self._connect() as conn:
            conn.execute("""
                UPDATE words SET
                    crimean_tatar=?, russian=?, part_of_speech=?,
                    definition_ct=?, definition_ru=?, transcription=?,
                    tags=?, is_verified=?, entry_lang=?, updated_at=datetime('now')
                WHERE id=?
            """, (
                word.crimean_tatar, word.russian, word.part_of_speech,
                word.definition_ct, word.definition_ru, word.transcription,
                word.tags, int(word.is_verified),
                getattr(word, "entry_lang", "ct") or "ct",
                word.id,
            ))
            conn.execute("DELETE FROM examples WHERE word_id=?", (word.id,))
            for i, ex in enumerate(word.examples):
                conn.execute(
                    "INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                    (word.id, ex.crimean_tatar, ex.russian, i)
                )
        return True

    def delete_word(self, word_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM words WHERE id=?", (word_id,))
        return True

    def delete_words(self, word_ids: List[int]) -> int:
        with self._connect() as conn:
            placeholders = ",".join("?" * len(word_ids))
            conn.execute(f"DELETE FROM words WHERE id IN ({placeholders})", word_ids)
        return len(word_ids)

    def bulk_insert(
        self,
        words: List[dict],
        import_id: int = 0,
        direction: str = "ct_ru",        # "ct_ru" или "ru_ct"
    ) -> Tuple[int, int, int]:
        """
        Вставляет слова пачкой. Сохраняет снимки для возможности отката.
        direction определяет по какому полю искать дубликаты:
          ct_ru → ищем дубликат по crimean_tatar (основной ключ)
          ru_ct → ищем дубликат по russian (русское слово = ключ)
        Returns (added, updated, failed).
        """
        added = updated = failed = 0
        # При РУ→КТ ключ дедупликации — русское слово
        key_field = "russian" if direction == "ru_ct" else "crimean_tatar"

        with self._connect() as conn:
            for w in words:
                try:
                    ct = w.get("crimean_tatar", "").strip()
                    ru = w.get("russian", "").strip()
                    if not ct or not ru:
                        failed += 1
                        continue

                    key_val  = ru if direction == "ru_ct" else ct
                    entry_lang = "ru" if direction == "ru_ct" else "ct"
                    # Дубликат ищем только среди статей того же направления: иначе РУ→КТ импорт с заглавием
                    # «благоустроенный» находил КТ→РУ статью «абаданлашкъан — благоустроенный» (там это перевод)
                    # и превращал её в РУ→КТ — так 13.04.2026 из части КТ→РУ пропало 1 587 статей.
                    lang_sql = "entry_lang='ru'" if entry_lang == "ru" else "(entry_lang='ct' OR entry_lang IS NULL OR entry_lang='')"
                    existing = conn.execute(
                        f"SELECT * FROM words WHERE {key_field}=? COLLATE NOCASE AND {lang_sql}",
                        (key_val,)
                    ).fetchone()

                    if existing:
                        # Сохраняем снимок ПЕРЕД обновлением (с направлением — откат вернёт и его)
                        if import_id:
                            conn.execute("""
                                INSERT INTO import_snapshots
                                    (import_id, word_id, action,
                                     prev_crimean_tatar, prev_russian,
                                     prev_part_of_speech, prev_definition_ct,
                                     prev_definition_ru, prev_transcription,
                                     prev_tags, prev_is_verified, prev_entry_lang)
                                VALUES (?,?,'updated',?,?,?,?,?,?,?,?,?)
                            """, (
                                import_id, existing["id"],
                                existing["crimean_tatar"], existing["russian"],
                                existing["part_of_speech"], existing["definition_ct"],
                                existing["definition_ru"], existing["transcription"],
                                existing["tags"], existing["is_verified"], existing["entry_lang"],
                            ))
                        # Обновляется текст статьи: в КТ→РУ — russian, в РУ→КТ — crimean_tatar (раньше РУ→КТ
                        # импорт перевод не обновлял вовсе — менял только уже совпавшее заглавие).
                        conn.execute("""
                            UPDATE words SET crimean_tatar=?, russian=?,
                                -- пустая колонка в файле импорта не стирает то, что уже есть в статье
                                part_of_speech=COALESCE(NULLIF(?, ''), part_of_speech),
                                definition_ct=COALESCE(NULLIF(?, ''), definition_ct),
                                definition_ru=COALESCE(NULLIF(?, ''), definition_ru),
                                transcription=COALESCE(NULLIF(?, ''), transcription),
                                tags=COALESCE(NULLIF(?, ''), tags), import_id=?,
                                entry_lang=?, updated_at=datetime('now')
                            WHERE id=?
                        """, (
                            ct,
                            ru,
                            w.get("part_of_speech", ""),
                            w.get("definition_ct", ""),
                            w.get("definition_ru", ""),
                            w.get("transcription", ""),
                            w.get("tags", ""),
                            import_id or None,
                            entry_lang,
                            existing["id"],
                        ))
                        updated += 1
                    else:
                        cur = conn.execute("""
                            INSERT INTO words
                                (crimean_tatar, russian, part_of_speech,
                                 definition_ct, definition_ru,
                                 transcription, tags, import_id, entry_lang)
                            VALUES (?,?,?,?,?,?,?,?,?)
                        """, (
                            ct, ru,
                            w.get("part_of_speech", ""),
                            w.get("definition_ct", ""),
                            w.get("definition_ru", ""),
                            w.get("transcription", ""),
                            w.get("tags", ""),
                            import_id or None,
                            entry_lang,
                        ))
                        # Снимок для новых слов (prev_* = NULL)
                        if import_id:
                            conn.execute("""
                                INSERT INTO import_snapshots
                                    (import_id, word_id, action)
                                VALUES (?,?,'added')
                            """, (import_id, cur.lastrowid))
                        added += 1
                except Exception:
                    failed += 1
        return added, updated, failed

    # ── Откат импорта ─────────────────────────────────────────────────────────

    def rollback_import(self, import_id: int) -> Tuple[int, int]:
        """
        Откатывает импорт:
        - Удаляет слова с action='added'
        - Восстанавливает слова с action='updated' из снимков
        Returns (deleted, restored).
        """
        deleted = restored = 0
        with self._connect() as conn:
            snaps = conn.execute(
                "SELECT * FROM import_snapshots WHERE import_id=? ORDER BY id DESC",
                (import_id,)
            ).fetchall()

            for s in snaps:
                if s["action"] == "added":
                    conn.execute("DELETE FROM words WHERE id=?", (s["word_id"],))
                    deleted += 1
                elif s["action"] == "updated":
                    # Восстанавливаем предыдущее состояние
                    prev_lang = s["prev_entry_lang"] if "prev_entry_lang" in s.keys() else None
                    conn.execute("""
                        UPDATE words SET
                            crimean_tatar=?, russian=?, part_of_speech=?,
                            definition_ct=?, definition_ru=?,
                            transcription=?, tags=?, is_verified=?,
                            import_id=NULL, entry_lang=COALESCE(?, entry_lang)
                        WHERE id=?
                    """, (
                        s["prev_crimean_tatar"],
                        s["prev_russian"],
                        s["prev_part_of_speech"],
                        s["prev_definition_ct"],
                        s["prev_definition_ru"],
                        s["prev_transcription"],
                        s["prev_tags"],
                        s["prev_is_verified"],
                        prev_lang,
                        s["word_id"],
                    ))
                    # Примеры «как было»: снимок хранит их списком ([] — примеров не было); NULL — старые
                    # снимки без примеров, тогда примеры статьи не трогаем.
                    if "prev_examples" in s.keys() and s["prev_examples"] is not None:
                        import json as _json
                        conn.execute("DELETE FROM examples WHERE word_id=?", (s["word_id"],))
                        for i, (ex_ct, ex_ru) in enumerate(_json.loads(s["prev_examples"])):
                            conn.execute(
                                "INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                                (s["word_id"], ex_ct, ex_ru, i))
                    restored += 1
                elif s["action"] == "deleted":
                    # Удалённая статья (вкладка «Сверка с Qırım Tilim») — возвращаем с тем же id и примерами
                    keys = s.keys()
                    conn.execute("""
                        INSERT OR IGNORE INTO words
                            (id, crimean_tatar, russian, part_of_speech, definition_ct, definition_ru,
                             transcription, tags, is_verified, entry_lang)
                        VALUES (?,?,?,?,?,?,?,?,?,?)
                    """, (
                        s["word_id"], s["prev_crimean_tatar"], s["prev_russian"], s["prev_part_of_speech"],
                        s["prev_definition_ct"], s["prev_definition_ru"], s["prev_transcription"],
                        s["prev_tags"], s["prev_is_verified"],
                        (s["prev_entry_lang"] if "prev_entry_lang" in keys else None) or "ct",
                    ))
                    if "prev_examples" in keys and s["prev_examples"]:
                        import json as _json
                        for i, (ex_ct, ex_ru) in enumerate(_json.loads(s["prev_examples"])):
                            conn.execute(
                                "INSERT INTO examples (word_id, crimean_tatar, russian, sort_order) VALUES (?,?,?,?)",
                                (s["word_id"], ex_ct, ex_ru, i))
                    restored += 1

            # Помечаем импорт как откатанный
            conn.execute(
                "UPDATE import_log SET status='rolled_back' WHERE id=?",
                (import_id,)
            )
            # Удаляем снимки — они больше не нужны
            conn.execute(
                "DELETE FROM import_snapshots WHERE import_id=?",
                (import_id,)
            )

        self.rebuild_fts()
        return deleted, restored

    def can_rollback(self, import_id: int) -> bool:
        """True если для этого импорта есть снимки и статус не rolled_back."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status FROM import_log WHERE id=?", (import_id,)
            ).fetchone()
            if not row or row["status"] == "rolled_back":
                return False
            count = conn.execute(
                "SELECT COUNT(*) FROM import_snapshots WHERE import_id=?",
                (import_id,)
            ).fetchone()[0]
        return count > 0

    def get_rollback_preview(self, import_id: int) -> dict:
        """Возвращает статистику того, что будет откатано."""
        with self._connect() as conn:
            imp = conn.execute(
                "SELECT * FROM import_log WHERE id=?", (import_id,)
            ).fetchone()
            if not imp:
                return {}
            added = conn.execute(
                "SELECT COUNT(*) FROM import_snapshots WHERE import_id=? AND action='added'",
                (import_id,)
            ).fetchone()[0]
            updated = conn.execute(
                "SELECT COUNT(*) FROM import_snapshots WHERE import_id=? AND action IN ('updated','deleted')",
                (import_id,)
            ).fetchone()[0]
            # Примеры слов для показа
            samples = conn.execute("""
                SELECT s.action, w.crimean_tatar, w.russian
                FROM import_snapshots s
                LEFT JOIN words w ON w.id = s.word_id
                WHERE s.import_id=? LIMIT 8
            """, (import_id,)).fetchall()
        return {
            "import_id":  import_id,
            "filename":   imp["filename"],
            "imported_at": imp["imported_at"],
            "to_delete":  added,
            "to_restore": updated,
            "samples":    [dict(s) for s in samples],
        }

    # ─── FAVORITES ───────────────────────────────────────────────────────────

    def toggle_favorite(self, word_id: int) -> bool:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM favorites WHERE word_id=?", (word_id,)
            ).fetchone()
            if existing:
                conn.execute("DELETE FROM favorites WHERE word_id=?", (word_id,))
                return False
            else:
                conn.execute("INSERT INTO favorites (word_id) VALUES (?)", (word_id,))
                return True

    # ─── SEARCH HISTORY ──────────────────────────────────────────────────────

    def add_to_history(self, query: str, direction: str):
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO search_history (query, direction) VALUES (?,?)",
                (query, direction)
            )
            # Keep only last 100
            conn.execute("""
                DELETE FROM search_history WHERE id NOT IN (
                    SELECT id FROM search_history ORDER BY id DESC LIMIT 100
                )
            """)

    def get_history(self, limit: int = 20) -> List[dict]:
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT DISTINCT query, direction FROM search_history
                ORDER BY id DESC LIMIT ?
            """, (limit,)).fetchall()
        return [{"query": r["query"], "direction": r["direction"]} for r in rows]

    # ─── IMPORT LOG ──────────────────────────────────────────────────────────

    def create_import_record(
        self, filename: str, file_type: str, direction: str = "ct_ru"
    ) -> int:
        """Создаёт запись импорта со статусом pending, возвращает import_id."""
        with self._connect() as conn:
            cur = conn.execute("""
                INSERT INTO import_log
                    (filename, file_type, words_added, words_updated,
                     words_failed, status, direction)
                VALUES (?,?,0,0,0,'pending',?)
            """, (filename, file_type, direction))
            return cur.lastrowid

    def finish_import_record(
        self, import_id: int,
        added: int, updated: int, failed: int,
        status: str = "success", error: str = ""
    ):
        """Обновляет запись импорта после завершения."""
        with self._connect() as conn:
            conn.execute("""
                UPDATE import_log SET
                    words_added=?, words_updated=?, words_failed=?,
                    status=?, error_message=?
                WHERE id=?
            """, (added, updated, failed, status, error, import_id))

    def log_import(
        self, filename: str, file_type: str,
        added: int, updated: int, failed: int,
        status: str = "success", error: str = ""
    ):
        """Устаревший метод — оставлен для обратной совместимости."""
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO import_log
                    (filename, file_type, words_added, words_updated, words_failed, status, error_message)
                VALUES (?,?,?,?,?,?,?)
            """, (filename, file_type, added, updated, failed, status, error))

    def get_import_log(self, limit: int = 50) -> List[dict]:
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM import_log ORDER BY imported_at DESC LIMIT ?
            """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ─── USER MANAGEMENT ─────────────────────────────────────────────────────

    def get_users(self) -> List[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, username, role, created_at FROM users"
            ).fetchall()
        return [dict(r) for r in rows]

    def add_user(self, username: str, password: str, role: str = "editor") -> bool:
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?,?,?)",
                    (username, self._hash_password(password), role)
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def change_password(self, user_id: int, new_password: str) -> bool:
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (self._hash_password(new_password), user_id)
            )
        return True

    def delete_user(self, user_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM users WHERE id=? AND username!='admin'", (user_id,))
        return True

    # ─── HELPERS ─────────────────────────────────────────────────────────────

    def _row_to_word(self, row) -> Word:
        d = dict(row)
        return Word(
            id=d["id"],
            crimean_tatar=d["crimean_tatar"],
            russian=d["russian"],
            part_of_speech=d.get("part_of_speech", ""),
            definition_ct=d.get("definition_ct", ""),
            definition_ru=d.get("definition_ru", ""),
            transcription=d.get("transcription", ""),
            tags=d.get("tags", ""),
            is_verified=bool(d.get("is_verified", 0)),
            created_at=d.get("created_at", ""),
            updated_at=d.get("updated_at", ""),
            is_favorite=bool(d.get("is_favorite", 0)),
            entry_lang=d.get("entry_lang", "ct") or "ct",
        )

    def _row_to_term(self, row) -> Word:
        d = dict(row)
        return Word(
            id=d["id"] + TERM_ID_OFFSET,
            crimean_tatar=d["crimean_tatar"],
            russian=d["russian"],
            tags="термин",
        )

    def _row_to_example(self, row) -> Example:
        d = dict(row)
        return Example(
            id=d["id"],
            word_id=d["word_id"],
            crimean_tatar=d["crimean_tatar"],
            russian=d["russian"],
            sort_order=d.get("sort_order", 0),
        )

    def rebuild_fts(self):
        """Rebuild FTS index (use after bulk import)."""
        with self._connect() as conn:
            conn.execute("INSERT INTO words_fts(words_fts) VALUES('rebuild')")
            conn.execute("INSERT INTO examples_fts(examples_fts) VALUES('rebuild')")
            conn.execute("INSERT INTO terms_fts(terms_fts) VALUES('rebuild')")

    def import_terms_from_folder(self, folder: Path) -> Tuple[int, int]:
        """Импортирует термины из всех .xlsx в папке. Возвращает (добавлено, пропущено)."""
        import openpyxl
        added = 0
        skipped = 0
        with self._connect() as conn:
            existing = {
                (r[0].strip().lower(), r[1].strip().lower())
                for r in conn.execute("SELECT crimean_tatar, russian FROM terms").fetchall()
            }
            batch = []
            for xlsx in sorted(folder.glob("*.xlsx")):
                try:
                    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
                    for sheet in wb.worksheets:
                        for row in sheet.iter_rows(values_only=True):
                            ct = str(row[0]).strip() if row[0] is not None else ""
                            ru = str(row[1]).strip() if len(row) > 1 and row[1] is not None else ""
                            if not ct or not ru:
                                continue
                            key = (ct.lower(), ru.lower())
                            if key in existing:
                                skipped += 1
                            else:
                                existing.add(key)
                                batch.append((ct, ru))
                                added += 1
                except Exception:
                    pass
            if batch:
                conn.executemany(
                    "INSERT INTO terms (crimean_tatar, russian) VALUES (?, ?)", batch
                )
        if added:
            self.rebuild_fts()
        return added, skipped

    # ── Лог активности ───────────────────────────────────────────────────────

    def log_activity(self, username: str, role: str, action: str, details: str = ""):
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO activity_log (username, role, action, details) VALUES (?,?,?,?)",
                    (username, role, action, details)
                )
        except Exception:
            pass

    def get_activity_log(self, limit: int = 500, offset: int = 0) -> list:
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM activity_log
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
            return [dict(r) for r in rows]

    def get_activity_count(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM activity_log").fetchone()[0]

    def vacuum(self):
        with self._connect() as conn:
            conn.execute("VACUUM")
