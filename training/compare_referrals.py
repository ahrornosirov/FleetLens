"""Compare two fixed review queues using exported FleetLens inspections."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def summarize_set(report):
    photos = report['photos']
    if not photos:
        raise ValueError(f"Empty submission {report['id']}")
    scores, checkpoints = [], set()
    flagged = insufficient = False
    for photo in photos:
        check = photo.get('tire_check')
        if check:
            checkpoints.add((check['model'], check['threshold']))
            insufficient |= check['status'] == 'insufficient'
            for tire in check['tires']:
                insufficient |= tire['status'] == 'insufficient'
                if tire['score'] is not None:
                    score = tire['score']
                    if not math.isfinite(score) or not 0 <= score <= 1:
                        raise ValueError('Invalid tire score')
                    scores.append(score)
                    # Use the original decision, made before display rounding.
                    flagged |= tire['status'] == 'possible_damage'
    if len(checkpoints) > 1:
        raise ValueError('Mixed model settings within a submission')
    unclear = insufficient or any(p['quality']['flags'] for p in photos)
    checklist = report.get('view_checklist') or {}
    missing = bool(report['missing_components'] or any(not item['photo_ids'] for item in checklist.get('items', [])))
    return dict(inspection_id=report['id'], highest_score=max(scores, default=None), alert=flagged,
                evidence_gap=unclear or missing, incomplete_coverage=missing,
                unclear_image=unclear, settings=next(iter(checkpoints), None))


def compare(reports, budget, truth=None):
    cases = [summarize_set(r) for r in reports]
    ids = {c['inspection_id'] for c in cases}
    if len(ids) != len(cases) or not 0 < budget <= len(cases):
        raise ValueError('Use distinct inspections and a budget of 1 to the number of inspections.')
    if len({c['settings'] for c in cases if c['settings']}) > 1:
        raise ValueError('Use the same classifier and cutoff in all inspections.')
    truth = truth or {}
    if truth.keys() - ids:
        raise ValueError('Some ground truth refers to inspections absent from this comparison.')
    positives = {i for i in ids if truth.get(i) == 'yes'}
    unknown = {i for i in ids if truth.get(i) not in ('yes','no')}
    results = {}
    for policy in ('score_only', 'score_quality_coverage'):
        def rank(c):
            tier = 0 if policy == 'score_only' else (2 if c['alert'] else int(c['evidence_gap']))
            score = c['highest_score']
            return (-tier, -(score if score is not None else -1), c['inspection_id'])
        selected = sorted(cases, key=rank)[:budget]
        referred = {c['inspection_id'] for c in selected}
        decisions = []
        for case in selected:
            retake = (policy == 'score_quality_coverage' and case['evidence_gap'] and not case['alert'])
            decisions.append(dict(inspection_id=case['inspection_id'], action='request_view' if retake else 'detailed_review'))
        results[policy] = dict(decisions=decisions, requested_views=sum(d['action']=='request_view' for d in decisions),
                               known_positive_referred=len(positives & referred), known_positive_missed=len(positives-referred),
                               known_negative_referred=sum(truth.get(i)=='no' for i in referred),
                               unknown_referred=len(unknown & referred),
                               referral_recall=(len(positives & referred)/len(positives) if positives and not unknown else None))
    return dict(unit='one inspection', inspections=len(ids), budget=budget, known_positive=len(positives),
                unknown_truth=len(unknown), policies=results, inputs=sorted(cases,key=lambda c:c['inspection_id']))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('reports', nargs='+', type=Path, help='Exported FleetLens inspection JSON files')
    cli.add_argument('--budget', required=True, type=int, help='Available first actions. Each review or retake costs one slot.')
    cli.add_argument('--truth', type=Path, help='Independent CSV columns inspection_id,defect_present (yes/no/unknown)')
    args = cli.parse_args()
    truth = {}
    if args.truth:
        with args.truth.open(newline='') as f:
            for row in csv.DictReader(f):
                key, label = row['inspection_id'].strip(), row['defect_present'].strip()
                if key in truth or label not in ('yes','no','unknown'):
                    cli.error('Duplicate inspection or invalid defect_present label in truth CSV')
                truth[key] = label
    raw = [p.read_bytes() for p in args.reports]
    try:
        result = compare([json.loads(data) for data in raw], args.budget, truth)
    except (KeyError, ValueError) as error:
        cli.error(str(error))
    result['report_sha256'] = [hashlib.sha256(data).hexdigest() for data in raw]
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
