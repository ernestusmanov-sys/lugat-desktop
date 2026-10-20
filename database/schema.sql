-- Крымскотатарско-русский словарь: схема базы данных
-- Версия 1.0

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- Основная таблица слов
CREATE TABLE IF NOT EXISTS words (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    crimean_tatar    TEXT NOT NULL,
    russian          TEXT NOT NULL,
    part_of_speech   TEXT DEFAULT '',
    definition_ct    TEXT DEFAULT '',
    definition_ru    TEXT DEFAULT '',
    transcription    TEXT DEFAULT '',
    tags             TEXT DEFAULT '',
    is_verified      INTEGER DEFAULT 0,
    created_at       TEXT DEFAULT (datetime('now')),
    updated_at       TEXT DEFAULT (datetime('now'))
);

-- Примеры предложений
CREATE TABLE IF NOT EXISTS examples (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id          INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    crimean_tatar    TEXT NOT NULL,
    russian          TEXT NOT NULL,
    sort_order       INTEGER DEFAULT 0
);

-- Синонимы
CREATE TABLE IF NOT EXISTS synonyms (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id          INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    synonym_word_id  INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE
);

-- Пользователи (администраторы)
CREATE TABLE IF NOT EXISTS users (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    username         TEXT NOT NULL UNIQUE,
    password_hash    TEXT NOT NULL,
    role             TEXT DEFAULT 'editor',
    created_at       TEXT DEFAULT (datetime('now'))
);

-- Лог импорта
CREATE TABLE IF NOT EXISTS import_log (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    filename         TEXT NOT NULL,
    file_type        TEXT NOT NULL,
    words_added      INTEGER DEFAULT 0,
    words_updated    INTEGER DEFAULT 0,
    words_failed     INTEGER DEFAULT 0,
    status           TEXT DEFAULT 'pending',
    error_message    TEXT DEFAULT '',
    imported_at      TEXT DEFAULT (datetime('now'))
);

-- История поиска
CREATE TABLE IF NOT EXISTS search_history (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    query            TEXT NOT NULL,
    direction        TEXT DEFAULT 'ct_ru',
    searched_at      TEXT DEFAULT (datetime('now'))
);

-- Избранное
CREATE TABLE IF NOT EXISTS favorites (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id          INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    added_at         TEXT DEFAULT (datetime('now')),
    UNIQUE(word_id)
);

-- FTS5 виртуальная таблица для быстрого полнотекстового поиска
CREATE VIRTUAL TABLE IF NOT EXISTS words_fts USING fts5(
    crimean_tatar,
    russian,
    part_of_speech,
    content='words',
    content_rowid='id',
    tokenize='unicode61'
);

-- Триггеры для синхронизации FTS
CREATE TRIGGER IF NOT EXISTS words_fts_insert AFTER INSERT ON words BEGIN
    INSERT INTO words_fts(rowid, crimean_tatar, russian, part_of_speech)
    VALUES (new.id, new.crimean_tatar, new.russian, new.part_of_speech);
END;

CREATE TRIGGER IF NOT EXISTS words_fts_delete AFTER DELETE ON words BEGIN
    INSERT INTO words_fts(words_fts, rowid, crimean_tatar, russian, part_of_speech)
    VALUES ('delete', old.id, old.crimean_tatar, old.russian, old.part_of_speech);
END;

CREATE TRIGGER IF NOT EXISTS words_fts_update AFTER UPDATE ON words BEGIN
    INSERT INTO words_fts(words_fts, rowid, crimean_tatar, russian, part_of_speech)
    VALUES ('delete', old.id, old.crimean_tatar, old.russian, old.part_of_speech);
    INSERT INTO words_fts(rowid, crimean_tatar, russian, part_of_speech)
    VALUES (new.id, new.crimean_tatar, new.russian, new.part_of_speech);
END;

CREATE TRIGGER IF NOT EXISTS words_updated_at AFTER UPDATE ON words BEGIN
    UPDATE words SET updated_at = datetime('now') WHERE id = new.id;
END;

-- Индексы для быстрого поиска
CREATE INDEX IF NOT EXISTS idx_words_ct ON words(crimean_tatar COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_words_ru ON words(russian COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_words_pos ON words(part_of_speech);
CREATE INDEX IF NOT EXISTS idx_examples_word ON examples(word_id);
CREATE INDEX IF NOT EXISTS idx_favorites_word ON favorites(word_id);

-- Администратор по умолчанию (пароль: admin123)
INSERT OR IGNORE INTO users (username, password_hash, role)
VALUES ('admin', '858d77fba1f84cde4becf37bdd70040d1b37f58dafa5d186dd306c3ad8481338', 'admin');

-- Фразеологизмы
CREATE TABLE IF NOT EXISTS phraseology (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    crimean_tatar TEXT NOT NULL,
    russian       TEXT NOT NULL,
    definition    TEXT DEFAULT '',
    example       TEXT DEFAULT '',
    category      TEXT DEFAULT '',
    is_verified   INTEGER DEFAULT 0,
    entry_lang    TEXT DEFAULT 'ct',
    created_at    TEXT DEFAULT (datetime('now')),
    updated_at    TEXT DEFAULT (datetime('now')),
    import_id     INTEGER DEFAULT 0
);

-- Устойчивые словосочетания
CREATE TABLE IF NOT EXISTS collocations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    crimean_tatar TEXT NOT NULL,
    russian       TEXT NOT NULL,
    definition    TEXT DEFAULT '',
    example       TEXT DEFAULT '',
    category      TEXT DEFAULT '',
    is_verified   INTEGER DEFAULT 0,
    entry_lang    TEXT DEFAULT 'ct',
    created_at    TEXT DEFAULT (datetime('now')),
    updated_at    TEXT DEFAULT (datetime('now')),
    import_id     INTEGER DEFAULT 0
);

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

-- Лог активности администраторов
CREATE TABLE IF NOT EXISTS activity_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT NOT NULL,
    role       TEXT NOT NULL DEFAULT '',
    action     TEXT NOT NULL,
    details    TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now'))
);

-- Термины (отдельная таблица)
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

CREATE VIRTUAL TABLE IF NOT EXISTS phraseology_fts
USING fts5(crimean_tatar, russian, content='phraseology', content_rowid='id');

CREATE VIRTUAL TABLE IF NOT EXISTS collocations_fts
USING fts5(crimean_tatar, russian, content='collocations', content_rowid='id');
