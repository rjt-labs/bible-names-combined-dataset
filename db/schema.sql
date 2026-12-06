-- Bible Names Data — canonical schema (Phase 1: Theographic entity backbone)
-- PostgreSQL. Safe to re-run: drops and recreates the theographic-derived tables.
--
-- Design notes:
--  * Every table keeps a `raw` JSONB column with the full source `fields` object,
--    so no data is ever lost to Airtable field quirks. Typed columns are the
--    curated subset we query on.
--  * Relationships are modelled as explicit EDGE tables (not columns) so genealogy
--    and cross-references are queryable with plain SQL / recursive CTEs, with consistent identifiers.
--  * v1 deliberately omits hard cross-table FKs on the messy Airtable references.
--    The ETL validates references in Python and skips danglers (reporting counts).
--    Structural relationships are indexed instead. FKs can be added once proven clean.

BEGIN;

-- ---- Nodes -------------------------------------------------------------------

DROP TABLE IF EXISTS book CASCADE;
CREATE TABLE book (
    id            text PRIMARY KEY,          -- Airtable rec id
    osis_name     text,
    book_name     text,
    short_name    text,
    testament     text,
    book_div      text,
    book_order    integer,
    chapter_count integer,
    verse_count   integer,
    raw           jsonb NOT NULL
);

DROP TABLE IF EXISTS chapter CASCADE;
CREATE TABLE chapter (
    id          text PRIMARY KEY,
    book_id     text,
    osis_ref    text,
    chapter_num integer,
    raw         jsonb NOT NULL
);
CREATE INDEX chapter_book_idx ON chapter (book_id);

DROP TABLE IF EXISTS verse CASCADE;
CREATE TABLE verse (
    id           text PRIMARY KEY,
    book_id      text,
    chapter_id   text,
    osis_ref     text UNIQUE,               -- e.g. Gen.2.8 (KJV/English versification)
    verse_num    integer,
    verse_seq    text,                      -- zero-padded sequential id e.g. 01002008
    kjv_text     text,
    year_num     integer,
    raw          jsonb NOT NULL
);
CREATE INDEX verse_book_idx    ON verse (book_id);
CREATE INDEX verse_chapter_idx ON verse (chapter_id);

DROP TABLE IF EXISTS place CASCADE;
CREATE TABLE place (
    id               text PRIMARY KEY,
    place_num        integer,               -- placeID
    place_lookup     text,                  -- e.g. egypt_362
    kjv_name         text,
    esv_name         text,
    latitude         double precision,
    longitude        double precision,
    feature_type     text,
    feature_sub_type text,
    display_title    text,
    aliases          text,
    slug             text,
    root_place_id    text,                  -- self ref (coords inherited from)
    duplicate_of_id  text,                  -- self ref
    -- Project-authored identity layer (loaded after the open-source merge).
    identity_title                  text,
    identity_disambiguation_label   text,
    identity_short_description      text,
    identity_prominence             text,
    identity_basis                  text[],
    identity_title_fact_ranks       smallint[],
    identity_description_fact_ranks smallint[],
    identity_confidence             text,
    identity_status                 text,
    identity_review_flags           text[],
    raw              jsonb NOT NULL
);
CREATE INDEX place_lookup_idx ON place (place_lookup);

DROP TABLE IF EXISTS person CASCADE;
CREATE TABLE person (
    id             text PRIMARY KEY,
    person_num     integer,                 -- personID
    person_lookup  text UNIQUE,             -- e.g. israel_682
    name           text,
    surname        text,
    is_proper_name boolean,
    gender         text,
    birth_year     integer,                 -- ISO astronomical year numbering (may be negative)
    death_year     integer,
    birth_place_id text,
    death_place_id text,
    display_title  text,
    also_called    text,
    slug           text,
    easton_text    text,
    -- filled in Phase 2 by the STEP TIPNR crosswalk:
    strongs        text[],                  -- extended Strong's numbers for this individual
    tipnr_id       text,                    -- matched STEP TIPNR individual id
    -- Project-authored identity layer (loaded after the open-source merge).
    identity_title                  text,
    identity_disambiguation_label   text,
    identity_short_description      text,
    identity_prominence             text,
    identity_basis                  text[],
    identity_title_fact_ranks       smallint[],
    identity_description_fact_ranks smallint[],
    identity_confidence             text,
    identity_status                 text,
    identity_review_flags           text[],
    raw            jsonb NOT NULL
);
CREATE INDEX person_lookup_idx ON person (person_lookup);
CREATE INDEX person_name_idx   ON person (lower(name));

DROP TABLE IF EXISTS people_group CASCADE;
CREATE TABLE people_group (
    id         text PRIMARY KEY,
    group_name text,
    raw        jsonb NOT NULL
);

DROP TABLE IF EXISTS event CASCADE;
CREATE TABLE event (
    id             text PRIMARY KEY,
    event_num      integer,
    title          text,
    start_date     text,
    duration       text,
    sort_key       double precision,
    predecessor_id text,
    part_of_id     text,
    notes          text,
    raw            jsonb NOT NULL
);

DROP TABLE IF EXISTS period CASCADE;
CREATE TABLE period (
    id    text PRIMARY KEY,
    name  text,
    raw   jsonb NOT NULL
);

DROP TABLE IF EXISTS easton CASCADE;
CREATE TABLE easton (
    id         text PRIMARY KEY,
    term_label text,
    dict_text  text,
    raw        jsonb NOT NULL
);

-- ---- Edges -------------------------------------------------------------------

-- Directed person-to-person relationships.
-- rel_type in: father, mother, child, sibling,
--              half_sibling_same_mother, half_sibling_same_father, partner
DROP TABLE IF EXISTS person_relationship CASCADE;
CREATE TABLE person_relationship (
    person_id         text NOT NULL,
    related_person_id text NOT NULL,
    rel_type          text NOT NULL,
    PRIMARY KEY (person_id, related_person_id, rel_type)
);
CREATE INDEX person_rel_related_idx ON person_relationship (related_person_id);
CREATE INDEX person_rel_type_idx    ON person_relationship (rel_type);

DROP TABLE IF EXISTS person_group_membership CASCADE;
CREATE TABLE person_group_membership (
    person_id       text NOT NULL,
    people_group_id text NOT NULL,
    PRIMARY KEY (person_id, people_group_id)
);

DROP TABLE IF EXISTS verse_person CASCADE;
CREATE TABLE verse_person (
    verse_id  text NOT NULL,
    person_id text NOT NULL,
    PRIMARY KEY (verse_id, person_id)
);
CREATE INDEX verse_person_person_idx ON verse_person (person_id);

DROP TABLE IF EXISTS verse_place CASCADE;
CREATE TABLE verse_place (
    verse_id text NOT NULL,
    place_id text NOT NULL,
    PRIMARY KEY (verse_id, place_id)
);
CREATE INDEX verse_place_place_idx ON verse_place (place_id);

DROP TABLE IF EXISTS verse_people_group CASCADE;
CREATE TABLE verse_people_group (
    verse_id        text NOT NULL,
    people_group_id text NOT NULL,
    PRIMARY KEY (verse_id, people_group_id)
);

DROP TABLE IF EXISTS book_writer CASCADE;
CREATE TABLE book_writer (
    book_id   text NOT NULL,
    person_id text NOT NULL,
    PRIMARY KEY (book_id, person_id)
);

DROP TABLE IF EXISTS chapter_writer CASCADE;
CREATE TABLE chapter_writer (
    chapter_id text NOT NULL,
    person_id  text NOT NULL,
    PRIMARY KEY (chapter_id, person_id)
);

DROP TABLE IF EXISTS event_participant CASCADE;
CREATE TABLE event_participant (
    event_id  text NOT NULL,
    person_id text NOT NULL,
    PRIMARY KEY (event_id, person_id)
);

DROP TABLE IF EXISTS event_location CASCADE;
CREATE TABLE event_location (
    event_id text NOT NULL,
    place_id text NOT NULL,
    PRIMARY KEY (event_id, place_id)
);

DROP TABLE IF EXISTS event_verse CASCADE;
CREATE TABLE event_verse (
    event_id text NOT NULL,
    verse_id text NOT NULL,
    PRIMARY KEY (event_id, verse_id)
);

-- Ranked, Scripture-supported project-authored identity facts. Separate tables
-- retain real foreign keys to the two canonical entity tables while keeping the
-- scalar presentation fields directly available on person/place.
DROP TABLE IF EXISTS person_identity_fact CASCADE;
CREATE TABLE person_identity_fact (
    person_id       text NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    fact_rank       smallint NOT NULL CHECK (fact_rank > 0),
    fact_kind       text NOT NULL,
    fact_text       text NOT NULL,
    scripture_refs text[] NOT NULL DEFAULT '{}',
    support_type    text NOT NULL,
    confidence      text NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    PRIMARY KEY (person_id, fact_rank)
);
CREATE INDEX person_identity_fact_kind_idx ON person_identity_fact (fact_kind);

DROP TABLE IF EXISTS place_identity_fact CASCADE;
CREATE TABLE place_identity_fact (
    place_id        text NOT NULL REFERENCES place(id) ON DELETE CASCADE,
    fact_rank       smallint NOT NULL CHECK (fact_rank > 0),
    fact_kind       text NOT NULL,
    fact_text       text NOT NULL,
    scripture_refs text[] NOT NULL DEFAULT '{}',
    support_type    text NOT NULL,
    confidence      text NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    PRIMARY KEY (place_id, fact_rank)
);
CREATE INDEX place_identity_fact_kind_idx ON place_identity_fact (fact_kind);

COMMIT;
