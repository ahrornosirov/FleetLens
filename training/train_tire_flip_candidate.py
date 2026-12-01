"""Train an experimental tire classifier with mirrored training photos, then audit it."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import ImageOps

from evaluate_tire_cutoffs import DATA, FEATURES, OUTPUT, PILOT, summarize
from tire_condition_baseline import BASE, features, pixels


def main():
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    model = YOLO(str(FEATURES))
    pilot = json.loads((PILOT / 'public_results.json').read_text())
    train = [r for r in pilot['public_images'] if r['split'] == 'train']
    paths = [DATA / r['path'] for r in train]
    with TemporaryDirectory() as tmp:
        mirrors = []
        for index, source in enumerate(paths):
            path = Path(tmp) / f'{index}.png'
            ImageOps.mirror(pixels(source)).save(path)
            mirrors.append(path)
        vectors = features(model, paths + mirrors)
    audit = json.loads((OUTPUT / 'results.json').read_text())['images']
    audit_vectors = features(model, [DATA / row['path'] for row in audit])
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler().fit(vectors)
    labels = [int(row['label'] == 'defective') for row in train] * 2
    head = LogisticRegression(C=.1, class_weight='balanced', max_iter=1000, random_state=42)
    head.fit(scaler.transform(vectors), labels)
    scores = head.predict_proba(scaler.transform(audit_vectors))[:, 1]
    for row, score in zip(audit, scores, strict=True):
        row['score'] = float(score)
    result = dict(threshold=.5, original_training_images=len(train), fitting_views=len(vectors),
                  counts=summarize(audit, .5), images=audit)
    (OUTPUT / 'mirrored_candidate.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result['counts']))


if __name__ == '__main__':
    main()
