-- Enrichment: denormalize the TIPNR entity type onto person, and give people
-- GROUPS (gentilics / nations, modelled as eponymous ancestors) a plural display
-- label taken from STEP's canonical name.
--
-- Fully re-runnable and source-derived: no hand-curated lists. Run AFTER the main
-- load + crosswalk (schema.sql, load_theographic.py, phase2*, build_crosswalk.py).
-- Re-run any time the data is refreshed:
--   psql "$DATABASE_URL" -f db/enrich_groups.sql
--
-- Non-destructive: original display_title is untouched; groups get a separate
-- display_label (the plural). Use coalesce(display_label, display_title) for the preferred label.

ALTER TABLE person ADD COLUMN IF NOT EXISTS entity_type   text;
ALTER TABLE person ADD COLUMN IF NOT EXISTS display_label text;

-- reset so the script is idempotent even if crosswalk assignments changed
UPDATE person SET entity_type = NULL, display_label = NULL
WHERE entity_type IS NOT NULL OR display_label IS NOT NULL;

-- 1) denormalize TIPNR type (Male / Female / Group / Supernatural / Place / Time ...)
UPDATE person p SET entity_type = ti.type
FROM crosswalk_person x
JOIN tipnr_individual ti ON ti.tipnr_id = x.tipnr_id
WHERE x.person_id = p.id;

-- 2) for GROUPS, use STEP's canonical (plural) unified name as the display label
--    e.g. Amorite -> Amorites, Girgasite -> Girgashites, Hivite -> Hivites
UPDATE person p SET display_label = ti.unified_name
FROM crosswalk_person x
JOIN tipnr_individual ti ON ti.tipnr_id = x.tipnr_id
WHERE x.person_id = p.id AND ti.type = 'Group';

-- Display-layer genealogy view. The raw person_relationship table stays faithful
-- to the source (the Table of Nations lists groups with father/children/siblings).
-- This view applies the presentation rule ONCE, so queries,
-- the future app, the SQLite export — inherits it without re-implementing:
--   * a GROUP exposes only its founding ancestor, relabelled 'patriarch';
--   * individuals expose their full genealogy unchanged.
-- (The reverse direction is untouched: a group still appears in its ancestor's
--  'children', which is how the text reads.)
CREATE OR REPLACE VIEW v_genealogy AS
SELECT pr.person_id,
       pr.related_person_id,
       pr.rel_type,
       CASE WHEN p.entity_type = 'Group' AND pr.rel_type = 'father'
            THEN 'patriarch' ELSE pr.rel_type END AS rel_label
FROM person_relationship pr
JOIN person p ON p.id = pr.person_id
WHERE p.entity_type IS DISTINCT FROM 'Group'
   OR pr.rel_type = 'father';

-- report
\echo 'entity_type distribution:'
SELECT coalesce(entity_type,'(unmatched)') AS entity_type, count(*)
FROM person GROUP BY 1 ORDER BY 2 DESC;

\echo 'group plural labels applied:'
SELECT display_title AS theographic_singular, display_label AS plural_label
FROM person WHERE entity_type = 'Group' ORDER BY display_label;
