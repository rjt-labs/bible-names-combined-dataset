#!/usr/bin/env python3
"""
Load the Theographic JSON export into PostgreSQL (Phase 1: entity backbone).

Reads:  sources/theographic/json/*.json
Writes: node + edge tables defined in db/schema.sql  (run schema.sql first)

Connection: DATABASE_URL env var (see .env.example). Loaded from .env if present.

Idempotent: TRUNCATEs the theographic tables before loading, so it can be re-run.
Reference integrity: cross-references are validated in Python against the set of
loaded ids; dangling references are skipped and counted (not fatal).

Usage:
    python etl/load_theographic.py
    python etl/load_theographic.py --sources /path/to/sources
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from pathlib import Path

if __package__:
    from .verse_person_corrections import apply_corrections
else:
    from verse_person_corrections import apply_corrections

try:
    import psycopg
except ImportError:
    sys.exit("psycopg not installed. Run: pip install -r etl/requirements.txt")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # .env is optional


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def find_json_dir(sources_root: Path) -> Path:
    d = sources_root / "theographic" / "json"
    if not d.is_dir():
        sys.exit(f"Theographic json dir not found: {d}\n"
                 f"Run scripts/fetch_sources.sh first.")
    return d


def load_file(json_dir: Path, logical: str) -> list[dict]:
    """Load a json file case-insensitively (e.g. 'people' -> people.json)."""
    matches = [p for p in json_dir.glob("*.json")
               if p.stem.lower() == logical.lower()]
    if not matches:
        print(f"  ! {logical}.json not found — skipping")
        return []
    with open(matches[0], encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, list) else [data]


def norm(rec: dict) -> tuple[str | None, dict]:
    """Normalise a record to (id, fields), tolerating flattened variants."""
    if "fields" in rec and isinstance(rec["fields"], dict):
        fields = rec["fields"]
    else:
        fields = {k: v for k, v in rec.items() if k not in ("id", "createdTime")}
    rid = rec.get("id") or fields.get("placeLookup") or fields.get("personLookup")
    return rid, fields


def first(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def as_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def to_int(v):
    v = first(v)
    if v is None or v == "":
        return None
    try:
        return int(float(str(v)))
    except (ValueError, TypeError):
        return None


def to_float(v):
    v = first(v)
    if v is None or v == "":
        return None
    try:
        return float(str(v))
    except (ValueError, TypeError):
        return None


def to_bool(v):
    v = first(v)
    if isinstance(v, bool):
        return v
    if v is None:
        return None
    return str(v).strip().lower() in ("true", "1", "yes")


def to_text(v):
    v = first(v)
    return None if v is None else str(v)


# --------------------------------------------------------------------------- #
# main load
# --------------------------------------------------------------------------- #

NODE_TABLES = [
    "book", "chapter", "verse", "place", "person",
    "people_group", "event", "period", "easton",
]
EDGE_TABLES = [
    "person_relationship", "person_group_membership", "verse_person",
    "verse_place", "verse_people_group", "book_writer", "chapter_writer",
    "event_participant", "event_location", "event_verse",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="sources",
                    help="path to the sources/ directory (default: ./sources)")
    args = ap.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")

    json_dir = find_json_dir(Path(args.sources))
    print(f"Reading Theographic JSON from {json_dir}")

    # ---- read every source file into memory (normalised) -------------------
    raw = {name: [norm(r) for r in load_file(json_dir, fname)]
           for name, fname in {
               "books": "books", "chapters": "chapters", "verses": "verses",
               "places": "places", "people": "people",
               "peopleGroups": "peopleGroups", "events": "events",
               "periods": "periods", "easton": "easton",
           }.items()}

    # id sets + lookup maps for reference validation
    place_ids  = {rid for rid, _ in raw["places"] if rid}
    person_ids = {rid for rid, _ in raw["people"] if rid}
    verse_ids  = {rid for rid, _ in raw["verses"] if rid}
    book_ids   = {rid for rid, _ in raw["books"] if rid}
    chap_ids   = {rid for rid, _ in raw["chapters"] if rid}
    group_ids  = {rid for rid, _ in raw["peopleGroups"] if rid}
    event_ids  = {rid for rid, _ in raw["events"] if rid}
    # personLookup -> rec id (book.writers references personLookup strings)
    lookup2person = {f.get("personLookup"): rid
                     for rid, f in raw["people"] if rid and f.get("personLookup")}

    skipped = {"refs": 0}

    def valid(rid, idset):
        if rid in idset:
            return True
        skipped["refs"] += 1
        return False

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            print("Truncating existing theographic tables...")
            cur.execute("TRUNCATE " + ", ".join(NODE_TABLES + EDGE_TABLES)
                        + " RESTART IDENTITY CASCADE;")

            # ---- NODE: book ------------------------------------------------
            rows = [(rid, to_text(f.get("osisName")), to_text(f.get("bookName")),
                     to_text(f.get("shortName")), to_text(f.get("testament")),
                     to_text(f.get("bookDiv")), to_int(f.get("bookOrder")),
                     to_int(f.get("chapterCount")), to_int(f.get("verseCount")),
                     json.dumps(f))
                    for rid, f in raw["books"] if rid]
            cur.executemany(
                "INSERT INTO book (id,osis_name,book_name,short_name,testament,"
                "book_div,book_order,chapter_count,verse_count,raw) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING",
                rows)
            print(f"  book: {len(rows)}")

            # ---- NODE: chapter --------------------------------------------
            rows = [(rid, first(f.get("book")) if first(f.get("book")) in book_ids else None,
                     to_text(f.get("osisRef")), to_int(f.get("chapterNum")),
                     json.dumps(f))
                    for rid, f in raw["chapters"] if rid]
            cur.executemany(
                "INSERT INTO chapter (id,book_id,osis_ref,chapter_num,raw) "
                "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING", rows)
            print(f"  chapter: {len(rows)}")

            # ---- NODE: verse ----------------------------------------------
            rows = [(rid,
                     first(f.get("book")) if first(f.get("book")) in book_ids else None,
                     first(f.get("chapter")) if first(f.get("chapter")) in chap_ids else None,
                     to_text(f.get("osisRef")), to_int(f.get("verseNum")),
                     to_text(f.get("verseID")), to_text(f.get("verseText")),
                     to_int(f.get("yearNum")), json.dumps(f))
                    for rid, f in raw["verses"] if rid]
            cur.executemany(
                "INSERT INTO verse (id,book_id,chapter_id,osis_ref,verse_num,"
                "verse_seq,kjv_text,year_num,raw) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING", rows)
            print(f"  verse: {len(rows)}")

            # ---- NODE: place ----------------------------------------------
            rows = [(rid, to_int(f.get("placeID")), to_text(f.get("placeLookup")),
                     to_text(f.get("kjvName")), to_text(f.get("esvName")),
                     to_float(f.get("latitude")), to_float(f.get("longitude")),
                     to_text(f.get("featureType")), to_text(f.get("featureSubType")),
                     to_text(f.get("displayTitle")), to_text(f.get("aliases")),
                     to_text(f.get("slug")), first(f.get("rootID")),
                     first(f.get("duplicate_of")), json.dumps(f))
                    for rid, f in raw["places"] if rid]
            cur.executemany(
                "INSERT INTO place (id,place_num,place_lookup,kjv_name,esv_name,"
                "latitude,longitude,feature_type,feature_sub_type,display_title,"
                "aliases,slug,root_place_id,duplicate_of_id,raw) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (id) DO NOTHING", rows)
            print(f"  place: {len(rows)}")

            # ---- NODE: person ---------------------------------------------
            def easton_txt(f):
                dt = f.get("dictText")
                if isinstance(dt, list):
                    return "\n".join(str(x) for x in dt)
                return to_text(dt) or to_text(f.get("dictionaryText"))

            rows = [(rid, to_int(f.get("personID")), to_text(f.get("personLookup")),
                     to_text(f.get("name")), to_text(f.get("surname")),
                     to_bool(f.get("isProperName")), to_text(f.get("gender")),
                     to_int(f.get("birthYear")), to_int(f.get("deathYear")),
                     first(f.get("birthPlace")) if first(f.get("birthPlace")) in place_ids else None,
                     first(f.get("deathPlace")) if first(f.get("deathPlace")) in place_ids else None,
                     to_text(f.get("displayTitle")), to_text(f.get("alsoCalled")),
                     to_text(f.get("slug")), easton_txt(f), json.dumps(f))
                    for rid, f in raw["people"] if rid]
            cur.executemany(
                "INSERT INTO person (id,person_num,person_lookup,name,surname,"
                "is_proper_name,gender,birth_year,death_year,birth_place_id,"
                "death_place_id,display_title,also_called,slug,easton_text,raw) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (id) DO NOTHING", rows)
            print(f"  person: {len(rows)}")

            # ---- NODE: people_group ---------------------------------------
            rows = [(rid, to_text(f.get("groupName")), json.dumps(f))
                    for rid, f in raw["peopleGroups"] if rid]
            cur.executemany(
                "INSERT INTO people_group (id,group_name,raw) "
                "VALUES (%s,%s,%s) ON CONFLICT (id) DO NOTHING", rows)
            print(f"  people_group: {len(rows)}")

            # ---- NODE: event ----------------------------------------------
            rows = [(rid, to_int(f.get("eventID")), to_text(f.get("title")),
                     to_text(f.get("startDate")), to_text(f.get("duration")),
                     to_float(f.get("sortKey")), first(f.get("predecessor")),
                     first(f.get("partOf")), to_text(f.get("notes")), json.dumps(f))
                    for rid, f in raw["events"] if rid]
            cur.executemany(
                "INSERT INTO event (id,event_num,title,start_date,duration,"
                "sort_key,predecessor_id,part_of_id,notes,raw) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING", rows)
            print(f"  event: {len(rows)}")

            # ---- NODE: period ---------------------------------------------
            rows = [(rid, to_text(f.get("name") or f.get("title") or f.get("periodName")),
                     json.dumps(f))
                    for rid, f in raw["periods"] if rid]
            cur.executemany(
                "INSERT INTO period (id,name,raw) VALUES (%s,%s,%s) "
                "ON CONFLICT (id) DO NOTHING", rows)
            print(f"  period: {len(rows)}")

            # ---- NODE: easton ---------------------------------------------
            rows = [(rid, to_text(f.get("termLabel")), to_text(f.get("dictText")),
                     json.dumps(f))
                    for rid, f in raw["easton"] if rid]
            cur.executemany(
                "INSERT INTO easton (id,term_label,dict_text,raw) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING", rows)
            print(f"  easton: {len(rows)}")

            # ---- EDGES: person_relationship -------------------------------
            rel_map = {
                "father": "father", "mother": "mother", "children": "child",
                "siblings": "sibling",
                "halfSiblingsSameMother": "half_sibling_same_mother",
                "halfSiblingsSameFather": "half_sibling_same_father",
                "partners": "partner",
            }
            rel_rows = []
            for rid, f in raw["people"]:
                if not rid:
                    continue
                for src_field, rel_type in rel_map.items():
                    for other in as_list(f.get(src_field)):
                        if valid(other, person_ids):
                            rel_rows.append((rid, other, rel_type))
            cur.executemany(
                "INSERT INTO person_relationship (person_id,related_person_id,rel_type) "
                "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", rel_rows)
            print(f"  person_relationship: {len(rel_rows)}")

            # ---- EDGES: person_group_membership ---------------------------
            mem_rows = []
            for rid, f in raw["people"]:
                if not rid:
                    continue
                for g in as_list(f.get("memberOf")):
                    if valid(g, group_ids):
                        mem_rows.append((rid, g))
            cur.executemany(
                "INSERT INTO person_group_membership (person_id,people_group_id) "
                "VALUES (%s,%s) ON CONFLICT DO NOTHING", mem_rows)
            print(f"  person_group_membership: {len(mem_rows)}")

            # ---- EDGES from verses: people / places / groups --------------
            vp, vpl, vpg = [], [], []
            for rid, f in raw["verses"]:
                if not rid:
                    continue
                for p in as_list(f.get("people")):
                    if valid(p, person_ids):
                        vp.append((rid, p))
                for pl in as_list(f.get("places")):
                    if valid(pl, place_ids):
                        vpl.append((rid, pl))
                for g in as_list(f.get("peopleGroups")):
                    if valid(g, group_ids):
                        vpg.append((rid, g))
            cur.executemany("INSERT INTO verse_person (verse_id,person_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", vp)
            cur.executemany("INSERT INTO verse_place (verse_id,place_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", vpl)
            cur.executemany("INSERT INTO verse_people_group (verse_id,people_group_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", vpg)
            removed, inserted = apply_corrections(cur)
            print(f"  verse_person: {len(vp)} source links, {removed} stale links removed, {inserted} corrected links added")
            print(f"  verse_place: {len(vpl)}")
            print(f"  verse_people_group: {len(vpg)}")

            # ---- EDGES: book_writer (writers reference personLookup) ------
            bw = []
            for rid, f in raw["books"]:
                if not rid:
                    continue
                for w in as_list(f.get("writers")):
                    pid = w if w in person_ids else lookup2person.get(w)
                    if pid:
                        bw.append((rid, pid))
                    else:
                        skipped["refs"] += 1
            cur.executemany("INSERT INTO book_writer (book_id,person_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", bw)
            print(f"  book_writer: {len(bw)}")

            # ---- EDGES: chapter_writer (writer references rec id) ---------
            cw = []
            for rid, f in raw["chapters"]:
                if not rid:
                    continue
                for w in as_list(f.get("writer")):
                    pid = w if w in person_ids else lookup2person.get(w)
                    if pid:
                        cw.append((rid, pid))
                    else:
                        skipped["refs"] += 1
            cur.executemany("INSERT INTO chapter_writer (chapter_id,person_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", cw)
            print(f"  chapter_writer: {len(cw)}")

            # ---- EDGES: events --------------------------------------------
            ep, el, ev = [], [], []
            for rid, f in raw["events"]:
                if not rid:
                    continue
                for p in as_list(f.get("participants")):
                    if valid(p, person_ids):
                        ep.append((rid, p))
                for pl in as_list(f.get("locations")):
                    if valid(pl, place_ids):
                        el.append((rid, pl))
                for v in as_list(f.get("verses")):
                    if valid(v, verse_ids):
                        ev.append((rid, v))
            cur.executemany("INSERT INTO event_participant (event_id,person_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", ep)
            cur.executemany("INSERT INTO event_location (event_id,place_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", el)
            cur.executemany("INSERT INTO event_verse (event_id,verse_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING", ev)
            print(f"  event_participant: {len(ep)}")
            print(f"  event_location: {len(el)}")
            print(f"  event_verse: {len(ev)}")

        conn.commit()

    print(f"\nDone. Dangling references skipped: {skipped['refs']}")


if __name__ == "__main__":
    main()
