#!/usr/bin/env python3
"""Check file integrity and optionally compare a restored database with the release."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--database-url', help='A restored release database; read-only verification')
args = parser.parse_args()
manifest = json.loads((root / 'manifest.json').read_text())
for line in (root / 'SHA256SUMS').read_text().splitlines():
    expected, name = line.split('  ', 1)
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == expected, name
print('Release checksums passed')
if args.database_url:
    import psycopg
    from psycopg import sql
    with psycopg.connect(args.database_url) as conn:
        conn.execute('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY')
        tables = {r[0] for r in conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE'")}
        assert tables == set(manifest['tables']), 'Unexpected or missing tables'
        assert not conn.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name='private'").fetchone(), 'Unexpected schema'
        for table, count in manifest['tables'].items():
            assert conn.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table))).fetchone()[0] == count, table
            digest = hashlib.sha256()
            query = sql.SQL('COPY (SELECT * FROM public.{} t ORDER BY row_to_json(t)::text COLLATE "C") TO STDOUT WITH (FORMAT CSV, HEADER TRUE)').format(sql.Identifier(table))
            with conn.cursor().copy(query) as copy:
                for block in copy:
                    digest.update(block)
            expected = hashlib.sha256()
            with gzip.open(root / 'data' / (table + '.csv.gz'), 'rb') as f:
                while block := f.read(1024 * 1024):
                    expected.update(block)
            assert digest.digest() == expected.digest(), table + ': data differs'
        print('All 33 tables match the release CSV files exactly')
