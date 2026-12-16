"""Measure fixed-threshold boxes on the public test and alert volume on fleet photos."""
import argparse
from collections import Counter
import csv
from itertools import islice
import json
import os
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / 'data/logistics-damage-v2/body-v1'
FLEET = ROOT / 'data/pti_nov23'
CLASSES = ('body_scratch', 'body_dent')
CONFIDENCE = 0.25
MATCH_IOU = 0.5
SMALL_AREA = 0.01


def intersection_over_union(a, b):
    width = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    return intersection / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - intersection)


def read_reference(image, split='test'):
    label = PUBLIC / 'labels' / split / (image.stem + '.txt')
    boxes = []
    for row in label.read_text().splitlines():
        cls, x, y, w, h = row.split()
        x, y, w, h = map(float, (x, y, w, h))
        boxes.append((int(cls), [x-w/2, y-h/2, x+w/2, y+h/2]))
    return boxes


def size_group(box):
    area = (box[2] - box[0]) * (box[3] - box[1])
    return 'under_1pct' if area < SMALL_AREA else 'at_least_1pct'


def assign(predictions, references):
    unmatched = list(references)
    counts = [Counter(tp=0, fp=0, fn=0) for _ in CLASSES]
    sizes = {name: {band: Counter(tp=0, fn=0) for band in ('under_1pct', 'at_least_1pct')}
             for name in CLASSES}
    for cls, box, _ in sorted(predictions, key=lambda row: -row[2]):
        candidates = [(intersection_over_union(box, ref), i)
                      for i, (category, ref) in enumerate(unmatched) if category == cls]
        overlap, index = max(candidates, default=(0, -1))
        if overlap >= MATCH_IOU:
            _, ref = unmatched.pop(index)
            counts[cls]['tp'] += 1
            sizes[CLASSES[cls]][size_group(ref)]['tp'] += 1
        else:
            counts[cls]['fp'] += 1
    for cls, ref in unmatched:
        counts[cls]['fn'] += 1
        sizes[CLASSES[cls]][size_group(ref)]['fn'] += 1
    return {name: dict(count) for name, count in zip(CLASSES, counts, strict=True)}, sizes


def infer(model, paths):
    source = iter(paths)
    result = {}
    while batch := list(islice(source, 12)):
        photos = []
        for path in batch:
            with Image.open(path) as image:
                photos.append(ImageOps.exif_transpose(image).convert('RGB'))
        predictions = model.predict(photos, imgsz=512, conf=CONFIDENCE, device='cpu', verbose=False)
        for path, output in zip(batch, predictions, strict=True):
            result[path] = [(int(cls), box, float(score))
                            for cls, box, score in zip(output.boxes.cls.tolist(), output.boxes.xyxyn.tolist(),
                                                       output.boxes.conf.tolist(), strict=True)]
    return result


def audit(checkpoint, model, public, fleet):
    tally = {name: Counter(tp=0, fp=0, fn=0) for name in CLASSES}
    sizes = {name: {band: Counter(tp=0, fn=0) for band in ('under_1pct', 'at_least_1pct')}
             for name in CLASSES}
    for file, predictions in infer(model, public).items():
        counts, size_counts = assign(predictions, read_reference(file))
        for name, count in counts.items():
            tally[name].update(count)
            for band, hits in size_counts[name].items():
                sizes[name][band].update(hits)
    fleet_predictions = infer(model, fleet)
    return dict(checkpoint=str(checkpoint), confidence=CONFIDENCE, iou_match=MATCH_IOU,
                public_test=dict(photos=len(public), counts=tally, reference_box_sizes=sizes),
                fleet_development=dict(
                    photos=len(fleet), photos_with_alert=sum(bool(boxes) for boxes in fleet_predictions.values()),
                    boxes_by_class={name: sum(cls == i for boxes in fleet_predictions.values() for cls, _, _ in boxes)
                                    for i, name in enumerate(CLASSES)},
                    per_photo={file.name: [{'class': CLASSES[cls], 'box': box, 'score': score}
                                           for cls, box, score in boxes]
                               for file, boxes in fleet_predictions.items()},
                    scope='Unreviewed exterior overview candidates. Counts describe alert volume only.'))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('checkpoint', type=Path)
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    if not args.checkpoint.is_file() or args.output.exists():
        cli.error('Supply an existing checkpoint and an unused output path.')
    os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    with (FLEET/'review.csv').open(newline='', encoding='utf-8-sig') as source:
        fleet = [FLEET/row['image'] for row in csv.DictReader(source)
                 if row['candidate_primary_view'] == 'exterior_overview']
    model = YOLO(str(args.checkpoint))
    if tuple(model.names.values()) != CLASSES:
        cli.error('The checkpoint must use the expected scratch and dent classes in order.')
    public = sorted((PUBLIC/'images/test').iterdir())
    result = audit(args.checkpoint.resolve(), model, public, fleet)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({**result, 'fleet_development':{k:v for k,v in result['fleet_development'].items()
                                                     if k!='per_photo'}}, indent=2))
