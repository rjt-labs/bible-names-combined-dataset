-- Phase 2b: crosswalk audit tables + review views. Safe to re-run.
-- Run before build_crosswalk.py.

BEGIN;

DROP TABLE IF EXISTS crosswalk_person CASCADE;
CREATE TABLE crosswalk_person (
    person_id        text PRIMARY KEY,
    tipnr_id         text,          -- matched individual (NULL if unresolved)
    ustrong          text,
    matched_category text,          -- PERSON | OTHER | PLACE (which TIPNR category matched)
    method           text,          -- exact | name+refs | name_only | exact_xcat | collapsed | fuzzy | ambiguous | no_candidate
    confidence       text,          -- high | medium | low | none
    overlap          integer,       -- verse-reference overlap count
    theo_verses      integer,       -- # Theographic verses for this person
    tipnr_refs       integer,       -- # refs for the matched individual
    n_candidates     integer,       -- name-candidates considered
    alt_candidates   jsonb          -- competing candidates, for review
);

DROP TABLE IF EXISTS crosswalk_place CASCADE;
CREATE TABLE crosswalk_place (
    place_id         text PRIMARY KEY,
    tipnr_id         text,
    ustrong          text,
    matched_category text,
    method           text,
    confidence       text,
    overlap          integer,
    theo_verses      integer,
    tipnr_refs       integer,
    n_candidates     integer,
    alt_candidates   jsonb
);

COMMIT;

-- Review view: people needing a human decision (ambiguous or unmatched-with-candidates)
CREATE OR REPLACE VIEW v_person_review AS
SELECT p.display_title, p.person_lookup, x.matched_category, x.method,
       x.confidence, x.overlap, x.n_candidates, x.alt_candidates
FROM crosswalk_person x
JOIN person p ON p.id = x.person_id
WHERE x.confidence IN ('low', 'none') AND x.n_candidates > 0
ORDER BY x.n_candidates DESC, p.display_title;

-- Coverage summary
CREATE OR REPLACE VIEW v_crosswalk_summary AS
SELECT 'person' AS kind, confidence, count(*)
FROM crosswalk_person GROUP BY confidence
UNION ALL
SELECT 'place', confidence, count(*)
FROM crosswalk_place GROUP BY confidence
ORDER BY kind, confidence;
