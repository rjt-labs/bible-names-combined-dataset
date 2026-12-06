-- Bible translations keyed to the canonical KJV/English verse inventory.
-- Safe to re-run before etl/load_web.py. Translation text remains distinct
-- from verse.kjv_text and carries source-edition provenance.

BEGIN;

CREATE TABLE IF NOT EXISTS bible_translation (
    id                 text PRIMARY KEY,
    name               text NOT NULL,
    abbreviation       text NOT NULL UNIQUE,
    language_code      text NOT NULL,
    dialect            text,
    edition            text NOT NULL,
    source_url         text NOT NULL,
    source_format      text NOT NULL,
    source_sha256      text NOT NULL,
    license_name       text NOT NULL,
    license_url        text NOT NULL,
    versification_note text,
    loaded_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS verse_translation (
    translation_id text NOT NULL REFERENCES bible_translation(id) ON DELETE CASCADE,
    verse_id       text NOT NULL REFERENCES verse(id) ON DELETE CASCADE,
    source_ref     text NOT NULL,
    verse_text     text,
    status         text NOT NULL DEFAULT 'present',
    PRIMARY KEY (translation_id, verse_id),
    UNIQUE (translation_id, source_ref),
    CONSTRAINT verse_translation_text_status_ck CHECK (
        (status = 'present' AND btrim(verse_text) <> '')
        OR (status = 'omitted' AND verse_text IS NULL)
    )
);

-- Upgrade the initial local table shape if this migration was already applied.
ALTER TABLE verse_translation ALTER COLUMN verse_text DROP NOT NULL;
ALTER TABLE verse_translation ADD COLUMN IF NOT EXISTS status text;
UPDATE verse_translation SET status = 'present' WHERE status IS NULL;
ALTER TABLE verse_translation ALTER COLUMN status SET DEFAULT 'present';
ALTER TABLE verse_translation ALTER COLUMN status SET NOT NULL;
ALTER TABLE verse_translation
    DROP CONSTRAINT IF EXISTS verse_translation_verse_text_check;
ALTER TABLE verse_translation
    DROP CONSTRAINT IF EXISTS verse_translation_text_status_ck;
ALTER TABLE verse_translation
    ADD CONSTRAINT verse_translation_text_status_ck CHECK (
        (status = 'present' AND btrim(verse_text) <> '')
        OR (status = 'omitted' AND verse_text IS NULL)
    );
CREATE INDEX IF NOT EXISTS verse_translation_verse_idx
    ON verse_translation (verse_id);

COMMIT;
