-- Add the project-authored entity identity layer to an existing database.
-- Safe to re-run. A fresh database receives the same objects from schema.sql.

BEGIN;

ALTER TABLE person
    ADD COLUMN IF NOT EXISTS identity_title                  text,
    ADD COLUMN IF NOT EXISTS identity_disambiguation_label   text,
    ADD COLUMN IF NOT EXISTS identity_short_description      text,
    ADD COLUMN IF NOT EXISTS identity_prominence             text,
    ADD COLUMN IF NOT EXISTS identity_basis                  text[],
    ADD COLUMN IF NOT EXISTS identity_title_fact_ranks       smallint[],
    ADD COLUMN IF NOT EXISTS identity_description_fact_ranks smallint[],
    ADD COLUMN IF NOT EXISTS identity_confidence             text,
    ADD COLUMN IF NOT EXISTS identity_status                 text,
    ADD COLUMN IF NOT EXISTS identity_review_flags           text[];

ALTER TABLE place
    ADD COLUMN IF NOT EXISTS identity_title                  text,
    ADD COLUMN IF NOT EXISTS identity_disambiguation_label   text,
    ADD COLUMN IF NOT EXISTS identity_short_description      text,
    ADD COLUMN IF NOT EXISTS identity_prominence             text,
    ADD COLUMN IF NOT EXISTS identity_basis                  text[],
    ADD COLUMN IF NOT EXISTS identity_title_fact_ranks       smallint[],
    ADD COLUMN IF NOT EXISTS identity_description_fact_ranks smallint[],
    ADD COLUMN IF NOT EXISTS identity_confidence             text,
    ADD COLUMN IF NOT EXISTS identity_status                 text,
    ADD COLUMN IF NOT EXISTS identity_review_flags           text[];

CREATE TABLE IF NOT EXISTS person_identity_fact (
    person_id       text NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    fact_rank       smallint NOT NULL CHECK (fact_rank > 0),
    fact_kind       text NOT NULL,
    fact_text       text NOT NULL,
    scripture_refs text[] NOT NULL DEFAULT '{}',
    support_type    text NOT NULL,
    confidence      text NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    PRIMARY KEY (person_id, fact_rank)
);
CREATE INDEX IF NOT EXISTS person_identity_fact_kind_idx
    ON person_identity_fact (fact_kind);

CREATE TABLE IF NOT EXISTS place_identity_fact (
    place_id        text NOT NULL REFERENCES place(id) ON DELETE CASCADE,
    fact_rank       smallint NOT NULL CHECK (fact_rank > 0),
    fact_kind       text NOT NULL,
    fact_text       text NOT NULL,
    scripture_refs text[] NOT NULL DEFAULT '{}',
    support_type    text NOT NULL,
    confidence      text NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    PRIMARY KEY (place_id, fact_rank)
);
CREATE INDEX IF NOT EXISTS place_identity_fact_kind_idx
    ON place_identity_fact (fact_kind);

COMMIT;
