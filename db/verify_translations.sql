-- Sanity checks after etl/load_web.py.

\echo '== Translation metadata =='
SELECT id, name, abbreviation, edition, license_name, source_sha256
FROM bible_translation
ORDER BY id;

\echo ''
\echo '== Translation coverage =='
SELECT t.id,
       count(vt.verse_id) FILTER (WHERE vt.status = 'present') AS translated_verses,
       count(vt.verse_id) FILTER (WHERE vt.status = 'omitted') AS explicit_omissions,
       count(vt.verse_id) AS mapped_canonical_verses,
       (SELECT count(*) FROM verse) AS canonical_verses,
       count(*) FILTER (
           WHERE (vt.status = 'present' AND coalesce(btrim(vt.verse_text), '') = '')
              OR (vt.status = 'omitted' AND vt.verse_text IS NOT NULL)
       ) AS invalid_text_status_rows
FROM bible_translation t
LEFT JOIN verse_translation vt ON vt.translation_id = t.id
GROUP BY t.id
ORDER BY t.id;

\echo ''
\echo '== Missing canonical WEBP verses (expect 0) =='
SELECT count(*) AS missing_webp_verses
FROM verse v
WHERE NOT EXISTS (
    SELECT 1 FROM verse_translation vt
    WHERE vt.translation_id = 'webp' AND vt.verse_id = v.id
);

\echo ''
\echo '== WEBP source-reference remaps (expect 3) =='
SELECT v.osis_ref AS canonical_ref, vt.source_ref, vt.verse_text
FROM verse_translation vt
JOIN verse v ON v.id = vt.verse_id
WHERE vt.translation_id = 'webp' AND vt.source_ref <> v.osis_ref
ORDER BY v.verse_seq;

\echo ''
\echo '== WEBP explicit textual omissions (expect 4) =='
SELECT v.osis_ref, vt.source_ref, vt.status
FROM verse_translation vt
JOIN verse v ON v.id = vt.verse_id
WHERE vt.translation_id = 'webp' AND vt.status = 'omitted'
ORDER BY v.verse_seq;

\echo ''
\echo '== WEBP spot checks =='
SELECT v.osis_ref, vt.verse_text
FROM verse_translation vt
JOIN verse v ON v.id = vt.verse_id
WHERE vt.translation_id = 'webp'
  AND v.osis_ref IN ('Gen.1.1', 'John.3.16', 'Rev.22.21')
ORDER BY v.verse_seq;
