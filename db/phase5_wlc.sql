-- Phase 5: OpenScriptures Westminster Leningrad Codex (morphhb). Safe to re-run.
-- A parallel Hebrew tagging (independent of STEP's TAHOT), kept in its own table.
-- Run before load_wlc.py.

BEGIN;

DROP TABLE IF EXISTS wlc_word CASCADE;
CREATE TABLE wlc_word (
    id           bigserial PRIMARY KEY,
    book_num     integer,          -- 1..39 (Hebrew OT)
    chapter      integer,
    verse        integer,
    word_pos     integer,          -- position within the verse
    ref          text,             -- OSIS ref, e.g. 'Ruth.1.1' (Hebrew/MT versification)
    oshb_id      text,             -- OpenScriptures word id (stable; ETCBC bridging key)
    surface      text,             -- Hebrew surface (with / morpheme separators)
    lemma        text,             -- raw OSHB lemma, e.g. 'l/1481 a'
    prefix       text,             -- morphological prefix(es), e.g. 'l'
    strong       text,             -- normalized base Strong, e.g. 'H1481'
    strong_full  text,             -- incl. OS BDB letter, e.g. 'H1481A'
    morph        text,             -- OSHB morphology, e.g. 'HR/Vqc'
    verse_id     text              -- FK to verse.id where alignable (nullable)
);
CREATE INDEX wlc_bcv_idx     ON wlc_word (book_num, chapter, verse, word_pos);
CREATE INDEX wlc_strong_idx  ON wlc_word (strong);
CREATE INDEX wlc_verse_idx   ON wlc_word (verse_id);
CREATE INDEX wlc_oshb_idx    ON wlc_word (oshb_id);

COMMIT;

-- WLC words of a verse, in order.
CREATE OR REPLACE VIEW v_wlc_verse AS
SELECT verse_id, ref, word_pos, surface, lemma, strong, morph
FROM wlc_word
ORDER BY book_num, chapter, verse, word_pos;

-- Per-verse word counts from the two independent Hebrew taggings (STEP vs OS),
-- to spot where they tokenize/version differently.
CREATE OR REPLACE VIEW v_hebrew_source_compare AS
SELECT COALESCE(t.verse_id, w.verse_id) AS verse_id,
       t.step_words, w.wlc_words
FROM (SELECT verse_id, count(*) AS step_words FROM word
      WHERE lang = 'H' AND verse_id IS NOT NULL GROUP BY verse_id) t
FULL JOIN (SELECT verse_id, count(*) AS wlc_words FROM wlc_word
           WHERE verse_id IS NOT NULL GROUP BY verse_id) w
  ON t.verse_id = w.verse_id;
