#!/usr/bin/env python3
"""
Phase 5: load the OpenScriptures Westminster Leningrad Codex (morphhb) into
Postgres. Run db/phase5_wlc.sql first.

Reads sources/morphhb/wlc/*.xml — OSIS XML, one file per OT book:
    <verse osisID="Ruth.1.1">
      <w lemma="l/1481 a" morph="HR/Vqc" id="08qNN">לָ/גוּר֙</w> ...
    </verse>

lemma = [prefix/.../]NUMBER[ letter][+]  where the trailing NUMBER(+letter) is the
Strong's root and the leading segments are morphological prefixes.

Words are aligned to Theographic verses by (book, chapter, verse). Note morphhb
uses Hebrew (MT) versification, so Psalms and a few other places won't align to
Theographic's English numbering — those show as verse_id NULL (expected).

Usage: python etl/load_wlc.py [--sources sources]
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET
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

NS = "{http://www.bibletechnologies.net/2003/OSIS/namespace}"

# OSIS OT book codes -> canonical book number 1..39
OSIS_OT = ["Gen", "Exod", "Lev", "Num", "Deut", "Josh", "Judg", "Ruth", "1Sam",
           "2Sam", "1Kgs", "2Kgs", "1Chr", "2Chr", "Ezra", "Neh", "Esth", "Job",
           "Ps", "Prov", "Eccl", "Song", "Isa", "Jer", "Lam", "Ezek", "Dan",
           "Hos", "Joel", "Amos", "Obad", "Jonah", "Mic", "Nah", "Hab", "Zeph",
           "Hag", "Zech", "Mal"]
BOOK_NUM = {code: i + 1 for i, code in enumerate(OSIS_OT)}

ROOT_RE = re.compile(r"(\d+)\s*([a-z])?")


def parse_lemma(lemma):
    """'l/1481 a' -> (prefix='l', strong='H1481', strong_full='H1481A')."""
    if not lemma:
        return None, None, None
    core = lemma.strip().rstrip("+").strip()
    parts = core.split("/")
    root = parts[-1].strip()
    prefix = "/".join(p.strip() for p in parts[:-1]) or None
    m = ROOT_RE.match(root)
    if not m:
        return prefix, None, None
    base = f"H{int(m.group(1)):04d}"
    full = base + (m.group(2).upper() if m.group(2) else "")
    return prefix, base, full


def iter_words(path):
    tree = ET.parse(path)
    for verse in tree.getroot().iter(NS + "verse"):
        osis = verse.get("osisID")
        if not osis:
            continue
        parts = osis.split(".")
        if len(parts) != 3:
            continue
        bnum = BOOK_NUM.get(parts[0])
        if not bnum:
            continue
        try:
            ch, vs = int(parts[1]), int(parts[2])
        except ValueError:
            continue
        pos = 0
        for w in verse.iter(NS + "w"):
            pos += 1
            lemma = w.get("lemma")
            prefix, strong, strong_full = parse_lemma(lemma)
            surface = "".join(w.itertext()).strip() or None
            yield (bnum, ch, vs, pos, osis, w.get("id"), surface, lemma,
                   prefix, strong, strong_full, w.get("morph"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="sources")
    args = ap.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")

    wlc_dir = Path(args.sources) / "morphhb" / "wlc"
    files = sorted(glob.glob(str(wlc_dir / "*.xml")))
    # keep only the 39 OT book files (skip any non-book xml like VerseMap)
    files = [f for f in files if Path(f).stem in BOOK_NUM]
    if not files:
        sys.exit(f"No WLC book XML found under {wlc_dir}")
    print(f"Found {len(files)} WLC book files")

    cols = ("book_num,chapter,verse,word_pos,ref,oshb_id,surface,lemma,"
            "prefix,strong,strong_full,morph")
    total = 0
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE wlc_word RESTART IDENTITY;")
            with cur.copy(f"COPY wlc_word ({cols}) FROM STDIN") as copy:
                for path in files:
                    n = 0
                    for row in iter_words(path):
                        copy.write_row(row)
                        n += 1
                    total += n
            print(f"Loaded {total} WLC words from {len(files)} books.")
            print("Aligning to verses...")
            cur.execute("""
                UPDATE wlc_word w SET verse_id = v.id
                FROM verse v
                JOIN book b    ON b.id = v.book_id
                JOIN chapter c ON c.id = v.chapter_id
                WHERE b.book_order = w.book_num
                  AND c.chapter_num = w.chapter
                  AND v.verse_num   = w.verse
            """)
        conn.commit()
    print("Done.")


if __name__ == "__main__":
    main()
