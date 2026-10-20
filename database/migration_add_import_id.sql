-- Миграция: добавляем import_id в words и snapshot таблицу для отката
-- Выполняется автоматически при старте если колонка отсутствует

ALTER TABLE words ADD COLUMN import_id INTEGER DEFAULT NULL
    REFERENCES import_log(id) ON DELETE SET NULL;

-- Снимки состояния слов до изменения (для отката обновлённых слов)
CREATE TABLE IF NOT EXISTS import_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id       INTEGER NOT NULL REFERENCES import_log(id) ON DELETE CASCADE,
    word_id         INTEGER NOT NULL,
    action          TEXT NOT NULL,        -- 'added' | 'updated'
    -- Состояние ДО изменения (NULL для action='added')
    prev_crimean_tatar  TEXT,
    prev_russian        TEXT,
    prev_part_of_speech TEXT,
    prev_definition_ct  TEXT,
    prev_definition_ru  TEXT,
    prev_transcription  TEXT,
    prev_tags           TEXT,
    prev_is_verified    INTEGER
);

CREATE INDEX IF NOT EXISTS idx_snapshots_import ON import_snapshots(import_id);
