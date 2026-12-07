# Release candidate validation

Version: 0.1.0-rc.3

The RC3 data was built from an isolated restore of RC2. Exact comparison with
RC2 found four replaced `verse_person` rows, all covered by the correction
manifest. The complete `verse_person` table contains 28,236 links. The other
32 table exports match RC2 byte for byte. Reapplying the manifest made no
further changes. Replaying the pinned Theographic source with its loader
reproduced all 28,236 links exactly.

Completed checks:

- Restored the compressed PostgreSQL snapshot into an empty, isolated PostgreSQL
  16 database with stop-on-error enabled; restoration succeeded.
- Compared the complete restored table inventory against the 33-table manifest.
- Compared every table count against the manifest.
- Re-exported every restored table and matched its complete content against its
  compressed CSV export using SHA-256. All 33 tables matched.
- Confirmed no additional private schema was restored and no chronology or
  pericope columns appear in the included tables.
- Checked the upstream repository revisions and clean source trees against
  SOURCES.lock, and verified the WEBP archive checksum.
- Checked Python syntax, shell syntax, and release file sizes.

These checks establish packaging consistency, not factual accuracy of individual
records. Known semantic issues remain documented in LIMITATIONS.md. A full
from-upstream rebuild has not been validated for this candidate; the snapshot and
CSV files preserve the final authored and matching records.

Repeat file checks with:

```bash
python scripts/verify_release.py
```

To check a restored database, install etl/requirements.txt and run:

```bash
python scripts/verify_release.py --database-url postgresql://localhost/bible_names_combined
```

Checksums do not authenticate a publisher; compare SHA256SUMS against a trusted
copy of the release metadata.
