"""Fetch a reproducible expansion without changing the pilot manifest or audit bands."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re

from fetch_tire_condition import DATA, download

MANIFEST = DATA / 'expansion-v1.json'
# Preserve pilot training bands, avoid old validation, test and cutoff-audit bands.
# 701--750 was never used in the pilot or its subsequent cutoff audit.
BANDS = [(1, 100, 'train'), (301, 400, 'train'), (601, 700, 'train'),
         (751, 820, 'train'), (701, 750, 'test')]


def main():
    jobs = []
    for label in ('good','defective'):
        catalog = json.loads((DATA / (label + '.json')).read_text())
        for index, (low, high, split) in enumerate(BANDS):
            selected = [row for row in catalog if row['status'] == 'COMPLETED'
                        and low <= int(re.search(r'\d+', row['filename'])[0]) <= high]
            selected.sort(key=lambda row: hashlib.sha256(row['id'].encode()).digest())
            jobs.extend((label, row, split, index) for row in selected[:48])
    with ThreadPoolExecutor(max_workers=10) as pool:
        rows = []
        for row in pool.map(download,jobs):
            rows.append(row)
            if len(rows) % 50 == 0: print(f'{len(rows)}/{len(jobs)} images verified.', flush=True)
    assert len(rows) == 480
    tmp = MANIFEST.with_suffix('.tmp')
    tmp.write_text(json.dumps(rows,indent=2))
    tmp.replace(MANIFEST)


if __name__ == '__main__':
    main()
