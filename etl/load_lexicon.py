#!/usr/bin/env python3
"""
Phase 3: load the STEP brief lexicons (TBESH Hebrew + TBESG Greek) into Postgres.
Run db/phase3_lexicon.sql first.

Both files share an 8-column tab-separated table:
    eStrong  dStrong(+relation)  uStrong  Script  Translit  Morph  Gloss  Meaning
We keep only lines that begin with a Strong's number, which skips each file's
documentation header and TBESG's TIPNR-style proper-name preamble.

Usage: python etl/load_lexicon.py
"""
from __future__ import annotations

import glob
import os
import re
import sys
from pathlib import Path

try:
    import psycopg
except ImportError:
    sys.exit("psycopg not installed. Run: pip install -r etl/requirements.txt")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DATA_RE = re.compile(r"^[HG]\d{3,5}\t")


def parse_file(path: str, source: str):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not DATA_RE.match(line):
                continue
            f = line.rstrip("\n").split("\t")
            estrong = f[0].strip()
            dstrong, _, relation = (f[1] if len(f) > 1 else "").partition("=")
            dstrong = dstrong.strip()
            if not dstrong:
                continue
            relation = relation.strip() or None
            ustrong = None
            if len(f) > 2 and f[2].strip():
                ustrong = re.split(r"[,\s]", f[2].strip())[0] or None

            def g(i):
                return f[i].strip() if len(f) > i and f[i].strip() else None

            rows.append((dstrong, dstrong[0], estrong, ustrong, g(3), g(4),
                         g(5), g(6), g(7), relation, source))
    return rows


def find(sources: Path, needle: str) -> str:
    hits = [p for p in glob.glob(str(sources / "stepbible" / "Lexicons" / "*.txt"))
            if needle in os.path.basename(p)]
    if not hits:
        sys.exit(f"Lexicon file matching '{needle}' not found under "
                 f"{sources/'stepbible'/'Lexicons'}")
    return hits[0]


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="sources")
    args = ap.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")

    src = Path(args.sources)
    heb = find(src, "TBESH")
    grk = find(src, "TBESG")
    print(f"Hebrew: {os.path.basename(heb)}")
    print(f"Greek:  {os.path.basename(grk)}")

    rows = parse_file(heb, "TBESH") + parse_file(grk, "TBESG")

    # de-dupe on dstrong (keep first occurrence)
    seen, uniq = set(), []
    for r in rows:
        if r[0] in seen:
            continue
        seen.add(r[0])
        uniq.append(r)

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE lexicon RESTART IDENTITY CASCADE;")
            cur.executemany(
                "INSERT INTO lexicon (dstrong,lang,estrong,ustrong,script,translit,"
                "morph,gloss,meaning,relation,source) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (dstrong) DO NOTHING", uniq)
        conn.commit()

    heb_n = sum(1 for r in uniq if r[1] == "H")
    grk_n = sum(1 for r in uniq if r[1] == "G")
    print(f"\nLoaded {len(uniq)} lexicon entries "
          f"({heb_n} Hebrew, {grk_n} Greek; {len(rows) - len(uniq)} dup dStrongs skipped)")


if __name__ == "__main__":
    main()
