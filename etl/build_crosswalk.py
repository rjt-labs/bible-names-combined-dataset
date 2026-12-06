#!/usr/bin/env python3
"""
Phase 2b/2c: build the Theographic <-> STEP TIPNR crosswalk.

Matching tiers (each disambiguated by verse-reference overlap so looser name
matches only stick when references agree):

  1. exact      - exact (normalized) name in the primary category
  2. exact_xcat - exact name in a fallback category (person -> OTHER/PLACE)
  3. collapsed  - no-space key (fixes hyphens: Nebuzar-adan)
  4. fuzzy      - transliteration variants (Zacharias/Zechariah) via similarity

Homonyms (same name, several individuals) are separated with a composite of
verse overlap + anchor verse (candidate's defining first-ref falls in the
person's verses) + genealogy (father/mother/children/siblings names matching the
candidate's parents/offspring). Genuinely tied cases are left for review and can
be resolved by hand via crosswalk_person_override (applied last; overrides win).

Prereqs: schema.sql, load_theographic.py, phase2_tipnr.sql, parse_tipnr.py,
         phase2_crosswalk.sql, phase2_overrides.sql  all run first.

Usage: python etl/build_crosswalk.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

try:
    import psycopg
except ImportError:
    sys.exit("psycopg not installed. Run: pip install -r etl/requirements.txt")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

FUZZY_THRESHOLD = 0.86
REL_THRESHOLD = 0.90


def norm(name: str) -> str:
    if not name:
        return ""
    name = re.sub(r"\(.*?\)", " ", name)
    name = unicodedata.normalize("NFKD", name)
    name = "".join(c for c in name if not unicodedata.combining(c))
    name = name.lower().replace("&", " ")
    name = re.sub(r"[^a-z0-9 ]", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def split_names(*vals) -> set[str]:
    out = set()
    for v in vals:
        if not v:
            continue
        for part in re.split(r"[,;/]", v):
            n = norm(part)
            if n:
                out.add(n)
    return out


def collapse(n: str) -> str:
    return n.replace(" ", "")


def overlap(a: set, b: set) -> int:
    return len(a & b) if a and b else 0


def ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def gen_score(theo_rel: set, cand_rel: set) -> int:
    """Count of the person's relatives whose name (fuzzily) appears among the
    candidate's parents/offspring/siblings."""
    if not theo_rel or not cand_rel:
        return 0
    c = 0
    for tn in theo_rel:
        if tn in cand_rel or any(ratio(tn, cn) >= REL_THRESHOLD for cn in cand_rel):
            c += 1
    return c


class Tipnr:
    def __init__(self, cur):
        cur.execute("SELECT tipnr_id, category, ustrong, first_book_num, "
                    "first_chapter, first_verse FROM tipnr_individual")
        self.cat, self.ustrong, self.first_bcv = {}, {}, {}
        for tid, cat, us, fb, fc, fv in cur.fetchall():
            self.cat[tid] = cat
            self.ustrong[tid] = us
            if fb and fc and fv:
                self.first_bcv[tid] = (fb, fc, fv)

        cur.execute("SELECT tipnr_id, name FROM tipnr_name")
        self.name_index = defaultdict(set)
        self.collapsed = defaultdict(set)
        self.fuzzy = defaultdict(list)
        for tid, nm in cur.fetchall():
            n = norm(nm)
            if not n:
                continue
            self.name_index[n].add(tid)
            self.collapsed[collapse(n)].add(tid)
            self.fuzzy[n[0]].append((n, tid))

        cur.execute("SELECT tipnr_id, book_num, chapter, verse FROM tipnr_ref")
        self.refs = defaultdict(set)
        for tid, b, c, v in cur.fetchall():
            self.refs[tid].add((b, c, v))

        cur.execute("SELECT tipnr_id, dstrong FROM tipnr_strong")
        self.strongs = defaultdict(list)
        for tid, d in cur.fetchall():
            self.strongs[tid].append(d)

        # relative names parsed from parents/offspring/siblings/partners
        cur.execute("SELECT tipnr_id, parents_raw, offspring_raw, siblings_raw, "
                    "partners_raw FROM tipnr_individual")
        self.rel_names = defaultdict(set)
        for tid, *fields in cur.fetchall():
            for f in fields:
                if not f:
                    continue
                for part in re.split(r"[,+]", f):
                    nm = norm(part.split("@", 1)[0])
                    if nm:
                        self.rel_names[tid].add(nm)

    def exact(self, names, cat):
        out = set()
        for nm in names:
            for t in self.name_index.get(nm, ()):
                if self.cat.get(t) == cat:
                    out.add(t)
        return out

    def collapsed_hits(self, names, cats):
        out = set()
        for nm in names:
            for t in self.collapsed.get(collapse(nm), ()):
                if self.cat.get(t) in cats:
                    out.add(t)
        return out

    def fuzzy_hits(self, names, cats):
        out = set()
        for nm in names:
            if not nm:
                continue
            for cand_nm, t in self.fuzzy.get(nm[0], ()):
                if self.cat.get(t) in cats and ratio(nm, cand_nm) >= FUZZY_THRESHOLD:
                    out.add(t)
        return out


def alts_of(scored, T):
    return [{"tipnr_id": t, "overlap": ov, "gen": g, "anchor": a,
             "ustrong": T.ustrong.get(t), "category": T.cat.get(t)}
            for t, key, ov, g, a in scored[:6]]


def decide_multi(cands, theo_verses, theo_rel, T, default_method):
    """Composite disambiguation for homonyms."""
    scored = []
    for t in cands:
        ov = overlap(theo_verses, T.refs.get(t, set()))
        fb = T.first_bcv.get(t)
        anchor = 1 if (fb and fb in theo_verses) else 0
        gen = gen_score(theo_rel, T.rel_names.get(t, set()))
        contain = round(ov / max(1, len(T.refs.get(t, set()))), 3)
        scored.append((t, (gen, anchor, ov, contain), ov, gen, anchor))
    scored.sort(key=lambda r: r[1], reverse=True)
    alts = alts_of(scored, T)
    top = scored[0]
    sec = scored[1] if len(scored) > 1 else None
    tid, key, ov, gen, anchor = top
    decisive = sec is None or key > sec[1]
    if decisive and (gen > 0 or ov > 0):
        method = "genealogy" if gen > 0 else "name+refs"
        conf = "high" if (gen > 0 and (anchor or ov > 0)) else "medium"
        return (tid, method, conf, ov, len(cands), alts, T.cat.get(tid))
    return (None, "ambiguous", "low", ov, len(cands), alts, T.cat.get(tid))


def rank_simple(cands, theo_verses, T):
    scored = sorted(((t, overlap(theo_verses, T.refs.get(t, set()))) for t in cands),
                    key=lambda x: x[1], reverse=True)
    alts = [{"tipnr_id": t, "overlap": s, "ustrong": T.ustrong.get(t),
             "category": T.cat.get(t)} for t, s in scored[:6]]
    best_id, best = scored[0]
    second = scored[1][1] if len(scored) > 1 else -1
    return best_id, best, second, len(cands), alts


def resolve(theo_names, theo_verses, theo_rel, primary, fallbacks, T):
    allowed = {primary, *fallbacks}

    prim = T.exact(theo_names, primary)
    if prim:
        if len(prim) == 1:
            bid, best, _s, n, alts = rank_simple(prim, theo_verses, T)
            if best > 0:
                return (bid, "exact", "high", best, n, alts, primary)
            return (bid, "name_only", "medium", best, n, alts, primary)
        return decide_multi(prim, theo_verses, theo_rel, T, "name+refs")

    for fc in fallbacks:
        fb = T.exact(theo_names, fc)
        if fb:
            bid, best, second, n, alts = rank_simple(fb, theo_verses, T)
            if best > 0 and (n == 1 or best > second):
                return (bid, "exact_xcat", "medium", best, n, alts, fc)
            return (None, "ambiguous", "low", best, n, alts, fc)

    col = T.collapsed_hits(theo_names, allowed)
    if col:
        bid, best, second, n, alts = rank_simple(col, theo_verses, T)
        cat = T.cat.get(bid)
        if n == 1:
            return (bid, "collapsed", "high" if best > 0 else "medium", best, n, alts, cat)
        if best > 0 and best > second:
            return (bid, "collapsed", "medium", best, n, alts, cat)
        return (None, "ambiguous", "low", best, n, alts, cat)

    fz = T.fuzzy_hits(theo_names, allowed)
    if fz:
        bid, best, second, n, alts = rank_simple(fz, theo_verses, T)
        cat = T.cat.get(bid)
        if best > 0 and (n == 1 or best > second):
            return (bid, "fuzzy", "medium", best, n, alts, cat)
        return (None, "fuzzy", "low", best, n, alts, cat)

    return (None, "no_candidate", "none", 0, 0, [], None)


def load_theo_verses(cur, link_table, id_col):
    cur.execute(f"""
        SELECT l.{id_col}, b.book_order, c.chapter_num, v.verse_num
        FROM {link_table} l
        JOIN verse v   ON v.id = l.verse_id
        JOIN book  b   ON b.id = v.book_id
        JOIN chapter c ON c.id = v.chapter_id
        WHERE b.book_order IS NOT NULL AND c.chapter_num IS NOT NULL
              AND v.verse_num IS NOT NULL
    """)
    out = defaultdict(set)
    for pid, bn, ch, vs in cur.fetchall():
        out[pid].add((bn, ch, vs))
    return out


def load_theo_rel(cur):
    cur.execute("SELECT pr.person_id, f.name FROM person_relationship pr "
                "JOIN person f ON f.id = pr.related_person_id")
    out = defaultdict(set)
    for pid, nm in cur.fetchall():
        n = norm(nm)
        if n:
            out[pid].add(n)
    return out


def build_side(conn, T, kind, primary, fallbacks, link_table, id_col,
               name_sql, cw_table, id_pk, use_rel):
    cur = conn.cursor()
    theo_verses = load_theo_verses(cur, link_table, id_col)
    theo_rel = load_theo_rel(cur) if use_rel else {}
    cur.execute(name_sql)
    rows = cur.fetchall()

    cw_rows, assign = [], []
    stats = defaultdict(int)
    for r in rows:
        ent_id = r[0]
        theo_names = split_names(*r[1:])
        tv = theo_verses.get(ent_id, set())
        tr = theo_rel.get(ent_id, set())
        tid, method, conf, ov, n, alts, mcat = resolve(
            theo_names, tv, tr, primary, fallbacks, T)
        stats[conf] += 1
        tipnr_refs = len(T.refs.get(tid, set())) if tid else 0
        cw_rows.append((ent_id, tid, T.ustrong.get(tid) if tid else None, mcat,
                        method, conf, ov, len(tv), tipnr_refs, n, json.dumps(alts)))
        if tid and conf in ("high", "medium"):
            assign.append((tid, T.strongs.get(tid, []), ent_id))

    cur.execute(f"TRUNCATE {cw_table}")
    cur.executemany(
        f"INSERT INTO {cw_table} ({id_pk},tipnr_id,ustrong,matched_category,method,"
        "confidence,overlap,theo_verses,tipnr_refs,n_candidates,alt_candidates) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)", cw_rows)

    tbl = "person" if kind == "person" else "place"
    cur.executemany(f"UPDATE {tbl} SET tipnr_id=%s, strongs=%s WHERE id=%s",
                    [(a[0], a[1], a[2]) for a in assign])
    conn.commit()

    total, matched = len(rows), stats["high"] + stats["medium"]
    print(f"\n{kind.upper()}: {total} entities")
    for c in ("high", "medium", "low", "none"):
        print(f"  {c:6}: {stats[c]}")
    print(f"  assigned (high+medium): {matched}  ({matched * 100 // max(total,1)}%)")


def apply_overrides(conn, T):
    cur = conn.cursor()
    try:
        cur.execute("SELECT person_id, tipnr_id FROM crosswalk_person_override")
    except psycopg.errors.UndefinedTable:
        conn.rollback()
        print("\n(no crosswalk_person_override table; skipping overrides)")
        return
    ov = cur.fetchall()
    if not ov:
        print("\nOverrides applied: 0")
        return
    for pid, tid in ov:
        cur.execute("UPDATE person SET tipnr_id=%s, strongs=%s WHERE id=%s",
                    (tid, T.strongs.get(tid, []), pid))
        cur.execute("UPDATE crosswalk_person SET tipnr_id=%s, ustrong=%s, "
                    "method='override', confidence='high' WHERE person_id=%s",
                    (tid, T.ustrong.get(tid), pid))
    conn.commit()
    print(f"\nOverrides applied: {len(ov)}")


def main():
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL not set (see .env.example).")
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            print("Loading TIPNR indexes...")
            T = Tipnr(cur)
        build_side(conn, T, "person", "PERSON", ["OTHER", "PLACE"],
                   "verse_person", "person_id",
                   "SELECT id, name, also_called, display_title FROM person",
                   "crosswalk_person", "person_id", use_rel=True)
        build_side(conn, T, "place", "PLACE", ["OTHER"],
                   "verse_place", "place_id",
                   "SELECT id, kjv_name, esv_name, display_title, aliases FROM place",
                   "crosswalk_place", "place_id", use_rel=False)
        apply_overrides(conn, T)
    print("\nDone. Remaining review queue:  SELECT * FROM v_person_review_evidence;")


if __name__ == "__main__":
    main()
