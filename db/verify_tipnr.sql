-- Sanity checks after parsing TIPNR. Run: psql "$DATABASE_URL" -f db/verify_tipnr.sql

\echo '== Counts =='
SELECT 'individuals' t, count(*) FROM tipnr_individual
UNION ALL SELECT 'names', count(*) FROM tipnr_name
UNION ALL SELECT 'strongs', count(*) FROM tipnr_strong
UNION ALL SELECT 'refs', count(*) FROM tipnr_ref
ORDER BY t;

\echo ''
\echo '== By category =='
SELECT category, count(*) FROM tipnr_individual GROUP BY category ORDER BY category;

\echo ''
\echo '== Individuals with no parsed refs (should be small) =='
SELECT count(*) AS no_ref_individuals
FROM tipnr_individual i
LEFT JOIN tipnr_ref r ON r.tipnr_id = i.tipnr_id
WHERE r.tipnr_id IS NULL;

\echo ''
\echo '== Individuals with no parsed Strong''s (should be small) =='
SELECT count(*) AS no_strong_individuals
FROM tipnr_individual i
LEFT JOIN tipnr_strong s ON s.tipnr_id = i.tipnr_id
WHERE s.tipnr_id IS NULL;

\echo ''
\echo '== Spot check: Aaron =='
SELECT tipnr_id, ustrong, category, type, briefest,
       (SELECT count(*) FROM tipnr_ref r WHERE r.tipnr_id = i.tipnr_id) AS refs,
       (SELECT string_agg(dstrong, ', ') FROM tipnr_strong s WHERE s.tipnr_id = i.tipnr_id) AS strongs
FROM tipnr_individual i
WHERE tipnr_id LIKE 'Aaron@%';

\echo ''
\echo '== Spot check: the several distinct people named Abdi (homonyms) =='
SELECT tipnr_id, ustrong, first_ref, briefest
FROM tipnr_individual
WHERE unified_name = 'Abdi' AND category = 'PERSON'
ORDER BY first_book_num, first_chapter, first_verse;

\echo ''
\echo '== Homonym scale: unified_names shared by multiple PERSON individuals =='
SELECT count(*) AS ambiguous_person_names FROM (
  SELECT unified_name FROM tipnr_individual WHERE category = 'PERSON'
  GROUP BY unified_name HAVING count(*) > 1
) x;
