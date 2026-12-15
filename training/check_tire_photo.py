"""Run the experimental wheel and tire screen on one local PTI photo."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from photo_orientation import distinct_boxes, mirror_box, paired_views, remove_group_boxes
from tire_condition_baseline import FEATURES, IMAGE_SIZE, LAYERS

BASE = Path(__file__).resolve().parent
WHEELS = BASE / 'runs/pti-wheel-finetune-v1/weights/best.pt'
CLASSIFIER = BASE / 'runs/tire-condition-pilot/classifier.npz'
PAIRED_CLASSIFIER = BASE / 'runs/tire-paired-v2/classifier.npz'
PILOT_THRESHOLD = .5


def detect_wheels(model, photos):
    return [[(0, box, score)
             for box, score in zip(result.boxes.xyxyn.tolist(), result.boxes.conf.tolist(), strict=True)]
            for result in model.predict(list(photos), imgsz=448, conf=.25, iou=.5,
                                        max_det=20, device='cpu', verbose=False)]


def distinct_wheels(views):
    original, mirrored = views
    merged = original + [(cls, mirror_box(box), score) for cls, box, score in mirrored]
    return distinct_boxes(remove_group_boxes(merged), overlap=.50)[:20]


def extract_tire_regions(path, *, paired=False, closeup=False):
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO

    torch.set_num_threads(4)
    with Image.open(path) as source:
        photo = ImageOps.exif_transpose(source).convert('RGB')
    wheels = YOLO(str(WHEELS))
    if paired:
        views, reversed_order = paired_views(photo)
        photo = views[0]
        detections = distinct_wheels(detect_wheels(wheels, views))
    else:
        detections, = detect_wheels(wheels, (photo,))
    if closeup:
        if detections or not paired:
            raise ValueError('Close-up retry requires a paired check with no wheel detections.')
        detections = [(0, (0., 0., 1., 1.), None)]
    width, height = photo.size
    tires, inputs = [], []
    for _, (left, top, right, bottom), _ in detections:
        box_width, box_height = (right - left) * width, (bottom - top) * height
        x1 = max(0, math.floor(left * width - .08 * box_width))
        y1 = max(0, math.floor(top * height - .08 * box_height))
        x2 = min(width, math.ceil(right * width + .08 * box_width))
        y2 = min(height, math.ceil(bottom * height + .08 * box_height))
        tire = {'box': [x1 / width, y1 / height, x2 / width, y2 / height],
                'status': 'insufficient', 'score': None}
        tires.append(tire)
        if min(box_width, box_height) < 160 or (right - left) * (bottom - top) < .06:
            tire['reason'] = 'Tire area too small. Take a closer photo.'
            continue
        crop = photo.crop((x1, y1, x2, y2))
        gray = ImageOps.grayscale(crop)
        gray.thumbnail((160, 160))
        brightness = float(np.asarray(gray).mean())
        if brightness < 45 or brightness > 235:
            tire['reason'] = 'Tire area is too dark or bright for this check.'
            continue
        inputs.append((len(tires) - 1, ImageOps.pad(crop, (IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR,
                                          color=(114, 114, 114))))
    embedded = []
    if inputs:
        extractor = YOLO(str(FEATURES))
        for start in range(0, len(inputs), 8):
            batch = inputs[start:start + 8]
            crops = [crop for _, crop in batch]
            if paired:
                crops += [ImageOps.mirror(crop) for crop in crops]
            vectors = extractor.embed(crops, embed=list(LAYERS),
                                      imgsz=IMAGE_SIZE, device='cpu', verbose=False)
            if len(vectors) != len(crops):
                raise ValueError('Embedding/image count mismatch.')
            if paired:
                vectors = [(vector + other) / 2
                           for vector, other in zip(vectors[:len(batch)], vectors[len(batch):], strict=True)]
            for (index, _), vector in zip(batch, vectors, strict=True):
                embedded.append((index, vector.float().cpu().numpy()))
    if paired and reversed_order:
        for tire in tires:
            tire['box'] = mirror_box(tire['box'])
    return tires, embedded


def load_classifier(path, feature_digest):
    with np.load(path, allow_pickle=False) as saved:
        if (saved['checkpoint_sha256'].item() != feature_digest
                or tuple(saved['embedding_layers']) != LAYERS
                or saved['image_size'].item() != IMAGE_SIZE):
            raise ValueError('The tire classifier does not match the feature extractor.')
        return tuple(saved[key] for key in ('mean', 'scale', 'coef', 'intercept'))


def classify_regions(regions, embedded, weights, model_name):
    tires = [dict(region) for region in regions]
    mean, scale, coef, bias = weights
    for index, vector in embedded:
        logit = float(((vector - mean) / scale) @ coef + bias)
        if not math.isfinite(logit):
            raise ValueError('Invalid model score.')
        score = 1 / (1 + math.exp(-max(-60, min(60, logit))))
        tires[index].update(score=round(score, 6),
                            status='possible_damage' if score >= PILOT_THRESHOLD else 'review_required')
    return {'status': 'completed' if embedded else 'insufficient',
            'model': model_name, 'threshold': PILOT_THRESHOLD, 'tires': tires}


def score_photo(path, *, paired=False, tire_v2=False, closeup=False):
    if closeup and not tire_v2:
        raise ValueError('Close-up retry is only available in tire v2.')
    paired = paired or tire_v2
    classifier = PAIRED_CLASSIFIER if tire_v2 else CLASSIFIER
    feature_hash = hashlib.sha256(FEATURES.read_bytes()).hexdigest()
    weights = load_classifier(classifier, feature_hash)
    regions, embedded = extract_tire_regions(path, paired=paired, closeup=closeup)
    model = 'tire-paired-v2' if tire_v2 else 'tire-condition-pilot'
    result = classify_regions(regions, embedded, weights, model)
    if paired:
        result['inference_method'] = 'paired_views_v2' if tire_v2 else 'paired_views_v1'
    if closeup:
        result['region_source'] = 'reviewer_confirmed_closeup'
        result['detected_wheels'] = 0
    result['artifact_hashes'] = {
        'wheel_checkpoint': hashlib.sha256(WHEELS.read_bytes()).hexdigest(),
        'feature_checkpoint': feature_hash,
        'classifier': hashlib.sha256(classifier.read_bytes()).hexdigest(),
    }
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photo', type=Path)
    parser.add_argument('--paired-views', action='store_true', help='Evaluate the paired-view candidate.')
    parser.add_argument('--tire-v2', action='store_true', help='Use the retrained paired tire classifier.')
    parser.add_argument('--tire-closeup', action='store_true', help='Confirm a single tire fills a photo with no wheel detected.')
    args = parser.parse_args()
    result = score_photo(args.photo, paired=args.paired_views, tire_v2=args.tire_v2, closeup=args.tire_closeup)
    print(json.dumps(result, allow_nan=False))
