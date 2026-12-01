"""Run the experimental wheel and tire screen on one local PTI photo."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from tire_condition_baseline import FEATURES, IMAGE_SIZE, LAYERS

BASE = Path(__file__).resolve().parent
WHEELS = BASE / 'runs/pti-wheel-finetune-v1/weights/best.pt'
CLASSIFIER = BASE / 'runs/tire-condition-pilot/classifier.npz'
PILOT_THRESHOLD = .5


def extract_tire_regions(path):
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO

    torch.set_num_threads(4)
    with Image.open(path) as source:
        photo = ImageOps.exif_transpose(source).convert('RGB')
    width, height = photo.size
    prediction = YOLO(str(WHEELS)).predict(photo, imgsz=448, conf=.25, iou=.5,
                                          max_det=20, device='cpu', verbose=False)[0]
    tires, inputs = [], []
    for left, top, right, bottom in prediction.boxes.xyxyn.tolist():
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
            vectors = extractor.embed([crop for _, crop in batch], embed=list(LAYERS),
                                      imgsz=IMAGE_SIZE, device='cpu', verbose=False)
            if len(vectors) != len(batch):
                raise ValueError('Embedding/image count mismatch.')
            for (index, _), vector in zip(batch, vectors):
                embedded.append((index, vector.float().cpu().numpy()))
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


def score_photo(path):
    weights = load_classifier(CLASSIFIER, hashlib.sha256(FEATURES.read_bytes()).hexdigest())
    regions, embedded = extract_tire_regions(path)
    return classify_regions(regions, embedded, weights, 'tire-condition-pilot')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photo', type=Path)
    result = score_photo(parser.parse_args().photo)
    print(json.dumps(result, allow_nan=False))
