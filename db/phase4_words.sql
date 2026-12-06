-- Phase 4: word-by-word tagged Hebrew (TAHOT) + Greek (TAGNT). Safe to re-run.
-- Run before load_words.py.

BEGIN;

DROP TABLE IF EXISTS word CASCADE;
CREATE TABLE word (
    id           bigserial PRIMARY KEY,
    book_num     integer,          -- canonical 1..66
    chapter      integer,
    verse        integer,
    word_num     integer,          -- position within the verse
    ref          text,             -- 'Gen.1.1' (English/NRSV versification)
    lang         char(1),          -- H | G
    text_type    text,             -- L/Q/K... (Hebrew) or NKO... (Greek edition set)
    surface      text,             -- surface form (Hebrew w/ prefixes, or Greek)
    translit     text,
    gloss        text,             -- English translation of this word
    dstrong      text,             -- root/main disambiguated Strong (links to people/places/lexicon)
    dstrongs_all text,             -- full Strong field incl. prefixes/suffixes
    morph        text,             -- grammar/morphology code
    lemma        text,             -- dictionary form
    name_ref     text,             -- TIPNR @ref for proper nouns (nullable)
    verse_id     text              -- FK to verse.id where alignable (nullable)
);
CREATE INDEX word_bcv_idx     ON word (book_num, chapter, verse, word_num);
CREATE INDEX word_dstrong_idx ON word (dstrong);
CREATE INDEX word_verse_idx   ON word (verse_id);
CREATE INDEX word_lang_idx    ON word (lang);

COMMIT;

-- All words of a verse, in order.
CREATE OR REPLACE VIEW v_verse_words AS
SELECT w.verse_id, w.ref, w.word_num, w.lang, w.surface, w.translit,
       w.gloss, w.dstrong, w.morph
FROM word w
ORDER BY w.book_num, w.chapter, w.verse, w.word_num;

-- Every original-language word occurrence of a person's name (via Strong's).
CREATE OR REPLACE VIEW v_person_words AS
SELECT p.id AS person_id, p.display_title, w.ref, w.word_num,
       w.lang, w.surface, w.translit, w.gloss, w.dstrong, w.morph
FROM person p
JOIN LATERAL unnest(p.strongs) AS s ON true
JOIN word w ON w.dstrong = s;

CREATE OR REPLACE VIEW v_place_words AS
SELECT p.id AS place_id, p.display_title, w.ref, w.word_num,
       w.lang, w.surface, w.translit, w.gloss, w.dstrong, w.morph
FROM place p
JOIN LATERAL unnest(p.strongs) AS s ON true
JOIN word w ON w.dstrong = s;
