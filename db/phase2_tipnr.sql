-- Phase 2a: STEP TIPNR proper-names tables. Safe to re-run.
-- Run:  psql "$DATABASE_URL" -f db/phase2_tipnr.sql   (before parse_tipnr.py)

BEGIN;

DROP TABLE IF EXISTS tipnr_ref CASCADE;
DROP TABLE IF EXISTS tipnr_strong CASCADE;
DROP TABLE IF EXISTS tipnr_name CASCADE;
DROP TABLE IF EXISTS tipnr_individual CASCADE;

-- One row per disambiguated individual person / place / other.
CREATE TABLE tipnr_individual (
    tipnr_id       text PRIMARY KEY,   -- UnifiedName@FirstRef, e.g. Aaron@Exo.4.14-Heb
    ustrong        text,               -- unified Strong, e.g. H0175
    category       text,               -- PERSON | PLACE | OTHER
    unified_name   text,               -- Aaron
    first_ref      text,               -- Exo.4.14 (STEP abbreviation)
    first_book_num integer,            -- canonical 1..66 (Gen=1 .. Rev=66)
    first_chapter  integer,
    first_verse    integer,
    type           text,               -- Male/Female/Place/Group/Title/...
    summary        text,               -- the #... standard-sentence summary
    briefest       text,
    brief          text,
    short          text,
    article        text,
    parents_raw    text,               -- PERSON only (Father + Mother unique-names)
    siblings_raw   text,
    partners_raw   text,
    offspring_raw  text,
    tribe_nation   text,
    header_raw     text                -- full header line, for audit
);
CREATE INDEX tipnr_ind_name_idx    ON tipnr_individual (lower(unified_name));
CREATE INDEX tipnr_ind_cat_idx     ON tipnr_individual (category);
CREATE INDEX tipnr_ind_ustrong_idx ON tipnr_individual (ustrong);

-- All name forms for an individual (unified + alternates + translations).
CREATE TABLE tipnr_name (
    tipnr_id text NOT NULL,
    name     text NOT NULL,
    kind     text NOT NULL,           -- unified | alt | translated
    PRIMARY KEY (tipnr_id, name, kind)
);
CREATE INDEX tipnr_name_name_idx ON tipnr_name (lower(name));

-- All disambiguated Strong's numbers for an individual.
CREATE TABLE tipnr_strong (
    tipnr_id text NOT NULL,
    dstrong  text NOT NULL,           -- e.g. H0175, G0002
    estrong  text,                    -- e.g. H0175
    heb_grk  text,                    -- אַהֲרֹן / Ἀαρών
    PRIMARY KEY (tipnr_id, dstrong)
);
CREATE INDEX tipnr_strong_d_idx ON tipnr_strong (dstrong);

-- Exhaustive occurrence references, normalized to canonical book/chapter/verse
-- (subverse letters like Exo.7.10a collapsed to Exo.7.10).
CREATE TABLE tipnr_ref (
    tipnr_id text NOT NULL,
    book_num integer NOT NULL,        -- 1..66
    chapter  integer NOT NULL,
    verse    integer NOT NULL,
    PRIMARY KEY (tipnr_id, book_num, chapter, verse)
);
CREATE INDEX tipnr_ref_bcv_idx ON tipnr_ref (book_num, chapter, verse);

-- Crosswalk target columns (person already has strongs/tipnr_id from schema.sql).
ALTER TABLE place ADD COLUMN IF NOT EXISTS strongs  text[];
ALTER TABLE place ADD COLUMN IF NOT EXISTS tipnr_id text;

COMMIT;
