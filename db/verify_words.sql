-- Sanity checks after loading words. Run: psql "$DATABASE_URL" -f db/verify_words.sql

\echo '== Word counts by language =='
SELECT lang, count(*) FROM word GROUP BY lang ORDER BY lang;

\echo ''
\echo '== Verse alignment coverage (words tied to a Theographic verse) =='
SELECT count(*) FILTER (WHERE verse_id IS NOT NULL) AS aligned,
       count(*)                                     AS total,
       round(100.0 * count(*) FILTER (WHERE verse_id IS NOT NULL) / count(*), 1) AS pct
FROM word;

\echo ''
\echo '== Genesis 1:1 (Hebrew), in order =='
SELECT word_num, surface, translit, gloss, dstrong, morph
FROM word WHERE ref = 'Gen.1.1' AND lang = 'H' ORDER BY word_num;

\echo ''
\echo '== Matthew 1:1 (Greek), in order =='
SELECT word_num, surface, translit, gloss, dstrong, morph
FROM word WHERE ref = 'Mat.1.1' AND lang = 'G' ORDER BY word_num;

\echo ''
\echo '== Payoff: every original-language word tagged to Jacob/Israel (first 20) =='
SELECT ref, lang, surface, gloss, dstrong, morph
FROM v_person_words
WHERE person_id = (SELECT id FROM person WHERE person_lookup = 'israel_682')
ORDER BY lang, ref LIMIT 20;

\echo ''
\echo '== How many people / places have at least one tagged word occurrence =='
SELECT 'people' AS kind, count(DISTINCT person_id) FROM v_person_words
UNION ALL
SELECT 'places', count(DISTINCT place_id) FROM v_place_words;

\echo ''
\echo '== Words carrying a proper-noun name reference =='
SELECT lang, count(*) FILTER (WHERE name_ref IS NOT NULL) AS named_words,
       count(*) AS total
FROM word GROUP BY lang ORDER BY lang;
