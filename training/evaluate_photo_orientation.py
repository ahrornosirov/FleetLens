"""Compare paired-view screening with frozen FleetLens checkpoints on local evidence."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import ImageOps

from audit_body_damage import PUBLIC, assign, read_reference
from check_body_photo import WEIGHTS, analyze, detect_damage, paired_damage
from check_tire_photo import CLASSIFIER, WHEELS, detect_wheels, distinct_wheels, load_classifier, score_photo
from photo_orientation import mirror_box
from tire_condition_baseline import BASE, DATA, FEATURES, features, pixels
from train_public_yolo import match


def compare_body(model):
    totals = {}
    paths = sorted((PUBLIC / 'images/test').iterdir())
    for path in paths:
        photo = pixels(path)
        direct, reflected = detect_damage(model, (photo, ImageOps.mirror(photo)))
        candidate = paired_damage((direct, reflected), photo.size)
        for method, boxes in (('single', direct), ('paired', candidate)):
            counts, _ = assign(boxes, read_reference(path))
            by_label = totals.setdefault(method, {})
            for label, tally in counts.items():
                by_label.setdefault(label, Counter()).update(tally)
    return {'photos': len(paths), 'counts': totals}


def compare_wheels(model):
    fleet = BASE / 'data/pti_nov23'
    records = json.loads((fleet / 'wheel_round2/annotations.json').read_text())
    totals = {'single': Counter(), 'paired': Counter()}
    reserved = [row for row in records if row['split'] == 'holdout']
    for record in reserved:
        photo = pixels(fleet / 'images' / (record['id'] + '.png'))
        direct, reflected = detect_wheels(model, (photo, ImageOps.mirror(photo)))
        for method, boxes in (('single', direct), ('paired', distinct_wheels((direct, reflected)))):
            predictions = [(score, np.asarray(box)) for _, box, score in boxes]
            counts = match(predictions, record['boxes'])
            totals[method].update(dict(zip(('matched', 'unmatched', 'missed'), counts, strict=True)))
    return {'photos': len(reserved), 'counts': totals}


def compare_tire_conditions(model):
    source_run = BASE / 'runs/tire-sources-v1'
    with (source_run / 'partition_and_scores.csv').open(newline='') as source:
        names = {row['name'] for row in csv.DictReader(source)
                 if row['source'] == 'commercial' and row['split'] == 'test'}
    commercial = json.loads((DATA / 'expansion-v1.json').read_text())
    audit = json.loads((BASE / 'runs/tire-cutoff-audit/results.json').read_text())['images']
    panels = {'commercial': [row for row in commercial if row['source'] in names], 'earlier_audit': audit}
    mean, scale, coef, intercept = load_classifier(CLASSIFIER, hashlib.sha256(FEATURES.read_bytes()).hexdigest())
    summaries = {}
    with TemporaryDirectory() as temporary:
        for name, rows in panels.items():
            paths = [DATA / row['path'] for row in rows]
            reflections = [Path(temporary) / f'{index}.png' for index in range(len(paths))]
            for original, flipped in zip(paths, reflections, strict=True):
                ImageOps.mirror(pixels(original)).save(flipped)
            direct, reflected = np.split(features(model, paths + reflections), 2)
            truth = np.array([row['label'] == 'defective' for row in rows])
            counts = {}
            for mode, vectors in (('single', direct), ('paired', (direct + reflected) / 2)):
                alert = ((vectors - mean) / scale) @ coef + intercept >= 0
                counts[mode] = {'matched_defects': int((alert & truth).sum()),
                                'missed_defects': int((~alert & truth).sum()),
                                'good_photos_alerted': int((alert & ~truth).sum())}
            summaries[name] = {'photos': len(rows), 'defective': int(truth.sum()), 'counts': counts}
    return summaries


def alerts(result):
    if 'tires' in result:
        return sum(region['status'] == 'possible_damage' for region in result['tires'])
    return len(result['detections'])


def compare_submissions():
    fleet = BASE / 'data/fleet-collection'
    cases = {}
    with TemporaryDirectory() as temporary:
        mirrored = Path(temporary) / 'mirrored.png'
        for batch, folder in enumerate(sorted(fleet.glob('attachment-batch-*')), 1):
            for row in json.loads((folder / 'predictions.json').read_text())['photos']:
                route = row['model_route']
                if not route:
                    continue
                path = folder / 'instance/uploads' / (row['app_photo_id'] + '.jpg')
                ImageOps.mirror(pixels(path)).save(mirrored)
                run = score_photo if route == 'tire' else analyze
                results = {}
                for mode, paired in (('single', False), ('paired', True)):
                    original, flipped = run(path, paired=paired), run(mirrored, paired=paired)
                    key = 'tires' if route == 'tire' else 'detections'
                    # Check equivariance of the score and box, not just the alert decision.
                    flipped_boxes = [{**item, 'box': mirror_box(item['box'])} for item in flipped[key]]
                    if paired:
                        assert len(original[key]) == len(flipped_boxes)
                        for item, aligned in zip(original[key], flipped_boxes, strict=True):
                            assert {k: v for k, v in item.items() if k != 'box'} == {
                                k: v for k, v in aligned.items() if k != 'box'}
                            assert np.allclose(item['box'], aligned['box'], rtol=0, atol=1e-9)
                    results[mode] = {'original': original, 'mirrored': flipped,
                                     'alerts': [alerts(original), alerts(flipped)]}
                cases[f"B{batch}-P{row['photo_number']:02d}"] = {'route': route, **results}
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('panel', choices=['body', 'wheels', 'tire-conditions', 'submissions'])
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output path.')
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO

    torch.set_num_threads(4)
    if args.panel == 'body':
        result = compare_body(YOLO(str(WEIGHTS)))
    elif args.panel == 'wheels':
        result = compare_wheels(YOLO(str(WHEELS)))
    elif args.panel == 'tire-conditions':
        result = compare_tire_conditions(YOLO(str(FEATURES)))
    else:
        result = compare_submissions()
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    if args.panel == 'submissions':
        result = {key: {mode: row[mode]['alerts'] for mode in ('single', 'paired')}
                  for key, row in result.items()}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
