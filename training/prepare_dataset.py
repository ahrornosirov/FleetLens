"""Validate a reviewer-approved manifest, reject split leakage, prepare YOLO data.

No photos are downloaded or labels inferred. Splits must be assigned by truck.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
import warnings

from PIL import Image

SPLITS = ('train', 'val', 'test')
REQUIRED = {'image', 'label', 'truck_id', 'part_ids', 'damage_event_ids', 'split', 'label_status'}


def read_boxes(path, count):
    lines = path.read_text(encoding='utf-8').splitlines()
    boxes = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        items = line.split()
        if len(items) != 5:
            raise ValueError(f'{path}:{n}: expected class x_center y_center width height.')
        try:
            cls = int(items[0])
            x, y, w, h = map(float, items[1:])
        except ValueError as exc:
            raise ValueError(f'{path}:{n}: invalid numeric label.') from exc
        if not 0 <= cls < count or not all(math.isfinite(v) for v in (x, y, w, h)):
            raise ValueError(f'{path}:{n}: invalid class or non-finite coordinates.')
        if not (w > 0 and h > 0 and x-w/2 >= -1e-6 and x+w/2 <= 1+1e-6 and y-h/2 >= -1e-6 and y+h/2 <= 1+1e-6):
            raise ValueError(f'{path}:{n}: box is outside normalized image bounds.')
        boxes.append(cls)
    return boxes


def validate(manifest, classes):
    manifest = Path(manifest).resolve()
    errors, rows = [], []
    groups, paths, hashes = {}, set(), {}
    counts = {s: {'images': 0, 'negative_images': 0, 'objects': Counter(), 'trucks': set(), 'events': set()} for s in SPLITS}
    with manifest.open(newline='', encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream)
        if not REQUIRED.issubset(set(reader.fieldnames or [])):
            raise ValueError('Manifest headers must include: ' + ','.join(sorted(REQUIRED)))
        records = list(reader)
    if not records:
        raise ValueError('No real labeled images in the manifest. Collect and annotate photos first.')
    for n, record in enumerate(records, 2):
        row = {k: (record.get(k) or '').strip() for k in REQUIRED}
        try:
            if row['split'] not in SPLITS or not row['truck_id'] or row['label_status'] != 'confirmed':
                raise ValueError('Need truck_id, train/val/test split and label_status=confirmed.')
            image_path = (manifest.parent / row['image']).resolve()
            label_path = (manifest.parent / row['label']).resolve()
            if not row['image'] or not row['label'] or not image_path.is_file() or not label_path.is_file():
                raise ValueError('Both image and explicit reviewed label file must exist; normal photos use an empty label file.')
            if image_path in paths:
                raise ValueError('Same image path occurs more than once.')
            paths.add(image_path)
            if image_path.suffix.lower() not in {'.jpg', '.jpeg', '.png'}:
                raise ValueError('Use JPEG or PNG research images.')
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(image_path) as image:
                    if image.getexif().get(274, 1) != 1:
                        raise ValueError('Normalize EXIF orientation BEFORE drawing labels; do not rotate labeled images.')
                    image.load()
                    rgb = image.convert('RGB')
                    digest = hashlib.sha256(str(rgb.size).encode() + rgb.tobytes()).hexdigest()
            if digest in hashes:
                raise ValueError(f'Duplicate decoded image; first seen in manifest row {hashes[digest]}.')
            hashes[digest] = n
            boxes = read_boxes(label_path, len(classes))
            keys = [('truck', row['truck_id'])]
            keys += [('part', v.strip()) for v in row['part_ids'].split('|') if v.strip()]
            keys += [('event', v.strip()) for v in row['damage_event_ids'].split('|') if v.strip()]
            for key in keys:
                if key in groups and groups[key] != row['split']:
                    raise ValueError(f'Split leakage for {key[0]} {key[1]}; keep all related photos in one split.')
                groups[key] = row['split']
            split = counts[row['split']]
            split['images'] += 1
            split['negative_images'] += not boxes
            split['objects'].update(classes[c] for c in boxes)
            split['trucks'].add(row['truck_id'])
            split['events'].update(v.strip() for v in row['damage_event_ids'].split('|') if v.strip())
            row.update(image_path=image_path, label_path=label_path, digest=digest)
            rows.append(row)
        except (ValueError, OSError, Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
            errors.append(f'Manifest row {n}: {exc}')
    for split, stats in counts.items():
        if not stats['images']:
            errors.append(f'{split} has no images. Supply disjoint trucks for all three splits.')
        for cls in classes:
            if not stats['objects'][cls]:
                errors.append(f'{split} has no labeled objects for class {cls}. Reduce unsupported classes or collect more data.')
    if errors:
        raise ValueError('\n'.join(errors))
    summary = {s: {**v, 'objects': dict(v['objects']), 'trucks': len(v['trucks']), 'events': len(v['events'])} for s, v in counts.items()}
    return rows, summary


def prepare(manifest, class_file, output=None):
    classes = json.loads(Path(class_file).read_text())
    if not isinstance(classes, list) or not classes or any(not isinstance(c, str) or not c.strip() for c in classes) or len(set(classes)) != len(classes):
        raise ValueError('Classes must be a nonempty JSON list of unique nonempty names.')
    rows, summary = validate(manifest, classes)
    print(json.dumps(summary, indent=2))
    print('Passing validation is a format/leakage check, not evidence that sample size or labels are adequate.')
    if output is None:
        return summary
    output = Path(output).resolve()
    if output.exists():
        raise ValueError('Output exists. Choose a new versioned directory to preserve the previous dataset.')
    output.mkdir(parents=True)
    for split in SPLITS:
        (output / 'images' / split).mkdir(parents=True)
        (output / 'labels' / split).mkdir(parents=True)
    for row in rows:
        stem = row['digest']
        shutil.copy2(row['image_path'], output / 'images' / row['split'] / (stem + row['image_path'].suffix.lower()))
        shutil.copy2(row['label_path'], output / 'labels' / row['split'] / (stem + '.txt'))
    config = '\n'.join(['path: ' + json.dumps(output.as_posix()), 'train: images/train', 'val: images/val', 'test: images/test', 'names: ' + json.dumps(classes)]) + '\n'
    (output / 'dataset.yaml').write_text(config, encoding='utf-8')
    shutil.copy2(manifest, output / 'source_manifest.csv')
    audit = {'classes': classes, 'counts': summary, 'source_manifest_sha256': hashlib.sha256(Path(manifest).read_bytes()).hexdigest(),
             'images': [{'digest': r['digest'], 'truck_id': r['truck_id'], 'split': r['split'], 'part_ids': r['part_ids'], 'damage_event_ids': r['damage_event_ids']} for r in rows]}
    (output / 'audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    print('Prepared:', output / 'dataset.yaml')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--classes', required=True)
    parser.add_argument('--output', help='Omit to validate only.')
    args = parser.parse_args()
    try:
        prepare(args.manifest, args.classes, args.output)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))


if __name__ == '__main__':
    main()
