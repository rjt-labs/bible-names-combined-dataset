-- Sanity checks for the project-authored entity identity layer.

\echo '== Entity coverage =='
SELECT 'person' AS entity_kind,
       count(*) AS canonical,
       count(*) FILTER (WHERE identity_title IS NOT NULL) AS with_identity,
       count(*) FILTER (WHERE identity_status = 'ai_best_effort') AS ai_best_effort
FROM person
UNION ALL
SELECT 'place', count(*),
       count(*) FILTER (WHERE identity_title IS NOT NULL),
       count(*) FILTER (WHERE identity_status = 'ai_best_effort')
FROM place;

\echo ''
\echo '== Facts =='
SELECT 'person' AS entity_kind, count(DISTINCT person_id) AS entities, count(*) AS facts
FROM person_identity_fact
UNION ALL
SELECT 'place', count(DISTINCT place_id), count(*)
FROM place_identity_fact;

\echo ''
\echo '== Confidence =='
SELECT identity_confidence, count(*)
FROM (
    SELECT identity_confidence FROM person
    UNION ALL
    SELECT identity_confidence FROM place
) identity
GROUP BY identity_confidence
ORDER BY identity_confidence;

\echo ''
\echo '== Empty required presentation fields (all should be zero) =='
SELECT count(*) FILTER (WHERE identity_title IS NULL OR btrim(identity_title) = '') AS empty_titles,
       count(*) FILTER (WHERE identity_disambiguation_label IS NULL OR btrim(identity_disambiguation_label) = '') AS empty_labels,
       count(*) FILTER (WHERE identity_short_description IS NULL OR btrim(identity_short_description) = '') AS empty_descriptions
FROM (
    SELECT identity_title, identity_disambiguation_label, identity_short_description FROM person
    UNION ALL
    SELECT identity_title, identity_disambiguation_label, identity_short_description FROM place
) identity;
