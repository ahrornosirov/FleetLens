"""Score the frozen app's visible maintenance alerts on reserved fleet submissions."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from audit_body_damage import intersection_over_union
from reviewer_study import connect, read_truth

COMPONENTS = {
    'tire_damage': 'tires_wheels',
    'body_scratch': 'body_panels',
    'body_dent': 'body_panels',
    'other_body': 'body_panels',
    'lights_reflectors': 'lights_reflectors',
    'mirrors_glass': 'mirrors_glass',
    'air_connections': 'air_connections',
    'electrical': 'electrical',
    'landing_gear': 'landing_gear',
}
COORDINATES = ('x1', 'y1', 'x2', 'y2')
MATCH_IOU = 0.50


def read_rows(path, columns):
    with path.open(newline='', encoding='utf-8-sig') as source:
        reader = csv.DictReader(source)
        if not set(columns).issubset(reader.fieldnames or ()):
            raise ValueError(f'{path.name} requires fields {", ".join(columns)}.')
        return [{key: (row[key] or '').strip() for key in columns} for row in reader]


def valid_box(coords):
    x1, y1, x2, y2 = map(float, coords)
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ValueError('Region coordinates must form a positive box inside the photo.')
    return (x1, y1, x2, y2)


def get_cues(row, fingerprints):
    photo_id, component = row['source_photo_id'], row['component']
    if component not in COMPONENTS.values():
        raise ValueError(f'Assign a component to photo {photo_id} before preparing the snapshot.')
    if component == 'tires_wheels':
        check = json.loads(row['check_json'] or '{}')
        if (check.get('model') != 'tire-condition-pilot' or check.get('threshold') != 0.50
                or check.get('inference_method') is not None
                or check.get('status') not in ('completed', 'insufficient')):
            raise ValueError(f'Photo {photo_id} needs the frozen tire check at 0.50.')
        hashes = check.get('artifact_hashes', {})
        if set(hashes) != {'wheel_checkpoint', 'feature_checkpoint', 'classifier'}:
            raise ValueError(f'Photo {photo_id} needs a fresh tire check with model hashes.')
        cues = [('tire_damage', valid_box(area['box'])) for area in check['tires']
                if area['status'] == 'possible_damage']
    elif component == 'body_panels':
        check = json.loads(row['body_json'] or '{}')
        if (check.get('model') != 'body-damage-12ep-v2' or check.get('threshold') != 0.25
                or check.get('inference_method') is not None
                or check.get('status') != 'completed'):
            raise ValueError(f'Photo {photo_id} needs the frozen body check at 0.25.')
        hashes = {'body_checkpoint': check.get('checkpoint_sha256', '')}
        cues = [(detection['kind'], valid_box(detection['box'])) for detection in check['detections']]
    else:
        return 'manual_only', []
    for name, digest in hashes.items():
        if (not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                or fingerprints.setdefault(name, digest) != digest):
            raise ValueError(f'Invalid or mixed {name} fingerprints in the holdout.')
    return check['status'], cues


def match_events(cues, reference):
    # One cue can cover at most one event in a photo.
    choices = [[event for event, label, region in reference
                if label == cue_label and intersection_over_union(box, region) >= MATCH_IOU]
               for cue_label, box in cues]
    event_to_cue = {}

    def assign(cue, visited):
        for event in choices[cue]:
            if event in visited:
                continue
            visited.add(event)
            if event not in event_to_cue or assign(event_to_cue[event], visited):
                event_to_cue[event] = cue
                return True
        return False

    for cue in range(len(choices)):
        assign(cue, set())
    return set(event_to_cue)


def rate(count, total):
    return {'count': count, 'denominator': total, 'rate': count / total if total else None}


def evaluate(study, manifest, truth_path, evidence_path):
    with connect(study, True) as db:
        if db.execute('SELECT cohort FROM settings').fetchone()[0] != 'holdout':
            raise ValueError('Prepare a new holdout study. Practice photos cannot enter fleet metrics.')
        if 'source_photo_id' not in {row['name'] for row in db.execute('PRAGMA table_info(photos)')}:
            raise ValueError('Prepare the holdout again with the current snapshot schema.')
        cases = dict(db.execute('SELECT inspection_id,truck_id FROM cases'))
        photos = {row['source_photo_id']: row for row in db.execute(
            'SELECT inspection_id,source_photo_id,component,check_json,body_json FROM photos '
            'JOIN cases ON photos.case_id=cases.id ORDER BY photos.id')}

    reservations = read_rows(manifest, ('inspection_id', 'truck_id', 'trailer_id', 'split', 'reservation_reference'))
    trucks = {row['inspection_id']: row['truck_id'] for row in reservations}
    if (not cases or trucks != cases or len(reservations) != len(cases)
            or any(row['split'] != 'holdout' or not row['reservation_reference'] for row in reservations)):
        raise ValueError('Supply one matching holdout reservation per inspection with a fleet reference.')
    labels = read_truth(truth_path)
    if labels.keys() != cases.keys() or all(label == 'unknown' for label in labels.values()):
        raise ValueError('Record an independent technician outcome for each inspection, including unknowns.')

    reference_by_photo = defaultdict(list)
    events = {}
    vehicles = {row['inspection_id']: {row['truck_id'], row['trailer_id']} - {''} for row in reservations}
    positive = {key for key, label in labels.items() if label == 'yes'}
    represented = set()
    fields = ('inspection_id', 'photo_id', 'event_id', 'asset_id', 'label')
    for row in read_rows(evidence_path, (*fields, *COORDINATES)):
        inspection, photo_id, event, asset, label = (row[key] for key in fields)
        photo = photos.get(photo_id)
        if (inspection not in positive or photo is None or photo['inspection_id'] != inspection
                or not event or asset not in vehicles[inspection] or label not in COMPONENTS):
            raise ValueError(f'Invalid evidence linking event {event!r} to photo {photo_id!r}.')
        if events.setdefault(event, (asset, label)) != (asset, label):
            raise ValueError(f'Event {event!r} changes vehicle or label between views.')
        if any(record[0] == event for record in reference_by_photo[photo_id]):
            raise ValueError(f'Event {event!r} occurs twice in photo {photo_id!r}.')
        reference_by_photo[photo_id].append((event, label, valid_box([row[key] for key in COORDINATES])))
        represented.add(inspection)
    if represented != positive:
        raise ValueError('Every confirmed-positive inspection needs its visible repair evidence.')

    fingerprints = {}
    photo_status = Counter()
    alerted = set()
    matched = defaultdict(set)
    unmatched_cues = Counter()
    for photo_id, row in photos.items():
        inspection = row['inspection_id']
        status, cues = get_cues(row, fingerprints)
        photo_status[status] += 1
        if cues:
            alerted.add(inspection)
        if labels[inspection] != 'unknown':
            hits = match_events(cues, reference_by_photo[photo_id])
            matched[inspection].update(hits)
            unmatched_cues[inspection] += len(cues) - len(hits)

    negative = {key for key, label in labels.items() if label == 'no'}
    matched_events = set().union(*matched.values())
    by_label = Counter(label for _, label in events.values())
    hits_by_label = Counter(events[event][1] for event in matched_events)
    return {
        'scope': 'Frozen FleetLens model alerts on submitted holdout photos',
        'operating_point': {'tire_threshold': 0.50, 'body_threshold': 0.25,
                            'match_iou': MATCH_IOU, 'model_artifacts': fingerprints},
        'input_sha256': {key: hashlib.sha256(path.read_bytes()).hexdigest()
                         for key, path in [('manifest', manifest), ('outcomes', truth_path),
                                           ('visible_evidence', evidence_path)]},
        'trucks': len(set(cases.values())),
        'trailers_recorded': len({row['trailer_id'] for row in reservations if row['trailer_id']}),
        'photo_status': dict(photo_status),
        'unknown_inspections': len(cases) - len(positive) - len(negative),
        'visible_maintenance_event_recall': rate(len(matched_events), len(events)),
        'event_recall_by_label': {label: rate(hits_by_label[label], count) for label, count in sorted(by_label.items())},
        'positive_inspections_with_correct_alert': rate(sum(bool(matched[key]) for key in positive), len(positive)),
        'positive_inspections_with_any_alert': rate(len(positive & alerted), len(positive)),
        'negative_inspections_with_false_alert': rate(len(negative & alerted), len(negative)),
        'inspections': [{'inspection_id': key, 'truck_id': cases[key], 'technician_outcome': labels[key],
                         'any_alert': key in alerted, 'matched_events': sorted(matched[key]),
                         'unmatched_cues': unmatched_cues[key] if labels[key] != 'unknown' else None}
                        for key in sorted(cases)],
        'missed_event_ids': sorted(events.keys() - matched_events),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('study', 'manifest', 'truth', 'evidence'):
        parser.add_argument('--' + flag, type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(evaluate(args.study, args.manifest, args.truth, args.evidence), indent=2))
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
