-- Phase 2c: manual override table + evidence-rich review view.
-- The override table is PERSISTENT (never dropped) so hand decisions survive
-- re-runs of the matcher. build_crosswalk.py applies it last, so an override
-- always wins over an automatic match.

CREATE TABLE IF NOT EXISTS crosswalk_person_override (
    person_id text PRIMARY KEY,     -- Theographic person id (person.id)
    tipnr_id  text NOT NULL,        -- chosen TIPNR individual (tipnr_individual.tipnr_id)
    note      text,                 -- optional reason
    decided   timestamptz DEFAULT now()
);

-- One row per (ambiguous person, candidate) with the evidence a human needs to
-- decide: the person's own father/children vs each candidate's first reference,
-- parents, and one-line description. Feed decisions into crosswalk_person_override.
CREATE OR REPLACE VIEW v_person_review_evidence AS
SELECT p.display_title,
       p.id AS person_id,
       (SELECT f.name FROM person_relationship pr JOIN person f ON f.id = pr.related_person_id
        WHERE pr.person_id = p.id AND pr.rel_type = 'father' LIMIT 1)  AS theo_father,
       (SELECT string_agg(f.name, ', ') FROM person_relationship pr JOIN person f ON f.id = pr.related_person_id
        WHERE pr.person_id = p.id AND pr.rel_type = 'child')           AS theo_children,
       c->>'tipnr_id'          AS candidate,
       (c->>'overlap')::int    AS overlap,
       ti.first_ref,
       ti.type,
       ti.parents_raw          AS candidate_parents,
       ti.briefest             AS candidate_desc
FROM crosswalk_person x
JOIN person p ON p.id = x.person_id
CROSS JOIN LATERAL jsonb_array_elements(x.alt_candidates) c
JOIN tipnr_individual ti ON ti.tipnr_id = c->>'tipnr_id'
WHERE x.confidence IN ('low', 'none') AND x.n_candidates > 0
ORDER BY p.display_title, overlap DESC;
