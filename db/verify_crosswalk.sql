-- Sanity checks after building the crosswalk. Run: psql "$DATABASE_URL" -f db/verify_crosswalk.sql

\echo '== Coverage summary (person + place) =='
SELECT * FROM v_crosswalk_summary;

\echo ''
\echo '== People: assigned Strong''s vs total =='
SELECT count(*) FILTER (WHERE strongs IS NOT NULL) AS with_strongs,
       count(*)                                    AS total,
       round(100.0 * count(*) FILTER (WHERE strongs IS NOT NULL) / count(*), 1) AS pct
FROM person;

\echo ''
\echo '== Places: assigned Strong''s vs total =='
SELECT count(*) FILTER (WHERE strongs IS NOT NULL) AS with_strongs,
       count(*)                                    AS total,
       round(100.0 * count(*) FILTER (WHERE strongs IS NOT NULL) / count(*), 1) AS pct
FROM place;

\echo ''
\echo '== Spot check: key people now carry Strong''s =='
SELECT p.display_title, p.tipnr_id, p.strongs
FROM person p
WHERE p.person_lookup IN ('israel_682','moses_2108','david_1128','aaron_20','abraham_8')
ORDER BY p.display_title;

\echo ''
\echo '== Method breakdown for people =='
SELECT method, confidence, count(*)
FROM crosswalk_person GROUP BY method, confidence ORDER BY count DESC;

\echo ''
\echo '== Top ambiguous people to review (name shared, refs did not resolve) =='
SELECT display_title, n_candidates, overlap
FROM v_person_review LIMIT 15;

\echo ''
\echo '== Sanity: any assigned person whose overlap was 0 but had multiple candidates? (should be 0) =='
SELECT count(*) FROM crosswalk_person
WHERE tipnr_id IS NOT NULL AND overlap = 0 AND n_candidates > 1;
