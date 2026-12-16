"""Turn PTI label-desk labels into a YOLO detection dataset for retraining the damage detector.

    python3 training/export_pti_yolo.py     # -> data/pti_nov23/yolo_v1/{images,labels}/{train,val}, data.yaml

Photos labeled "No visible issue" become negatives (empty label files); "Can't tell" photos are left out.
Images are symlinked, not copied, to save disk space. The split is a fixed hash of the file name.
"""
import argparse
import hashlib
from pathlib import Path
import shutil

from evaluate_pti_labels import ROOT, load_labels

CLASSES = ['tire_tread_wear', 'tire_cracking', 'tire_cut_chunk', 'tire_bulge', 'tire_flat_low', 'wheel_damage',
           'body_scratch', 'body_dent', 'body_hole_tear', 'rust', 'light_broken', 'leak', 'loose_part', 'other']


def split(photo, val_share=0.2):
    return 'val' if int(hashlib.sha256(photo.encode()).hexdigest(), 16) % 100 < val_share * 100 else 'train'


def yolo_line(defect):
    x1, y1, x2, y2 = defect['box']
    return f"{CLASSES.index(defect['type'])} {(x1 + x2) / 2:.6f} {(y1 + y2) / 2:.6f} {x2 - x1:.6f} {y2 - y1:.6f}"


def export(data, out):
    labels = load_labels(data / 'pti_labels_v1.sqlite3')
    if out.exists():
        shutil.rmtree(out)
    counts = {'train': 0, 'val': 0, 'negatives': 0, 'skipped_unassessable': 0, 'boxes': 0}
    for photo, label in sorted(labels.items()):
        if label['condition'] == 'unassessable':
            counts['skipped_unassessable'] += 1
            continue
        part = split(photo)
        for sub in ('images', 'labels'):
            (out / sub / part).mkdir(parents=True, exist_ok=True)
        (out / 'images' / part / photo).symlink_to((data / 'images' / photo).resolve())
        lines = [yolo_line(d) for d in label['defects']]
        (out / 'labels' / part / (Path(photo).stem + '.txt')).write_text('\n'.join(lines) + ('\n' if lines else ''))
        counts[part] += 1
        counts['boxes'] += len(lines)
        counts['negatives'] += not lines
    (out / 'data.yaml').write_text(f"path: {out.resolve()}\ntrain: images/train\nval: images/val\nnames:\n"
                                   + ''.join(f"  {i}: {c}\n" for i, c in enumerate(CLASSES)))
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, default=ROOT / 'data/pti_nov23')
    args = parser.parse_args()
    print(export(args.data, args.data / 'yolo_v1'))
