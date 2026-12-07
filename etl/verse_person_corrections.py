#!/usr/bin/env python3
"""Apply reviewed corrections to normalized verse-to-person links."""
import csv
from pathlib import Path


CORRECTIONS = Path(__file__).resolve().parents[1] / 'db' / 'verse_person_corrections.csv'


def apply_corrections(cur):
    """Apply the correction manifest inside the caller's transaction."""
    with CORRECTIONS.open(encoding='utf-8', newline='') as handle:
        rows = list(csv.DictReader(handle))
    seen = set()
    inserted = removed = 0
    cur.execute('LOCK TABLE public.verse_person IN SHARE ROW EXCLUSIVE MODE')
    for row in rows:
        ref, old, new = (row[key] for key in ('verse_osis', 'old_person_lookup', 'new_person_lookup'))
        key = ref, old
        if key in seen or old == new or not row['reason'].strip():
            raise ValueError(f'Invalid or repeated verse-person correction: {key}')
        seen.add(key)
        identities = cur.execute('''
            SELECT v.id, original.id, corrected.id
            FROM public.verse v, public.person original, public.person corrected
            WHERE v.osis_ref=%s AND original.person_lookup=%s AND corrected.person_lookup=%s
        ''', (ref, old, new)).fetchall()
        if len(identities) != 1:
            raise ValueError(f'Expected one verse and two exact person lookups: {key} → {new}')
        verse_id, old_id, new_id = identities[0]
        deleted = cur.execute('''
            DELETE FROM public.verse_person WHERE verse_id=%s AND person_id=%s RETURNING person_id
        ''', (verse_id, old_id)).fetchone()
        if deleted is None:
            if cur.execute('''
                SELECT 1 FROM public.verse_person WHERE verse_id=%s AND person_id=%s
            ''', (verse_id, new_id)).fetchone() is None:
                raise ValueError(f'Neither the original nor corrected link exists: {key} → {new}')
            continue
        removed += 1
        cur.execute('''
            INSERT INTO public.verse_person (verse_id, person_id) VALUES (%s,%s)
            ON CONFLICT (verse_id, person_id) DO NOTHING
        ''', (verse_id, new_id))
        inserted += cur.rowcount
    return removed, inserted


if __name__ == '__main__':
    import argparse
    import os
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Commit the corrections after validation')
    args = parser.parse_args()
    with psycopg.connect(os.environ['DATABASE_URL']) as db:
        with db.cursor() as cur:
            removed, inserted = apply_corrections(cur)
        if not args.apply:
            db.rollback()
    print(f'{"Applied" if args.apply else "Validated"}: {removed} stale links removed, {inserted} links inserted.')
