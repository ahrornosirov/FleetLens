"""Measure the deployed photo checker on the existing PTI holdout and public labels."""
import csv
import json
from pathlib import Path
import re
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'truck-pti'), str(ROOT/'training')]
from pti import create_app
from train_public_yolo import match

fleet = ROOT/'training/data/pti_nov23'
run = ROOT/'training/runs/tire-condition-pilot'
user_labels = list(csv.DictReader((fleet/'tire_review_v1/review.csv').open(newline='')))
holdout = [row for row in json.loads((fleet/'wheel_round2/annotations.json').read_text())
           if row['split'] == 'holdout']
cases = []
with TemporaryDirectory() as tmp:
    client = create_app({'DATA_DIR': tmp, 'TESTING': True}).test_client()
    token = re.search(r'name="csrf-token" content="([^"]+)"', client.get('/').text)[1]
    headers = {'X-CSRF-Token': token}
    case = client.post('/api/inspections', headers=headers,
                       json={'truck_id':'evaluation', 'inspection_date':'2026-11-23'}).json
    inspection = '/api/inspections/' + case['id']
    for row in holdout:
        source = fleet/'images'/(row['id']+'.png')
        with source.open('rb') as image:
            review = client.post(inspection + '/photos', headers=headers,
                                 data={'photos': (image, source.name)}).json
        assert review['added'] == 1, review
        photo = review['inspection']['photos'][-1]
        client.patch('/api/photos/' + photo['id'], headers=headers, json={'component':'tires_wheels', 'finding':'unreviewed'})
        start = perf_counter()
        response = client.post('/api/photos/' + photo['id'] + '/tire-check', headers=headers)
        elapsed = perf_counter()-start
        assert response.status_code == 200, response.json
        results = response.json['tires']
        scored = [(tire['score'], np.array(tire['box'])) for tire in results if tire['score'] is not None]
        # Preserve the detector's priority. These are padded regions used by the deployed classifier.
        matched, unmatched, missed = match(scored, row['boxes'])
        case = dict(photo=row['id'], group=row['group'], wheel_labels=len(row['boxes']),
                    matched_scored_regions=matched, unmatched_scored_regions=unmatched,
                    draft_wheels_without_matched_score=missed, scored_regions=len(scored),
                    extractions_without_score=len(results)-len(scored),
                    no_score=not scored, alerts=sum(tire['status']=='possible_damage' for tire in results),
                    seconds=round(elapsed, 3))
        cases.append(case)
        print(json.dumps(case), flush=True)

public = json.loads((run/'public_results.json').read_text())['public']
summary = {
    'public_classification': {key: public[key] for key in ('val', 'test')},
    'fleet_screening': {
        'photos': len(cases), 'reference_wheel_boxes': sum(row['wheel_labels'] for row in cases),
        'photos_with_score': sum(not row['no_score'] for row in cases),
        'photos_with_score_for_every_draft_wheel': sum(row['draft_wheels_without_matched_score']==0 for row in cases),
        'matched_scored_regions': sum(row['matched_scored_regions'] for row in cases),
        'unmatched_scored_regions': sum(row['unmatched_scored_regions'] for row in cases),
        'median_seconds': round(median(row['seconds'] for row in cases), 2),
        'reference': 'Draft boxes, two visually grouped sequences; match padded evaluated regions at IoU >= 0.50.',
        'fleet_tire_condition_labels': dict(pending=sum(row['label']=='pending' for row in user_labels),
            reviewer_condition_label=sum(row['label'] in {'visible_defect','no_visible_issue_in_view'} for row in user_labels)),
    },
    'fleet_cases': cases,
}
(run/'fleet_screening_measurement.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary['fleet_screening'],indent=2))
