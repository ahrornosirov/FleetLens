"""Measure the deployed tire screen and three candidate heads on completed fleet photos."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment

from calibrate_fleet import PHOTO_BATCH
from check_tire_photo import (BASE, CLASSIFIER, FEATURES, PILOT_THRESHOLD, WHEELS,
                              classify_regions, extract_tire_regions, load_classifier)
from evaluate_reviewed_fleet import FLEET, RUN


HEADS = {'A_pilot': CLASSIFIER, **{name: RUN / (name + '.npz') for name in
                                  ('B_expanded', 'C_combined', 'D_tyrenet_only')}}
ASSESSABLE = {'visible_defect', 'no_visible_issue_in_view'}
MATCH_IOU = .50


def match_boxes(references, detections):
    """Match the most pairs above the cutoff, breaking ties by total IoU."""
    if not references or not detections:
        return {}
    refs = np.asarray(references, dtype=float)[:, None, :]
    boxes = np.asarray(detections, dtype=float)[None, :, :]
    overlap = np.maximum(0, np.minimum(refs[:, :, 2:], boxes[:, :, 2:]) -
                         np.maximum(refs[:, :, :2], boxes[:, :, :2])).prod(axis=2)
    area = (refs[:, :, 2:] - refs[:, :, :2]).prod(axis=2) + (boxes[:, :, 2:] - boxes[:, :, :2]).prod(axis=2)
    iou = overlap / (area - overlap)
    benefit = np.where(iou >= MATCH_IOU, min(iou.shape) + 1 + iou, 0)
    rows, cols = linear_sum_assignment(benefit, maximize=True)
    return {int(row): (int(col), float(iou[row, col])) for row, col in zip(rows, cols)
            if iou[row, col] >= MATCH_IOU}


def measure_photo(doc, models, width, height):
    # All model heads share the detector, padding and crop gates.
    detections = next(iter(models.values()))['tires']
    references = [r for r in doc['regions'] if r['label'] in ASSESSABLE]
    normalized = [np.asarray(r['box']) / [width, height, width, height] for r in references]
    matches = match_boxes(normalized, [t['box'] for t in detections])
    region_cases = []
    for index, ref in enumerate(references):
        prediction, iou = matches.get(index, (None, None))
        region_cases.append({'region_id': ref['id'], 'label': ref['label'],
                             'defect_event_id': ref.get('defect_event_id', ''),
                             'matched_detection_index': prediction, 'iou': iou})
    used = {prediction for prediction, iou in matches.values()}
    by_model = {}
    for name, result in models.items():
        counts = Counter()
        for region in region_cases:
            index = region['matched_detection_index']
            defective = region['label'] == 'visible_defect'
            if index is None:
                state = 'no_matching_detection'
            else:
                state = {'possible_damage': 'alert', 'review_required': 'below_threshold',
                         'insufficient': 'crop_rejected'}[result['tires'][index]['status']]
            counts[('defect_' if defective else 'no_visible_issue_') + state] += 1
        alerts = [index for index, tire in enumerate(result['tires']) if tire['status'] == 'possible_damage']
        counts['alerts_total'] = len(alerts)
        counts['alerts_without_assessable_match'] = len(set(alerts) - used)
        counts['photos_alerted'] = int(bool(alerts))
        counts['alerts_on_no_tire_photos'] = len(alerts) if doc['outcome'] == 'no_tire_visible' else 0
        by_model[name] = {'counts': dict(counts), 'detections': result['tires']}
    return {'photo_outcome': doc['outcome'], 'unassessable_regions': len(doc['regions']) - len(references),
            'assessable_regions': region_cases, 'detections_without_assessable_match': len(detections) - len(matches),
            'models': by_model}


def evaluate(verify_api=False):
    db_path = (FLEET / 'tire_review_v1/labels.sqlite3').resolve()
    with closing(sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True)) as db:
        docs = [(file, json.loads(body)) for file, body in db.execute('SELECT photo,document FROM reviews ORDER BY photo')]
    completed = [(file, doc) for file, doc in docs if doc['outcome'] != 'pending']
    wheel_split = {r['id']: r['split'] for r in json.loads((FLEET / 'wheel_round2/annotations.json').read_text())}
    all_files = {'detector': WHEELS, 'feature_extractor': FEATURES, **HEADS}
    digests = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in all_files.items()}
    heads = {name: load_classifier(path, digests['feature_extractor']) for name, path in HEADS.items()}
    cases = []
    with TemporaryDirectory() as tmp:
        python = BASE.parent / 'truck-pti/.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        batch = dict(instance=tmp, photos=[str(FLEET/'images'/name) for name, _ in completed], verify=verify_api)
        proc = subprocess.run([str(python), str(BASE/'fleet_eval_uploads.py')], input=json.dumps(batch),
                              text=True, stdout=subprocess.PIPE, check=True)
        for (photo, doc), saved in zip(completed, json.loads(proc.stdout), strict=True):
            with Image.open(FLEET / 'images' / photo) as original:
                if original.getexif().get(274, 1) != 1:
                    raise ValueError(f'Confirm annotation orientation for {photo} before scoring.')
            path = Path(tmp) / 'uploads' / saved['filename']
            with Image.open(path) as uploaded:
                width, height = uploaded.size
            regions, vectors = extract_tire_regions(path)
            models = {name: classify_regions(regions, vectors, weights, name) for name, weights in heads.items()}
            if verify_api:
                if saved['pilot'] != dict(models['A_pilot'], model='tire-condition-pilot'):
                    raise ValueError(f'Pilot output differs from the tire-check endpoint on {photo}')
            case = measure_photo(doc, models, width, height)
            case.update(photo=photo, truck_id=doc.get('truck_id',''), detector_split=wheel_split.get(Path(photo).stem, 'unassigned'),
                        calibration_photo=photo in PHOTO_BATCH)
            cases.append(case)
    totals = {name: dict(sum((Counter(case['models'][name]['counts']) for case in cases), Counter()))
              for name in HEADS}
    linked = {}
    unlinked = 0
    for case in cases:
        for region in case['assessable_regions']:
            if region['label'] != 'visible_defect':
                continue
            if not case['truck_id'] or not region['defect_event_id']:
                unlinked += 1
                continue
            key = (case['truck_id'], region['defect_event_id'])
            hits = linked.setdefault(key, set())
            idx = region['matched_detection_index']
            if idx is not None:
                hits.update(name for name, result in case['models'].items()
                            if result['detections'][idx]['status'] == 'possible_damage')
    return {'unit': 'Reviewed image region; repeat views may depict the same physical tire.',
            'scope': 'Descriptive audit of all completed main-desk photos, including development data. '
                     'Unmatched alerts can include unassessable or unannotated regions.',
            'linked_defect_events': len(linked), 'unlinked_defect_regions': unlinked,
            'linked_events_caught': {name:sum(name in hits for hits in linked.values()) for name in HEADS},
            'completed_photos': len(cases), 'drafts_excluded': len(docs) - len(completed),
            'threshold': PILOT_THRESHOLD, 'minimum_match_iou': MATCH_IOU,
            'api_verified_photos': len(cases) if verify_api else 0,
            'checkpoint_sha256': digests, 'model_counts': totals, 'photos': cases}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-api', action='store_true', help='Compare pilot predictions with the tire-check endpoint.')
    args = parser.parse_args()
    summary = evaluate(args.verify_api)
    result = RUN / 'fleet_pipeline.json'
    result.write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: summary[k] for k in ('completed_photos', 'api_verified_photos', 'model_counts')}, indent=2))
