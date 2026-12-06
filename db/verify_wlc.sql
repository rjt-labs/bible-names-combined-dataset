-- Sanity checks after loading the WLC. Run: psql "$DATABASE_URL" -f db/verify_wlc.sql

\echo '== WLC word count =='
SELECT count(*) AS wlc_words FROM wlc_word;

\echo ''
\echo '== Verse alignment coverage (Hebrew MT vs Theographic English versification) =='
SELECT count(*) FILTER (WHERE verse_id IS NOT NULL) AS aligned,
       count(*)                                     AS total,
       round(100.0 * count(*) FILTER (WHERE verse_id IS NOT NULL) / count(*), 1) AS pct
FROM wlc_word;

\echo ''
\echo '== Ruth 1:1 (WLC), in order =='
SELECT word_pos, surface, lemma, strong, morph
FROM wlc_word WHERE ref = 'Ruth.1.1' ORDER BY word_pos;

\echo ''
\echo '== STEP (TAHOT) vs OpenScriptures (WLC): total Hebrew words =='
SELECT 'STEP TAHOT' AS source, count(*) FROM word WHERE lang='H'
UNION ALL SELECT 'OpenScriptures WLC', count(*) FROM wlc_word;

\echo ''
\echo '== Verses where the two Hebrew taggings differ most in word count =='
SELECT c.osis_ref, step_words, wlc_words, abs(step_words - wlc_words) AS diff
FROM v_hebrew_source_compare hs
JOIN verse c ON c.id = hs.verse_id
WHERE step_words IS NOT NULL AND wlc_words IS NOT NULL
ORDER BY diff DESC LIMIT 10;

\echo ''
\echo '== Distinct base Strongs shared between WLC and the lexicon (sanity of numbering) =='
WITH lex AS (SELECT DISTINCT substring(dstrong from '^[HG][0-9]+') AS base FROM lexicon)
SELECT count(DISTINCT w.strong) AS wlc_base_strongs,
       count(DISTINCT w.strong) FILTER (WHERE w.strong IN (SELECT base FROM lex)) AS in_lexicon
FROM wlc_word w WHERE w.strong IS NOT NULL;
