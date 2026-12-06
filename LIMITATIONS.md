# Known limitations

- WLC Hebrew verse alignment is shifted in some places where Hebrew and English
  numbering differ. The original Hebrew reference is retained in `wlc_word.ref`.
  A complete versification mapping has not yet been applied.
- Some homonymous people remain unresolved or uncertain. Inspect crosswalk
  confidence, alternative candidates, and matching evidence before relying on an
  individual link. Matching coverage is not a correctness guarantee.
- Identity annotations are AI-assisted best-effort work, not an independently
  reviewed scholarly edition. Scripture support and confidence remain available.
- Source dates and historical assertions are inherited interpretations. Dates
  should not be treated as scholarly consensus.
- Original-source JSON may contain external URLs and source-specific conventions.
- The WEBP text is not rewritten. Luke 17:36, Acts 8:37, Acts 15:34, and Acts 24:7
  are explicitly omitted in this edition. Romans retains alternate source refs.
- Some tables can be empty (currently `period` and `crosswalk_person_override`).
- CSV arrays, JSON, and nulls use the documented PostgreSQL representations.
