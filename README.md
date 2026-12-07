# Bible Names: A Combined Dataset

A unified dataset of biblical people, places, relationships, Scripture references,
and Hebrew and Greek language data, combined from open sources.

This release candidate contains 3,067 people, 1,274 places, 31,102 verses,
21,293 lexicon entries, 447,748 STEP tagged words, and 306,785 WLC Hebrew words.
It also contains 6,300 project-authored identity facts. Counts describe records,
not independently verified historical individuals or assertions.

## Contents

- `data/dataset.sql.gz`: PostgreSQL snapshot of the 33 included tables.
- `data/*.csv.gz`: UTF-8 CSV exports, one file per table, with a header row.
- `schema.json`: ordered column names, PostgreSQL types, nullability, and defaults.
- `manifest.json`: version, table inventory, and record counts.
- `SOURCES.lock`: recorded upstream revisions and translation checksum.
- `etl/` and `db/`: source parsers, matching logic, schema definitions, and checks.
- `SHA256SUMS`: checksums for the release files.

## Read or restore the data

Read the compressed CSV files with a CSV-aware tool. Values use PostgreSQL COPY
CSV conventions: an unquoted empty value is SQL NULL, a quoted empty string is an
empty string, and arrays and JSON use PostgreSQL text representations. Embedded
commas, quotes, and newlines are CSV-escaped. See `schema.json` for column types.

For PostgreSQL 16 or a compatible newer version, create a new, empty database:

```bash
createdb bible_names_combined
gzip -dc data/dataset.sql.gz | psql -X -v ON_ERROR_STOP=1 -d bible_names_combined
```

The snapshot creates tables and loads data. Use an empty database: restoring into
an existing database is unsupported. The snapshot omits ownership and grants.

Example query:

```sql
SELECT name, person_lookup, identity_title, strongs
FROM person
WHERE name ILIKE '%Mary%'
ORDER BY person_lookup;
```

## Sources and methodology

Theographic supplies the entity and relationship backbone. STEPBible TIPNR bridges
entities to Strong's numbers through name/alias matching and verse-reference
overlap. STEP lexicons and tagged Hebrew/Greek words join through those numbers.
Open Scriptures supplies a parallel WLC Hebrew word layer. World English Bible
WEBP supplies English translation text. Project-authored identity information adds
titles, disambiguation labels, descriptions, and ranked Scripture-supported facts.

See [methodology](METHODOLOGY.md), [limitations](LIMITATIONS.md), and
[attribution](ATTRIBUTION.md). The snapshot and CSV files retain authored facts,
matching results, confidence labels, and any stored manual overrides. They are the
complete release records; upstream loaders alone do not recreate authored edits.

## License

The combined dataset and this documentation are distributed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); see `LICENSE`.
Retain the component notices in `ATTRIBUTION.md` and `notices/`. Public-domain
components remain public domain. Source code is covered separately by
`LICENSE-CODE`. Inclusion does not imply endorsement by upstream contributors.

## Release status

Version `0.1.0-rc.3` is a release candidate. See `VALIDATION.md` for checks performed
and `LIMITATIONS.md` for unresolved data-quality issues.
