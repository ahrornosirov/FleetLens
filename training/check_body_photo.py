"""Run the scratch and dent research checkpoint locally on one image."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from PIL import Image, ImageOps

from audit_body_damage import intersection_over_union
from photo_orientation import distinct_boxes, mirror_box, paired_views

ROOT = Path(__file__).resolve().parent
WEIGHTS = ROOT / 'runs/body-damage-12ep-v2/weights/best.pt'
CUTOFF = .25
CLASSES = ('body_scratch', 'body_dent')


def detect_damage(model, photos):
    return [[(int(cls), box, float(score))
             for cls, box, score in zip(result.boxes.cls.tolist(), result.boxes.xyxyn.tolist(),
                                       result.boxes.conf.tolist(), strict=True)]
            for result in model.predict(list(photos), imgsz=512, device='cpu', conf=CUTOFF,
                                        max_det=20, verbose=False)]


def paired_damage(views, size):
    first, second = views
    reflected = [(cls, mirror_box(box), score) for cls, box, score in second]
    width, height = size
    kept = []
    for direct, other in ((first, reflected), (reflected, first)):
        for cls, box, score in direct:
            box_height = box[3] - box[1]
            # Long, narrow vertical scratches can follow a trailer's panel seam.
            seam_shape = cls == 0 and box_height >= .12 and box_height * height >= 4 * (box[2] - box[0]) * width
            if not seam_shape or any(cls == kind and intersection_over_union(box, region) >= .5
                                     for kind, region, _ in other):
                kept.append((cls, box, score))
    return distinct_boxes(kept, overlap=.50)[:20]


def analyze(photo, *, paired=False):
    os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO

    torch.set_num_threads(4)
    model = YOLO(str(WEIGHTS))
    if tuple(model.names.values()) != CLASSES:
        raise ValueError('The checkpoint labels do not match the body screening classes.')
    with Image.open(photo) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
    if paired:
        views, reversed_order = paired_views(image)
        raw = paired_damage(detect_damage(model, views), image.size)
        if reversed_order:
            raw = [(cls, mirror_box(box), score) for cls, box, score in raw]
    else:
        raw, = detect_damage(model, (image,))
    result = dict(model='body-damage-12ep-v2', checkpoint_sha256=hashlib.sha256(WEIGHTS.read_bytes()).hexdigest(),
                  threshold=CUTOFF, status='completed',
                  detections=[dict(kind=model.names[cls], box=box, confidence=score) for cls, box, score in raw])
    if paired:
        result['inference_method'] = 'paired_views_v1'
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photo', type=Path)
    parser.add_argument('--paired-views', action='store_true', help='Evaluate the paired-view candidate.')
    args = parser.parse_args()
    print(json.dumps(analyze(args.photo, paired=args.paired_views), allow_nan=False))
