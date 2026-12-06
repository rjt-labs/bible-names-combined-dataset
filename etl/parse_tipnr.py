#!/usr/bin/env python3
"""
Parse STEP TIPNR (Translators Individualised Proper Names with References) into
Postgres (Phase 2a).  Run db/phase2_tipnr.sql first to create the tables.

Reads:  sources/stepbible/Proper Nouns/TIPNR*.txt
Writes: tipnr_individual, tipnr_name, tipnr_strong, tipnr_ref

TIPNR format (tab-separated, multi-line records):
  $========== PERSON(s) | PLACE | OTHER            <- record delimiter + category
  <header line>   UnifiedName@Ref=uStrong \\t Description \\t Parents \\t Siblings
                  \\t Partners \\t Offspring \\t Tribe \\t #Summary \\t Type
  – Named \\t UniqueName \\t dStrong«eStrong=Heb \\t TransName \\t link \\t AllRefs
  – Greek \\t ...
  – Total \\t AllNames \\t AllDStrongs \\t AllRefs(abbrev) \\t Count
  @Briefest= ...  @Brief= ...  @Short= ...  @Article= ...

The documentation block at the top of the file is skipped because its "header"
lines do not contain '@' in the first field (real records look like Name@Ref=Str).

Usage:
    python etl/parse_tipnr.py
    python etl/parse_tipnr.py --sources sources
"""
from __future__ import annotations

import argparse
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

# Canonical book numbering: Gen=1..Mal=39, Mat=40..Rev=66 (Protestant canon).
OT = ["Gen", "Exo", "Lev", "Num", "Deu", "Jos", "Jdg", "Rut", "1Sa", "2Sa",
      "1Ki", "2Ki", "1Ch", "2Ch", "Ezr", "Neh", "Est", "Job", "Psa", "Pro",
      "Ecc", "Sng", "Isa", "Jer", "Lam", "Ezk", "Dan", "Hos", "Jol", "Amo",
      "Oba", "Jon", "Mic", "Nam", "Hab", "Zep", "Hag", "Zec", "Mal"]
NT = ["Mat", "Mrk", "Luk", "Jhn", "Act", "Rom", "1Co", "2Co", "Gal", "Eph",
      "Php", "Col", "1Th", "2Th", "1Ti", "2Ti", "Tit", "Phm", "Heb", "Jas",
      "1Pe", "2Pe", "1Jn", "2Jn", "3Jn", "Jud", "Rev"]
BOOK_NUM = {abbr: i + 1 for i, abbr in enumerate(OT + NT)}  # apocrypha -> absent

REF_RE = re.compile(r"^(?:LXX\s*)?([1-3]?[A-Za-z]{2,3})\.(\d+)\.(\d+)")


def parse_ref(token: str):
    """'Exo.7.10a' -> (2, 7, 10); returns None if book unknown/unparseable."""
    m = REF_RE.match(token.strip())
    if not m:
        return None
    bnum = BOOK_NUM.get(m.group(1))
    if not bnum:
        return None
    return (bnum, int(m.group(2)), int(m.group(3)))


def split_fields(line: str) -> list[str]:
    """Split on tabs, dropping trailing empty (padding) fields."""
    parts = line.rstrip("\n").split("\t")
    while parts and parts[-1].strip() == "":
        parts.pop()
    return parts


def strip_name(raw: str) -> str:
    """'Ham|Ammon(?)' -> 'Ham|Ammon'; drop trailing (?), (d), (a), (f) markers."""
    return re.sub(r"\([?dafx]\)\s*$", "", raw).strip()


CAT_RE = re.compile(r"^\$=+\s*(PERSON|PLACE|OTHER)")
DESC_KEYS = {"@Briefest=": "briefest", "@Brief=": "brief",
             "@Short=": "short", "@Article=": "article"}


def parse_block(category: str, lines: list[str]):
    """Return a dict describing one individual, or None to skip (doc/template)."""
    # find header = first non-blank line
    header = None
    rest_start = 0
    for i, ln in enumerate(lines):
        if ln.strip():
            header = ln
            rest_start = i + 1
            break
    if header is None:
        return None

    hf = split_fields(header)
    if not hf or "@" not in hf[0] or "=" not in hf[0]:
        return None  # documentation/template block, not a real record

    # field0: UnifiedName@Ref=uStrong
    label, _, ustrong = hf[0].rpartition("=")
    label = label.strip()
    ustrong = ustrong.strip()
    unified_name = strip_name(label.split("@", 1)[0])
    after_at = label.split("@", 1)[1] if "@" in label else ""
    first_ref = after_at.split("-", 1)[0].strip() if after_at else None
    fr = parse_ref(first_ref) if first_ref else None

    # summary = first field starting with '#'; type = field after it
    summary = None
    type_ = None
    for j, f in enumerate(hf):
        if f.startswith("#"):
            summary = f[1:].strip()
            if j + 1 < len(hf):
                type_ = hf[j + 1].strip()
            break
    if type_ is None and hf:
        last = hf[-1].strip()
        type_ = last if not last.startswith("#") else None

    rec = {
        "tipnr_id": label, "ustrong": ustrong, "category": category,
        "unified_name": unified_name, "first_ref": first_ref,
        "first_book_num": fr[0] if fr else None,
        "first_chapter": fr[1] if fr else None,
        "first_verse": fr[2] if fr else None,
        "type": type_, "summary": summary,
        "briefest": None, "brief": None, "short": None, "article": None,
        "parents_raw": None, "siblings_raw": None, "partners_raw": None,
        "offspring_raw": None, "tribe_nation": None,
        "header_raw": header.rstrip("\n"),
        "names": set(), "strongs": {}, "refs": set(),
    }
    rec["names"].add((unified_name, "unified"))

    # PERSON header genealogy fields (2..6)
    if category == "PERSON":
        def g(k):
            return hf[k].strip() if len(hf) > k and hf[k].strip() else None
        rec["parents_raw"] = g(2)
        rec["siblings_raw"] = g(3)
        rec["partners_raw"] = g(4)
        rec["offspring_raw"] = g(5)
        rec["tribe_nation"] = g(6)

    # sub-records and description lines
    for ln in lines[rest_start:]:
        s = ln.strip()
        if not s:
            continue
        if s.startswith("@"):
            for key, col in DESC_KEYS.items():
                if s.startswith(key):
                    rec[col] = s[len(key):].strip()
                    break
            continue
        if s.startswith("–") or s.startswith("-"):
            sf = split_fields(ln)
            sig = sf[0].strip() if sf else ""
            is_total = "Total" in sig
            # names: field1 UniqueName (AltName|UnifiedName@ref)
            if len(sf) > 1 and sf[1].strip():
                uq = strip_name(sf[1].split("@", 1)[0])
                if "|" in uq:
                    alt = uq.split("|", 1)[0].strip()
                    if alt:
                        rec["names"].add((alt, "alt"))
                elif uq and uq != unified_name:
                    rec["names"].add((uq, "alt"))
            # translated name: field3
            if not is_total and len(sf) > 3 and sf[3].strip():
                for t in re.split(r"[,/]", sf[3]):
                    t = t.strip()
                    if t:
                        rec["names"].add((t, "translated"))
            # strongs: field2 like H0175«H0175=אַהֲרֹן  (skip Total's comma list)
            if not is_total and len(sf) > 2 and "«" in sf[2]:
                dstrong, _, tail = sf[2].partition("«")
                estrong, _, heb = tail.partition("=")
                d = dstrong.strip()
                if d:
                    rec["strongs"][d] = (estrong.strip() or None, heb.strip() or None)
            # refs: last field of a non-Total sub-record is the exhaustive list
            if not is_total and len(sf) >= 6:
                for tok in sf[-1].split(";"):
                    pr = parse_ref(tok)
                    if pr:
                        rec["refs"].add(pr)

    return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="sources")
    args = ap.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")

    pattern = str(Path(args.sources) / "stepbible" / "Proper Nouns" / "TIPNR*.txt")
    files = glob.glob(pattern)
    if not files:
        sys.exit(f"TIPNR file not found at {pattern}\nRun scripts/fetch_sources.sh first.")
    path = files[0]
    print(f"Reading {path}")

    with open(path, encoding="utf-8") as fh:
        raw_lines = fh.readlines()

    # split into (category, block-lines) records on '$' delimiter lines
    records = []
    cur_cat = None
    buf: list[str] = []
    for ln in raw_lines:
        m = CAT_RE.match(ln)
        if m:
            if cur_cat is not None:
                records.append((cur_cat, buf))
            cur_cat = m.group(1)
            buf = []
        elif cur_cat is not None:
            buf.append(ln)
    if cur_cat is not None:
        records.append((cur_cat, buf))

    parsed = [r for cat, blk in records if (r := parse_block(cat, blk))]
    print(f"Parsed {len(parsed)} individuals "
          f"(from {len(records)} candidate blocks)")

    # de-dupe on tipnr_id (keep first)
    seen = set()
    uniq = []
    for r in parsed:
        if r["tipnr_id"] in seen:
            continue
        seen.add(r["tipnr_id"])
        uniq.append(r)
    if len(uniq) != len(parsed):
        print(f"  dropped {len(parsed) - len(uniq)} duplicate tipnr_id rows")

    ind_rows, name_rows, strong_rows, ref_rows = [], [], [], []
    for r in uniq:
        ind_rows.append((
            r["tipnr_id"], r["ustrong"], r["category"], r["unified_name"],
            r["first_ref"], r["first_book_num"], r["first_chapter"], r["first_verse"],
            r["type"], r["summary"], r["briefest"], r["brief"], r["short"],
            r["article"], r["parents_raw"], r["siblings_raw"], r["partners_raw"],
            r["offspring_raw"], r["tribe_nation"], r["header_raw"]))
        for nm, kind in r["names"]:
            if nm:
                name_rows.append((r["tipnr_id"], nm, kind))
        for d, (e, heb) in r["strongs"].items():
            strong_rows.append((r["tipnr_id"], d, e, heb))
        for (b, c, v) in r["refs"]:
            ref_rows.append((r["tipnr_id"], b, c, v))

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE tipnr_individual, tipnr_name, tipnr_strong, "
                        "tipnr_ref RESTART IDENTITY CASCADE;")
            cur.executemany(
                "INSERT INTO tipnr_individual (tipnr_id,ustrong,category,"
                "unified_name,first_ref,first_book_num,first_chapter,first_verse,"
                "type,summary,briefest,brief,short,article,parents_raw,siblings_raw,"
                "partners_raw,offspring_raw,tribe_nation,header_raw) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (tipnr_id) DO NOTHING", ind_rows)
            cur.executemany(
                "INSERT INTO tipnr_name (tipnr_id,name,kind) VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING", name_rows)
            cur.executemany(
                "INSERT INTO tipnr_strong (tipnr_id,dstrong,estrong,heb_grk) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", strong_rows)
            cur.executemany(
                "INSERT INTO tipnr_ref (tipnr_id,book_num,chapter,verse) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", ref_rows)
        conn.commit()

    print(f"  tipnr_individual: {len(ind_rows)}")
    print(f"  tipnr_name:       {len(name_rows)}")
    print(f"  tipnr_strong:     {len(strong_rows)}")
    print(f"  tipnr_ref:        {len(ref_rows)}")
    by_cat: dict[str, int] = {}
    for r in uniq:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + 1
    print(f"  by category:      {by_cat}")


if __name__ == "__main__":
    main()
