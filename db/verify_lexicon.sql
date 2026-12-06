-- Sanity checks after loading the lexicons. Run: psql "$DATABASE_URL" -f db/verify_lexicon.sql

\echo '== Lexicon size by language =='
SELECT lang, count(*) FROM lexicon GROUP BY lang ORDER BY lang;

\echo ''
\echo '== Coverage: distinct Strong''s on people/places that resolve to a lexicon entry =='
WITH ps AS (SELECT DISTINCT unnest(strongs) AS d FROM person WHERE strongs IS NOT NULL),
     pl AS (SELECT DISTINCT unnest(strongs) AS d FROM place  WHERE strongs IS NOT NULL)
SELECT 'person strongs' AS kind,
       count(*) AS distinct_strongs,
       count(*) FILTER (WHERE l.dstrong IS NOT NULL) AS in_lexicon
FROM ps LEFT JOIN lexicon l ON l.dstrong = ps.d
UNION ALL
SELECT 'place strongs', count(*), count(*) FILTER (WHERE l.dstrong IS NOT NULL)
FROM pl LEFT JOIN lexicon l ON l.dstrong = pl.d;

\echo ''
\echo '== People with a primary gloss (via uStrong) =='
SELECT count(*) FILTER (WHERE primary_gloss IS NOT NULL) AS with_gloss,
       count(*)                                          AS total
FROM v_person_lexicon;

\echo ''
\echo '== Spot check: key people, primary form + gloss =='
SELECT display_title, ustrong, primary_form, primary_translit, primary_gloss
FROM v_person_lexicon
WHERE person_lookup IN ('israel_682','moses_2108','david_1128','aaron_20','abraham_8')
ORDER BY display_title;

\echo ''
\echo '== Spot check: every Strong''s form for Jacob/Israel with its gloss =='
SELECT dstrong, lang, script, gloss
FROM v_person_strong_lexicon
WHERE id = (SELECT id FROM person WHERE person_lookup = 'israel_682')
ORDER BY lang, dstrong;

\echo ''
\echo '== Spot check: a few place glosses =='
SELECT display_title, ustrong, primary_form, primary_gloss
FROM v_place_lexicon
WHERE primary_gloss IS NOT NULL
ORDER BY display_title LIMIT 10;
