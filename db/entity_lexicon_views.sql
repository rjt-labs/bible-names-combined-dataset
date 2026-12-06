-- Entity <-> lexicon convenience views.
-- These join person/place to the lexicon via the crosswalk's uStrong. They live
-- here (not in phase3_lexicon.sql) because phase3 drops/recreates the lexicon
-- table, whereas these only need CREATE OR REPLACE. Run this AFTER phase2 (crosswalk)
-- and phase3 (lexicon) — and re-run it any time you rebuild the crosswalk tables,
-- since DROP TABLE ... CASCADE on the crosswalk removes these views.
--
--   psql "$DATABASE_URL" -f db/entity_lexicon_views.sql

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
