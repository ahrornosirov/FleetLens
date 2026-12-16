"""Run the FleetLens pipeline on the November PTI photos to pre-fill the label desk.

Suggestions are stored separately from labels; a reviewer confirms or corrects every photo.
Run with the FleetLens app environment:  truck-pti/.venv/bin/python training/prefill_pti_labels.py
"""
import argparse
import json
from pathlib import Path
import sys

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'truck-pti'))
from pti import COMPONENTS, automatic, quality_checks, vision  # noqa: E402

CONFIG = dict(PAIRED_VIEWS=True, TIRE_V2=True, SCRATCH_V2=True)


def suggest(path, vision_port):
    with Image.open(path) as source:
        quality = quality_checks(ImageOps.exif_transpose(source).convert('RGB'))
    try:
        component, state, result = automatic.analyze(path, quality, CONFIG, COMPONENTS)
    except Exception as exc:  # keep going; the reviewer labels from scratch
        component, state, result = '', 'unavailable', {'error': type(exc).__name__}
    boxes = []
    if result and component == 'tires_wheels':
        boxes = [dict(box=t['box'], kind='tire_possible_damage', score=t['score'])
                 for t in result.get('tires', []) if t.get('status') == 'possible_damage']
    elif result and component == 'body_panels':
        boxes = [dict(box=d['box'], kind=d['kind'], score=d['confidence']) for d in result.get('detections', [])]
    observation = None
    if vision_port:
        try:
            observation = vision.analyze(path, vision_port)
        except Exception as exc:
            observation = {'error': type(exc).__name__}
    return dict(component=component, state=state, boxes=boxes, quality=quality, vision=observation)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, default=ROOT / 'data/pti_nov23')
    parser.add_argument('--vision-port', type=int, default=11435)
    args = parser.parse_args()
    out = args.data / 'model_suggestions.json'
    done = json.loads(out.read_text()) if out.exists() else {}
    photos = sorted(p.name for p in (args.data / 'images').glob('*.png'))
    for i, name in enumerate(photos, 1):
        if name in done:
            continue
        done[name] = suggest(args.data / 'images' / name, args.vision_port)
        out.write_text(json.dumps(done, indent=1))  # save after each photo so a restart resumes
        print(f'{i}/{len(photos)} {name} {done[name]["component"] or "-"} boxes={len(done[name]["boxes"])}', flush=True)


if __name__ == '__main__':
    main()
