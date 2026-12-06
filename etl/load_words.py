#!/usr/bin/env python3
"""
Phase 4: load word-by-word tagged Hebrew (TAHOT) + Greek (TAGNT) into Postgres.
Run db/phase4_words.sql first.

Reads (under sources/stepbible/Translators Amalgamated OT+NT/):
    TAHOT Gen-Deu / Jos-Est / Job-Sng / Isa-Mal   (Hebrew OT)
    TAGNT Mat-Jhn / Act-Rev                         (Greek NT)

Each file mixes: doc header, per-verse interlinear blocks (lines starting '#'),
repeating column-header rows, and the per-word data rows we want (first field
looks like 'Gen.1.1#01=L' or 'Mat.1.1#03=NKO'). Column order differs between
TAHOT and TAGNT, so each is parsed with its own layout.

After loading, words are aligned to Theographic verses by English versification
(book_order + chapter_num + verse_num).

Usage: python etl/load_words.py [--sources sources]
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

OT = ["Gen", "Exo", "Lev", "Num", "Deu", "Jos", "Jdg", "Rut", "1Sa", "2Sa",
      "1Ki", "2Ki", "1Ch", "2Ch", "Ezr", "Neh", "Est", "Job", "Psa", "Pro",
      "Ecc", "Sng", "Isa", "Jer", "Lam", "Ezk", "Dan", "Hos", "Jol", "Amo",
      "Oba", "Jon", "Mic", "Nam", "Hab", "Zep", "Hag", "Zec", "Mal"]
NT = ["Mat", "Mrk", "Luk", "Jhn", "Act", "Rom", "1Co", "2Co", "Gal", "Eph",
      "Php", "Col", "1Th", "2Th", "1Ti", "2Ti", "Tit", "Phm", "Heb", "Jas",
      "1Pe", "2Pe", "1Jn", "2Jn", "3Jn", "Jud", "Rev"]
BOOK_NUM = {a: i + 1 for i, a in enumerate(OT + NT)}

REFTYPE_RE = re.compile(r"^([^#\t]+)#(\d+)=?([^\t]*)$")
ROOT_RE = re.compile(r"\{([^}]+)\}")
NAME_REF_RE = re.compile(r"@([A-Za-z0-9]+\.\d+\.\d+(?:-[A-Za-z0-9]+)?)")
HEB_LEMMA_RE = re.compile(r"\{H[^=}]+=([^=}]+)=")


def parse_ref(field0: str):
    """'Gen.31.55(32.1)#01=L' -> (book_num, 31, 55, 1, 'L', 'Gen.31.55')."""
    m = REFTYPE_RE.match(field0)
    if not m:
        return None
    eng = m.group(1).split("(")[0].strip()      # English ref, drop (Heb)
    parts = eng.split(".")
    if len(parts) < 3:
        return None
    bnum = BOOK_NUM.get(parts[0])
    if not bnum:
        return None
    try:
        ch = int(re.sub(r"\D", "", parts[1]))
        vs = int(re.sub(r"\D", "", parts[2]))
    except ValueError:
        return None
    return bnum, ch, vs, int(m.group(2)), (m.group(3) or None), eng


def clean(s):
    s = (s or "").strip()
    return s or None


def parse_hebrew(f):
    # 0 Ref&Type 1 Hebrew 2 Translit 3 Translation 4 dStrongs 5 Grammar
    # 6 MeaningVar 7 SpellingVar 8 Root+Inst 9 AltStrongs 10 Conjoin 11 Expanded
    dall = clean(f[4]) if len(f) > 4 else None
    m = ROOT_RE.search(dall) if dall else None
    root = m.group(1) if m else dall
    expanded = clean(f[11]) if len(f) > 11 else None
    name_ref = None
    lemma = None
    if expanded:
        nm = NAME_REF_RE.search(expanded)
        name_ref = nm.group(1) if nm else None
        lm = HEB_LEMMA_RE.search(expanded)
        lemma = lm.group(1) if lm else None
    return dict(surface=clean(f[1]) if len(f) > 1 else None,
                translit=clean(f[2]) if len(f) > 2 else None,
                gloss=clean(f[3]) if len(f) > 3 else None,
                dstrong=root, dstrongs_all=dall,
                morph=clean(f[5]) if len(f) > 5 else None,
                lemma=lemma, name_ref=name_ref)


def parse_greek(f):
    # 0 Ref&Type 1 Greek(translit) 2 English 3 dStrong=Grammar 4 Lemma=Gloss
    # 5 editions 6 MeaningVar 7 SpellingVar 8 Spanish 9 Sub-meaning 10 Conjoin
    # 11 sStrong+Inst 12 AltStrongs
    surface, translit = None, None
    if len(f) > 1 and f[1].strip():
        gm = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", f[1].strip())
        if gm:
            surface, translit = gm.group(1).strip(), gm.group(2).strip()
        else:
            surface = f[1].strip()
    dstrong, morph = None, None
    if len(f) > 3 and f[3].strip():
        dstrong, _, morph = f[3].strip().partition("=")
        dstrong, morph = dstrong or None, morph or None
    lemma = None
    if len(f) > 4 and f[4].strip():
        lemma = f[4].split("=", 1)[0].strip() or None
    name_ref = None
    if len(f) > 9 and f[9].strip():
        nm = NAME_REF_RE.search(f[9])
        name_ref = nm.group(1) if nm else None
    return dict(surface=surface, translit=translit,
                gloss=clean(f[2]) if len(f) > 2 else None,
                dstrong=dstrong, dstrongs_all=dstrong,
                morph=morph, lemma=lemma, name_ref=name_ref)


def iter_rows(path: str, lang: str):
    parse = parse_hebrew if lang == "H" else parse_greek
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line or line[0] == "#" or "#" not in line[:40]:
                continue
            f = line.rstrip("\n").split("\t")
            ref = parse_ref(f[0])
            if not ref:
                continue
            bnum, ch, vs, wn, ttype, engref = ref
            d = parse(f)
            yield (bnum, ch, vs, wn, engref, lang, ttype, d["surface"],
                   d["translit"], d["gloss"], d["dstrong"], d["dstrongs_all"],
                   d["morph"], d["lemma"], d["name_ref"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="sources")
    args = ap.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")

    base = Path(args.sources) / "stepbible" / "Translators Amalgamated OT+NT"

    def find(prefix):
        hits = sorted(glob.glob(str(base / f"{prefix}*.txt")))
        if not hits:
            sys.exit(f"No files matching {prefix}* under {base}")
        return hits

    jobs = [(p, "H") for p in find("TAHOT")] + [(p, "G") for p in find("TAGNT")]
    print("Files:")
    for p, lang in jobs:
        print(f"  [{lang}] {os.path.basename(p)}")

    cols = ("book_num,chapter,verse,word_num,ref,lang,text_type,surface,"
            "translit,gloss,dstrong,dstrongs_all,morph,lemma,name_ref")

    total = 0
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE word RESTART IDENTITY;")
            with cur.copy(f"COPY word ({cols}) FROM STDIN") as copy:
                for path, lang in jobs:
                    n = 0
                    for row in iter_rows(path, lang):
                        copy.write_row(row)
                        n += 1
                    total += n
                    print(f"  loaded {n:>7} words from {os.path.basename(path)}")
            print(f"\nAligning words to verses...")
            cur.execute("""
                UPDATE word w SET verse_id = v.id
                FROM verse v
                JOIN book b    ON b.id = v.book_id
                JOIN chapter c ON c.id = v.chapter_id
                WHERE b.book_order = w.book_num
                  AND c.chapter_num = w.chapter
                  AND v.verse_num   = w.verse
            """)
        conn.commit()

    print(f"\nLoaded {total} words total.")


if __name__ == "__main__":
    main()
