-- Sanity checks after loading Theographic. Run: psql "$DATABASE_URL" -f db/verify.sql

\echo '== Row counts =='
SELECT 'book' t, count(*) FROM book
UNION ALL SELECT 'chapter', count(*) FROM chapter
UNION ALL SELECT 'verse', count(*) FROM verse
UNION ALL SELECT 'place', count(*) FROM place
UNION ALL SELECT 'person', count(*) FROM person
UNION ALL SELECT 'people_group', count(*) FROM people_group
UNION ALL SELECT 'event', count(*) FROM event
UNION ALL SELECT 'person_relationship', count(*) FROM person_relationship
UNION ALL SELECT 'verse_person', count(*) FROM verse_person
UNION ALL SELECT 'verse_place', count(*) FROM verse_place
ORDER BY t;

\echo ''
\echo '== Spot check: Jacob/Israel and immediate family =='
SELECT p.display_title, pr.rel_type, r.display_title AS related
FROM person p
JOIN person_relationship pr ON pr.person_id = p.id
JOIN person r ON r.id = pr.related_person_id
WHERE p.person_lookup = 'israel_682'
ORDER BY pr.rel_type, r.name;

\echo ''
\echo '== Spot check: recursive ancestry of Jacob (up to 6 generations) =='
WITH RECURSIVE ancestry AS (
    SELECT p.id, p.display_title, 0 AS gen
    FROM person p WHERE p.person_lookup = 'israel_682'
    UNION ALL
    SELECT parent.id, parent.display_title, a.gen + 1
    FROM ancestry a
    JOIN person_relationship pr
      ON pr.person_id = a.id AND pr.rel_type IN ('father', 'mother')
    JOIN person parent ON parent.id = pr.related_person_id
    WHERE a.gen < 6
)
SELECT gen, display_title FROM ancestry ORDER BY gen, display_title;

\echo ''
\echo '== Spot check: most-mentioned places by verse count =='
SELECT pl.display_title, count(*) AS verses
FROM verse_place vp JOIN place pl ON pl.id = vp.place_id
GROUP BY pl.display_title ORDER BY verses DESC LIMIT 10;
