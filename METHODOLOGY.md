# Methodology

Theographic IDs and canonical verse references provide the common entity and
reference backbone. Source records are retained in `raw` JSON columns where
available, alongside normalized columns and explicit relationship tables. The
Theographic loader applies reviewed verse-to-person corrections from
`db/verse_person_corrections.csv` to the normalized links. The manifest records
canonical verse references, stable person lookups, and evidence for each correction.

TIPNR records are matched to people and places using names, aliases, categories,
and verse-set overlap. Crosswalk tables record method, confidence, overlap, and
alternative candidates. Strong's numbers link matched entities to lexicon entries
and tagged words; a shared Strong's number alone is not proof of personal identity.

STEP words and WLC words are stored as separate layers. Their tokenization and
versification differ. WLC alignment currently uses same-number references rather
than a complete versification crosswalk; see LIMITATIONS.md.

WEBP translation records retain the official source reference and checksum.
Romans source references are mapped to the canonical verse IDs. Four variant
verses remain present as explicitly omitted translation records rather than
invented translation text.

Identity titles, descriptions, and facts are project-authored, AI-assisted work.
Their `ai_best_effort` status, confidence, review flags, and supporting Scripture
references are retained. These annotations require editorial review.

The release snapshot and CSV exports were collected from one read-only,
repeatable-read PostgreSQL snapshot. Only the tables listed in `tables.json` are
included. The release does not require any other schemas or local services.

`etl/` and `db/` preserve the transformation logic. `scripts/fetch_sources.sh`
retrieves the recorded upstream revisions. The data files also preserve the final
crosswalk and authored annotation records; these cannot be regenerated solely by
rerunning the upstream parsers.
