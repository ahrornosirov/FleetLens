"""Compare the frozen tire pilot at two fixed cutoffs on fresh public filename bands."""
import argparse
import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from fetch_tire_condition import DATA, download
from tire_condition_baseline import BASE, FEATURES, features, pixels, thumbnail_hash

PILOT = BASE / 'runs/tire-condition-pilot'
OUTPUT = BASE / 'runs/tire-cutoff-audit'
BANDS = ((101, 150), (251, 300), (401, 450), (551, 600))
CUTOFFS = (.50, .10)


def select_images():
    jobs = []
    for label in ('defective', 'good'):
        catalog = json.loads((DATA / (label + '.json')).read_text())
        for block, (low, high) in enumerate(BANDS):
            rows = []
            for row in catalog:
                number = re.search(r'\d+', row['filename'])
                if number and low <= int(number[0]) <= high and row['status'] == 'COMPLETED':
                    rows.append(row)
            rows.sort(key=lambda row: hashlib.sha256(row['id'].encode()).digest())
            if len(rows) < 6:
                raise ValueError('Incomplete source band')
            jobs.extend((label, row, 'audit', block) for row in rows[:6])
    return jobs


def summarize(rows, cutoff):
    return {label: {status: sum(r['label'] == label and
                               (r['score'] >= cutoff) == (status == 'alert') for r in rows)
                    for status in ('alert', 'below')}
            for label in ('defective', 'good')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    args = parser.parse_args()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    manifest = OUTPUT / 'manifest.json'
    if args.fetch:
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(download, select_images()))
        manifest.write_text(json.dumps(rows, indent=2))
        print('Verified public images:', len(rows))
        return
    rows = json.loads(manifest.read_text())
    pilot = json.loads((PILOT / 'public_results.json').read_text())
    fingerprints = []
    for row in pilot['public_images']:
        fingerprints.append(thumbnail_hash(pixels(DATA / row['path'])))
    kept, excluded = [], []
    for row in rows:
        fingerprint = thumbnail_hash(pixels(DATA / row['path']))
        if any((fingerprint ^ other).bit_count() <= 3 for other in fingerprints):
            excluded.append(row['source'])
        else:
            kept.append(row)
            fingerprints.append(fingerprint)
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    vectors = features(YOLO(str(FEATURES)), [DATA / r['path'] for r in kept])
    with np.load(PILOT / 'classifier.npz') as weights:
        assert weights['checkpoint_sha256'].item() == hashlib.sha256(FEATURES.read_bytes()).hexdigest()
        logits = ((vectors - weights['mean']) / weights['scale']) @ weights['coef'] + weights['intercept']
    for row, score in zip(kept, 1 / (1 + np.exp(-logits)), strict=True):
        row['score'] = float(score)
    counts = {str(c): summarize(kept, c) for c in CUTOFFS}
    result = dict(bands=BANDS, excluded=excluded, counts=counts, images=kept)
    (OUTPUT / 'results.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(dict(excluded=excluded, counts=counts), indent=2))


if __name__ == '__main__':
    main()
