"""Trace unmatched body and wheel boxes using the orientation benchmark's greedy matching."""
from collections import Counter
import json
import os
from pathlib import Path

from PIL import ImageOps
from audit_body_damage import CLASSES, PUBLIC, FLEET, intersection_over_union, read_reference, size_group
from check_body_photo import WEIGHTS, detect_damage, paired_damage
from check_tire_photo import WHEELS, detect_wheels, distinct_wheels
from tire_condition_baseline import BASE, pixels


def trace(image, mode, predictions, refs, classes):
    missing = list(refs)
    errors = []
    def record(cls, box, kind, other, score=None):
        best = max((intersection_over_union(box,b) for c,b in other if c == cls), default=0.)
        different = max((intersection_over_union(box,b) for c,b in other if c != cls), default=0.)
        reason = ('competing_box' if best >= .5 else 'other_class' if different >= .5 else
                  'partial_overlap' if best >= .1 else 'little_or_no_overlap')
        errors.append(dict(image=image, mode=mode, label=classes[cls], kind=kind, box=box, score=score,
                           area=size_group(box), reason=reason, best_same_iou=best, best_other_iou=different))
    for cls, box, score in sorted(predictions, key=lambda item: -item[2]):
        overlap, index = max(((intersection_over_union(box, b), i) for i,(c,b) in enumerate(missing)
                              if cls == c), default=(0., -1))
        if overlap >= .5:
            missing.pop(index)
        else:
            record(cls, box, 'unmatched', refs, score)
    for cls, box in missing:
        record(cls, box, 'miss', [(c,b) for c,b,_ in predictions])
    return errors


def main():
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    output = BASE/'runs/tire-paired-v2/detection-errors.json'
    if output.exists():
        raise FileExistsError(output)
    errors = []
    model = YOLO(str(WHEELS))
    for row in json.loads((FLEET/'wheel_round2/annotations.json').read_text()):
        if row['split'] != 'holdout':
            continue
        photo = pixels(FLEET/'images'/f"{row['id']}.png")
        views = detect_wheels(model, (photo, ImageOps.mirror(photo)))
        for name, preds in [('single', views[0]), ('paired', distinct_wheels(views))]:
            errors.extend(trace(row['id'], name, preds, [(0,b) for b in row['boxes']], ('wheel',)))
    model = YOLO(str(WEIGHTS))
    for path in sorted((PUBLIC/'images/test').iterdir()):
        photo = pixels(path)
        views = detect_damage(model, (photo, ImageOps.mirror(photo)))
        for name, preds in [('single', views[0]), ('paired', paired_damage(views, photo.size))]:
            errors.extend(trace(path.name, name, preds, read_reference(path), CLASSES))
    counts = Counter((e['mode'],e['label'],e['kind']) for e in errors)
    print(counts)
    for target in ('wheels','body'):
        prior = json.loads((BASE/f'runs/orientation-{target}-v1.json').read_text())['counts']
        for mode, metrics in prior.items():
            expected = {'wheel':dict(fn=metrics['missed'],fp=metrics['unmatched'])} if target=='wheels' else metrics
            for label, tally in expected.items():
                if (counts[mode,label,'miss'],counts[mode,label,'unmatched']) != (tally['fn'],tally['fp']):
                    raise ValueError(f'Benchmark changed for {mode} {label}')
    output.write_text(json.dumps(errors, indent=2)+'\n')


if __name__ == '__main__':
    main()
