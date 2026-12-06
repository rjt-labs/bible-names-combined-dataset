-- Phase 3: Strong's lexicon (TBESH Hebrew + TBESG Greek). Safe to re-run.
-- Run before load_lexicon.py.

BEGIN;

DROP TABLE IF EXISTS lexicon CASCADE;
CREATE TABLE lexicon (
    dstrong   text PRIMARY KEY,   -- disambiguated Strong, e.g. H0175, G0002, H0001I
    lang      char(1),            -- H | G
    estrong   text,               -- extended Strong (BDB-aligned)
    ustrong   text,               -- unified Strong
    script    text,               -- Hebrew/Greek head form
    translit  text,
    morph     text,               -- e.g. N:N-M-P, H:N-M, G:A
    gloss     text,               -- short gloss (e.g. "Aaron", "father")
    meaning   text,               -- full brief definition (may contain markup)
    relation  text,               -- e.g. "the Greek of", "a Part of", "in Aramaic of"
    source    text                -- TBESH | TBESG
);
CREATE INDEX lexicon_ustrong_idx ON lexicon (ustrong);
CREATE INDEX lexicon_lang_idx    ON lexicon (lang);

COMMIT;

-- Each person with its primary name-form + gloss + meaning (via crosswalk uStrong).
CREATE OR REPLACE VIEW v_person_lexicon AS
SELECT p.id, p.person_lookup, p.display_title,
       x.ustrong,
       l.script   AS primary_form,
       l.translit AS primary_translit,
       l.gloss    AS primary_gloss,
       l.meaning  AS primary_meaning,
       p.strongs
FROM person p
LEFT JOIN crosswalk_person x ON x.person_id = p.id
LEFT JOIN lexicon l          ON l.dstrong   = x.ustrong;

CREATE OR REPLACE VIEW v_place_lexicon AS
SELECT p.id, p.place_lookup, p.display_title,
       x.ustrong,
       l.script   AS primary_form,
       l.translit AS primary_translit,
       l.gloss    AS primary_gloss,
       l.meaning  AS primary_meaning,
       p.strongs
FROM place p
LEFT JOIN crosswalk_place x ON x.place_id = p.id
LEFT JOIN lexicon l         ON l.dstrong  = x.ustrong;

-- Every (entity, Strong's, lexicon) triple — for entities whose names have
-- multiple Strong's forms (Hebrew + Greek, alternate spellings).
CREATE OR REPLACE VIEW v_person_strong_lexicon AS
SELECT p.id, p.display_title, s AS dstrong,
       l.lang, l.script, l.gloss, l.meaning
FROM person p
JOIN LATERAL unnest(p.strongs) AS s ON true
LEFT JOIN lexicon l ON l.dstrong = s;
