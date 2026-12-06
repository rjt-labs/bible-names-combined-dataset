#!/usr/bin/env python3
"""Validate and replace the project-authored entity identity layer.

The input is a JSONL file containing one complete identity record per canonical
person or place. The loader never changes source names, lookups, crosswalks, or
raw source JSON. By default it performs the complete load and rolls it back;
pass --apply to commit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

try:
    import psycopg
except ImportError:
    sys.exit("psycopg not installed. Run: pip install -r etl/requirements.txt")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


ENTITY_KEYS = {
    "id", "lookup", "name", "entity_kind", "source_type", "identity_title",
    "disambiguation_label", "short_description", "biblical_prominence",
    "identity_basis", "title_fact_ranks", "description_fact_ranks",
    "identity_facts", "overall_confidence", "review_status", "review_flags",
}
FACT_KEYS = {"rank", "kind", "text", "references", "support_type", "confidence"}
CONFIDENCE = {"high", "medium", "low"}
FORBIDDEN_KEY_PARTS = ("pericope", "chrono", "outline", "hierarchy")
PRIVATE_ID_RE = re.compile(r"\bp\d{5}\b", re.IGNORECASE)
SCRIPTURE_REF_RE = re.compile(
    r"^(?P<book>[1-3]?[A-Za-z]+)\.(?P<chapter>\d+)\.(?P<start>\d+)"
    r"(?:-(?P<end>\d+))?$"
)


def fail(message: str) -> None:
    raise ValueError(message)


def nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        fail(f"{label} must be a nonempty string")
    return value


def string_list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        fail(f"{label} must be an array of strings")
    return value


def scan_boundary(value: Any, path: str) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if any(part in key.casefold() for part in FORBIDDEN_KEY_PARTS):
                fail(f"private-boundary key at {path}.{key}")
            scan_boundary(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            scan_boundary(child, f"{path}[{index}]")
    elif isinstance(value, str):
        if re.search(r"\bpericopes?\b", value, re.IGNORECASE):
            fail(f"private-boundary term at {path}")
        if PRIVATE_ID_RE.search(value):
            fail(f"private-style identifier at {path}")


def expand_scripture_ref(ref: str, label: str) -> list[str]:
    match = SCRIPTURE_REF_RE.fullmatch(ref)
    if not match:
        fail(f"{label}: unsupported Scripture reference {ref!r}")
    start = int(match.group("start"))
    end = int(match.group("end") or start)
    if end < start:
        fail(f"{label}: reversed Scripture range {ref!r}")
    prefix = f"{match.group('book')}.{match.group('chapter')}."
    return [f"{prefix}{verse}" for verse in range(start, end + 1)]


def validate_record(record: Any, line_number: int) -> dict[str, Any]:
    label = f"line {line_number}"
    if not isinstance(record, dict):
        fail(f"{label}: record must be an object")
    missing = ENTITY_KEYS - record.keys()
    extra = record.keys() - ENTITY_KEYS
    if missing or extra:
        fail(f"{label}: key mismatch; missing={sorted(missing)}, extra={sorted(extra)}")
    scan_boundary(record, label)

    nonempty_string(record["id"], f"{label}.id")
    nonempty_string(record["lookup"], f"{label}.lookup")
    nonempty_string(record["name"], f"{label}.name")
    kind = record["entity_kind"]
    if kind not in {"person", "place"}:
        fail(f"{label}: unsupported entity_kind {kind!r}")
    for key in ("identity_title", "disambiguation_label", "short_description",
                "biblical_prominence"):
        nonempty_string(record[key], f"{label}.{key}")
    string_list(record["identity_basis"], f"{label}.identity_basis")
    string_list(record["review_flags"], f"{label}.review_flags")
    if record["overall_confidence"] not in CONFIDENCE:
        fail(f"{label}: invalid overall_confidence")

    facts = record["identity_facts"]
    if not isinstance(facts, list) or not facts:
        fail(f"{label}.identity_facts must be a nonempty array")
    ranks: list[int] = []
    for index, fact in enumerate(facts):
        fact_label = f"{label}.identity_facts[{index}]"
        if not isinstance(fact, dict) or set(fact) != FACT_KEYS:
            fail(f"{fact_label}: invalid keys")
        rank = fact["rank"]
        if not isinstance(rank, int) or isinstance(rank, bool) or rank <= 0:
            fail(f"{fact_label}.rank must be a positive integer")
        ranks.append(rank)
        nonempty_string(fact["kind"], f"{fact_label}.kind")
        nonempty_string(fact["text"], f"{fact_label}.text")
        refs = string_list(fact["references"], f"{fact_label}.references")
        if any(not ref.strip() for ref in refs):
            fail(f"{fact_label}.references contains an empty value")
        for ref in refs:
            expand_scripture_ref(ref, f"{fact_label}.references")
        nonempty_string(fact["support_type"], f"{fact_label}.support_type")
        if fact["confidence"] not in CONFIDENCE:
            fail(f"{fact_label}: invalid confidence")
        if not refs and not (
            fact["support_type"] == "source_metadata"
            and record["biblical_prominence"] == "source_artifact"
        ):
            fail(f"{fact_label}: a non-artifact fact has no Scripture references")

    if sorted(ranks) != list(range(1, len(facts) + 1)):
        fail(f"{label}: fact ranks must be unique and contiguous from 1")
    rank_set = set(ranks)
    for key in ("title_fact_ranks", "description_fact_ranks"):
        selected = record[key]
        if (not isinstance(selected, list)
                or any(not isinstance(rank, int) or isinstance(rank, bool) for rank in selected)
                or not set(selected) <= rank_set):
            fail(f"{label}.{key} must reference existing fact ranks")
    return record


def read_records(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                fail(f"line {line_number}: blank JSONL lines are not allowed")
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                fail(f"line {line_number}: invalid JSON: {exc}")
            records.append(validate_record(raw, line_number))
    if not records:
        fail("input contains no records")

    ids = [record["id"] for record in records]
    duplicates = [key for key, count in Counter(ids).items() if count > 1]
    if duplicates:
        fail(f"duplicate entity IDs: {duplicates[:10]}")

    same_names: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        same_names[(record["entity_kind"], record["name"].casefold())].append(record)
    for key, group in same_names.items():
        if len(group) < 2:
            continue
        for field in ("identity_title", "disambiguation_label"):
            values = [record[field].casefold() for record in group]
            if len(values) != len(set(values)):
                fail(f"same-name {field} collision for {key[0]} name {key[1]!r}")
    return records


def load_database(records: list[dict[str, Any]], dsn: str, apply: bool, status: str) -> dict[str, int]:
    by_kind = {
        kind: [record for record in records if record["entity_kind"] == kind]
        for kind in ("person", "place")
    }
    all_refs = {
        point
        for record in records
        for fact in record["identity_facts"]
        for ref in fact["references"]
        for point in expand_scripture_ref(ref, f"{record['id']}.identity_facts")
    }

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("LOCK TABLE person, place IN SHARE ROW EXCLUSIVE MODE")
            db_rows = {
                "person": {
                    row[0]: (row[1], row[2])
                    for row in cur.execute("SELECT id, person_lookup, name FROM person")
                },
                "place": {
                    row[0]: (row[1], row[2])
                    for row in cur.execute("SELECT id, place_lookup, kjv_name FROM place")
                },
            }
            for kind in ("person", "place"):
                file_ids = {record["id"] for record in by_kind[kind]}
                database_ids = set(db_rows[kind])
                if file_ids != database_ids:
                    fail(
                        f"{kind} ID coverage mismatch: "
                        f"missing_in_database={len(file_ids - database_ids)}, "
                        f"missing_in_input={len(database_ids - file_ids)}"
                    )
                for record in by_kind[kind]:
                    lookup, name = db_rows[kind][record["id"]]
                    if record["lookup"] != lookup or record["name"] != name:
                        fail(f"canonical lookup/name mismatch for {kind} {record['id']}")

            if all_refs:
                resolved = {
                    row[0] for row in cur.execute(
                        "SELECT osis_ref FROM verse WHERE osis_ref = ANY(%s)",
                        (list(all_refs),),
                    )
                }
                missing_refs = sorted(all_refs - resolved)
                if missing_refs:
                    fail(f"unresolved Scripture references: {missing_refs[:20]}")

            update_sql = """
                UPDATE {table} SET
                    identity_title=%s,
                    identity_disambiguation_label=%s,
                    identity_short_description=%s,
                    identity_prominence=%s,
                    identity_basis=%s,
                    identity_title_fact_ranks=%s,
                    identity_description_fact_ranks=%s,
                    identity_confidence=%s,
                    identity_status=%s,
                    identity_review_flags=%s
                WHERE id=%s
            """
            for kind in ("person", "place"):
                cur.executemany(
                    update_sql.format(table=kind),
                    [(
                        record["identity_title"],
                        record["disambiguation_label"],
                        record["short_description"],
                        record["biblical_prominence"],
                        record["identity_basis"],
                        record["title_fact_ranks"],
                        record["description_fact_ranks"],
                        record["overall_confidence"],
                        status,
                        record["review_flags"],
                        record["id"],
                    ) for record in by_kind[kind]],
                )

            cur.execute("DELETE FROM person_identity_fact")
            cur.execute("DELETE FROM place_identity_fact")
            for kind in ("person", "place"):
                id_column = f"{kind}_id"
                table = f"{kind}_identity_fact"
                fact_rows = [
                    (
                        record["id"], fact["rank"], fact["kind"], fact["text"],
                        fact["references"], fact["support_type"], fact["confidence"],
                    )
                    for record in by_kind[kind]
                    for fact in record["identity_facts"]
                ]
                cur.executemany(
                    f"INSERT INTO {table} ({id_column}, fact_rank, fact_kind, fact_text, "
                    "scripture_refs, support_type, confidence) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    fact_rows,
                )

            counts = {
                "people": cur.execute(
                    "SELECT count(*) FROM person WHERE identity_status=%s", (status,)
                ).fetchone()[0],
                "places": cur.execute(
                    "SELECT count(*) FROM place WHERE identity_status=%s", (status,)
                ).fetchone()[0],
                "person_facts": cur.execute("SELECT count(*) FROM person_identity_fact").fetchone()[0],
                "place_facts": cur.execute("SELECT count(*) FROM place_identity_fact").fetchone()[0],
            }
            if counts["people"] != len(by_kind["person"]):
                fail("post-load person count mismatch")
            if counts["places"] != len(by_kind["place"]):
                fail("post-load place count mismatch")
            expected_facts = {
                kind: sum(len(record["identity_facts"]) for record in by_kind[kind])
                for kind in ("person", "place")
            }
            if counts["person_facts"] != expected_facts["person"]:
                fail("post-load person fact count mismatch")
            if counts["place_facts"] != expected_facts["place"]:
                fail("post-load place fact count mismatch")

        if apply:
            conn.commit()
        else:
            conn.rollback()
        return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path, help="complete identity JSONL")
    parser.add_argument("--apply", action="store_true", help="commit the replacement (default: roll back)")
    parser.add_argument("--status", default="ai_best_effort", help="status stored on every loaded entity")
    args = parser.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")
    try:
        records = read_records(args.input)
        digest = hashlib.sha256(args.input.read_bytes()).hexdigest()
        counts = load_database(records, dsn, args.apply, args.status)
    except (OSError, ValueError, psycopg.Error) as exc:
        sys.exit(f"ERROR: {exc}")

    print(f"Input: {args.input}")
    print(f"SHA-256: {digest}")
    print(f"Records: {len(records):,} ({counts['people']:,} people, {counts['places']:,} places)")
    print(f"Facts: {counts['person_facts'] + counts['place_facts']:,} "
          f"({counts['person_facts']:,} people, {counts['place_facts']:,} places)")
    print(f"Status: {args.status}")
    print("Result: COMMITTED" if args.apply else "Result: VALIDATED AND ROLLED BACK (dry run)")


if __name__ == "__main__":
    main()
