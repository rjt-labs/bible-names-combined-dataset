#!/usr/bin/env python3
"""Load the official 66-book World English Bible (WEBP) VPL archive.

Run db/phase6_translations.sql first. The source is the official eBible.org
verse-per-line XML archive downloaded by scripts/fetch_sources.sh.

WEBP places the Romans doxology at Romans 14:24-26, while this project's
KJV/English canonical inventory places the same text at Romans 16:25-27. The
loader retains those WEBP source references in source_ref and maps the texts to
the corresponding canonical verse IDs. Empty source placeholders are represented
explicitly as omissions where they correspond to a canonical verse; WEBP's empty
Romans 16:25 footnote placeholder is superseded by the mapped Romans 14:24 text.

Usage: python etl/load_web.py [--sources sources]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

try:
    import psycopg
except ImportError:
    sys.exit("psycopg not installed. Run: pip install -r etl/requirements.txt")

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


TRANSLATION_ID = "webp"
SOURCE_URL = "https://eBible.org/Scriptures/engwebp_vpl.zip"
LICENSE_URL = "https://ebible.org/find/details.php?id=engwebp"
EXPECTED_SHA256 = "f08d13b4f0701108f7b9f95d57c201649f37c36359f707c8cf1876538a84d750"
XML_MEMBER = "engwebp_vpl.xml"

BOOK_TO_OSIS = {
    "GEN": "Gen", "EXO": "Exod", "LEV": "Lev", "NUM": "Num", "DEU": "Deut",
    "JOS": "Josh", "JDG": "Judg", "RUT": "Ruth", "1SA": "1Sam", "2SA": "2Sam",
    "1KI": "1Kgs", "2KI": "2Kgs", "1CH": "1Chr", "2CH": "2Chr", "EZR": "Ezra",
    "NEH": "Neh", "EST": "Esth", "JOB": "Job", "PSA": "Ps", "PRO": "Prov",
    "ECC": "Eccl", "SNG": "Song", "ISA": "Isa", "JER": "Jer", "LAM": "Lam",
    "EZK": "Ezek", "DAN": "Dan", "HOS": "Hos", "JOL": "Joel", "AMO": "Amos",
    "OBA": "Obad", "JON": "Jonah", "MIC": "Mic", "NAM": "Nah", "HAB": "Hab",
    "ZEP": "Zeph", "HAG": "Hag", "ZEC": "Zech", "MAL": "Mal", "MAT": "Matt",
    "MRK": "Mark", "LUK": "Luke", "JHN": "John", "ACT": "Acts", "ROM": "Rom",
    "1CO": "1Cor", "2CO": "2Cor", "GAL": "Gal", "EPH": "Eph", "PHP": "Phil",
    "COL": "Col", "1TH": "1Thess", "2TH": "2Thess", "1TI": "1Tim", "2TI": "2Tim",
    "TIT": "Titus", "PHM": "Phlm", "HEB": "Heb", "JAS": "Jas", "1PE": "1Pet",
    "2PE": "2Pet", "1JN": "1John", "2JN": "2John", "3JN": "3John", "JUD": "Jude",
    "REV": "Rev",
}

SOURCE_TO_CANONICAL_REF = {
    "Rom.14.24": "Rom.16.25",
    "Rom.14.25": "Rom.16.26",
    "Rom.14.26": "Rom.16.27",
}

EXPECTED_EMPTY_SOURCE_REFS = {
    "Luke.17.36",
    "Acts.8.37",
    "Acts.15.34",
    "Acts.24.7",
    "Rom.16.25",
}

EXPECTED_CANONICAL_OMISSIONS = EXPECTED_EMPTY_SOURCE_REFS - {"Rom.16.25"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_source(path: Path) -> tuple[list[tuple[str, str, str]], set[str]]:
    with ZipFile(path) as archive:
        root = ET.fromstring(archive.read(XML_MEMBER))

    rows: list[tuple[str, str, str]] = []
    blank_refs: set[str] = set()
    seen_refs: set[str] = set()
    seen_books: set[str] = set()
    for element in root.findall("v"):
        source_book = element.attrib["b"]
        seen_books.add(source_book)
        try:
            osis_book = BOOK_TO_OSIS[source_book]
        except KeyError as exc:
            raise ValueError(f"unknown WEBP book abbreviation: {source_book}") from exc
        source_ref = f"{osis_book}.{int(element.attrib['c'])}.{int(element.attrib['v'])}"
        if source_ref in seen_refs:
            raise ValueError(f"duplicate WEBP source reference: {source_ref}")
        seen_refs.add(source_ref)
        text = "".join(element.itertext()).strip()
        if not text:
            blank_refs.add(source_ref)
            continue
        canonical_ref = SOURCE_TO_CANONICAL_REF.get(source_ref, source_ref)
        rows.append((canonical_ref, source_ref, text))

    if seen_books != set(BOOK_TO_OSIS):
        missing = sorted(set(BOOK_TO_OSIS) - seen_books)
        extra = sorted(seen_books - set(BOOK_TO_OSIS))
        raise ValueError(f"WEBP book inventory mismatch; missing={missing}, extra={extra}")
    return rows, blank_refs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, default=Path("sources"))
    args = parser.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")

    archive_path = args.sources / "webp" / "engwebp_vpl.zip"
    if not archive_path.is_file():
        sys.exit(f"WEBP archive not found: {archive_path}; run scripts/fetch_sources.sh")
    actual_sha256 = sha256(archive_path)
    if actual_sha256 != EXPECTED_SHA256:
        sys.exit(
            f"WEBP checksum mismatch: expected {EXPECTED_SHA256}, got {actual_sha256}"
        )

    source_rows, blank_refs = read_source(archive_path)
    if blank_refs != EXPECTED_EMPTY_SOURCE_REFS:
        sys.exit(
            "WEBP empty source-reference inventory changed: "
            f"expected {sorted(EXPECTED_EMPTY_SOURCE_REFS)}, got {sorted(blank_refs)}"
        )

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT osis_ref, id FROM verse")
            canonical = dict(cur.fetchall())

            load_rows: list[tuple[str, str, str, str | None, str]] = []
            missing_refs: list[str] = []
            duplicate_targets: set[str] = set()
            seen_targets: set[str] = set()
            for canonical_ref, source_ref, text in source_rows:
                verse_id = canonical.get(canonical_ref)
                if verse_id is None:
                    missing_refs.append(source_ref)
                    continue
                if verse_id in seen_targets:
                    duplicate_targets.add(canonical_ref)
                seen_targets.add(verse_id)
                load_rows.append((TRANSLATION_ID, verse_id, source_ref, text, "present"))

            canonical_missing = {
                ref for ref, verse_id in canonical.items() if verse_id not in seen_targets
            }
            if (
                missing_refs
                or duplicate_targets
                or canonical_missing != EXPECTED_CANONICAL_OMISSIONS
            ):
                raise RuntimeError(
                    "WEBP alignment failed: "
                    f"unmatched source refs={missing_refs[:10]}, "
                    f"duplicate canonical refs={sorted(duplicate_targets)[:10]}, "
                    f"canonical verses without text={sorted(canonical_missing)}"
                )

            for ref in sorted(EXPECTED_CANONICAL_OMISSIONS):
                load_rows.append((TRANSLATION_ID, canonical[ref], ref, None, "omitted"))

            cur.execute(
                """
                INSERT INTO bible_translation
                    (id, name, abbreviation, language_code, dialect, edition,
                     source_url, source_format, source_sha256, license_name,
                     license_url, versification_note, loaded_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
                ON CONFLICT (id) DO UPDATE SET
                    name=excluded.name,
                    abbreviation=excluded.abbreviation,
                    language_code=excluded.language_code,
                    dialect=excluded.dialect,
                    edition=excluded.edition,
                    source_url=excluded.source_url,
                    source_format=excluded.source_format,
                    source_sha256=excluded.source_sha256,
                    license_name=excluded.license_name,
                    license_url=excluded.license_url,
                    versification_note=excluded.versification_note,
                    loaded_at=excluded.loaded_at
                """,
                (
                    TRANSLATION_ID,
                    "World English Bible",
                    "WEBP",
                    "eng",
                    "American English",
                    "66-book Protestant edition (updated text; LORD)",
                    SOURCE_URL,
                    "eBible VPL XML",
                    actual_sha256,
                    "Public Domain",
                    LICENSE_URL,
                    "WEBP Romans 14:24-26 map to canonical Romans 16:25-27; "
                    "the original WEBP references are retained in source_ref. "
                    "Four canonical textual-variant verses are explicitly marked omitted.",
                ),
            )
            cur.execute(
                "DELETE FROM verse_translation WHERE translation_id=%s",
                (TRANSLATION_ID,),
            )
            with cur.copy(
                "COPY verse_translation "
                "(translation_id,verse_id,source_ref,verse_text,status) FROM STDIN"
            ) as copy:
                for row in load_rows:
                    copy.write_row(row)
        conn.commit()

    print(
        f"Loaded {len(load_rows) - len(EXPECTED_CANONICAL_OMISSIONS)} WEBP verse texts "
        f"and {len(EXPECTED_CANONICAL_OMISSIONS)} explicit omissions from {archive_path} "
        f"({len(SOURCE_TO_CANONICAL_REF)} reference remaps; "
        f"{len(blank_refs)} empty source placeholders validated)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
