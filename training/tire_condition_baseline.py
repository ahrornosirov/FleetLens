"""Train a public tire-photo classifier and export local research scores."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data/tire-condition-public'
FEATURES = BASE / 'data/public-wheels/yolo11n.pt'
LAYERS = (6, 8, 10)
IMAGE_SIZE = 384
CLASSES = {'good': 0, 'defective': 1}


def pixels(path):
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert('RGB')


def thumbnail_hash(image):
    small = np.asarray(image.convert('L').resize((9, 8), Image.Resampling.BILINEAR))
    return int.from_bytes(np.packbits(small[:, :-1] > small[:, 1:]).tobytes(), 'big')


def clean_sample(rows):
    fingerprints = []
    for row in rows:
        image = pixels(DATA / row['path'])
        digest = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()
        fingerprints.append((digest, thumbnail_hash(image)))
    # Give held-out images priority. Remove the training copy when a duplicate spans splits.
    priority = {'test': 0, 'val': 1, 'train': 2}
    kept = []
    removed = []
    for index in sorted(range(len(rows)), key=lambda i: priority[rows[i]['split']]):
        digest, visual = fingerprints[index]
        for prior in kept:
            prior_digest, prior_visual = fingerprints[prior]
            difference = (visual ^ prior_visual).bit_count()
            if prior_digest == digest or difference <= 3:
                removed.append({'source': rows[index]['source'], 'similar_to': rows[prior]['source'],
                                'split': rows[index]['split'], 'kept_split': rows[prior]['split'],
                                'hash_distance': difference})
                break
        else:
            kept.append(index)
    return [rows[index] for index in kept], removed


def features(model, paths):
    values = []
    for start in range(0, len(paths), 8):
        batch = [ImageOps.pad(pixels(path), (IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR,
                              color=(114, 114, 114)) for path in paths[start:start+8]]
        embeddings = model.embed(batch, embed=list(LAYERS), imgsz=IMAGE_SIZE, device='cpu', verbose=False)
        if len(embeddings) != len(batch):
            raise ValueError('Embedding/image count mismatch')
        values.extend(embedding.float().cpu().numpy() for embedding in embeddings)
    return np.asarray(values)


def metrics(labels, probabilities):
    from sklearn.metrics import average_precision_score, confusion_matrix, roc_auc_score

    tn, fp, fn, tp = confusion_matrix(labels, probabilities >= .5, labels=[0, 1]).ravel()
    return dict(images=len(labels), defective=int(tp+fn), good=int(tn+fp), tp=int(tp), fp=int(fp),
                fn=int(fn), tn=int(tn), recall=float(tp / (tp+fn)),
                precision=float(tp / max(1,tp+fp)), specificity=float(tn / (tn+fp)),
                average_precision=float(average_precision_score(labels, probabilities)),
                auroc=float(roc_auc_score(labels, probabilities)))


def write_examples(output, rows):
    test_rows = [row for row in rows if row['split']=='test']
    sheet = Image.new('RGB', (960, 200*((len(test_rows)+5)//6)), '#eef2f2')
    for idx, row in enumerate(test_rows):
        im = pixels(DATA/row['path'])
        im.thumbnail((154,160))
        x,y = idx%6*160,idx//6*200
        sheet.paste(im,(x+3,y+2))
        draw = ImageDraw.Draw(sheet)
        draw.text((x+4,y+163), row['source'],fill='#17343a')
        draw.text((x+4,y+179),f"Defect score {row['score']:.2f}",fill='#17343a')
    sheet.save(output/'public_test_examples.jpg', quality=90)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review', type=Path, help='Fleet review directory with crops and review.csv')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    model = YOLO(str(FEATURES))
    rows, removed = clean_sample(json.loads((DATA/'sample.json').read_text()))
    public = features(model, [DATA/row['path'] for row in rows])
    print(f'Extracted features for {len(rows)} public photos.', flush=True)
    with (args.review/'review.csv').open(newline='', encoding='utf-8') as handle:
        fleet = list(csv.DictReader(handle))
    fleet_vectors = features(model, [args.review/row['crop'] for row in fleet])
    print(f'Extracted features for {len(fleet)} fleet crops.', flush=True)
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    labels = np.array([CLASSES[row['label']] for row in rows])
    splits = np.array([row['split'] for row in rows])
    fitting = splits == 'train'
    scaler = StandardScaler().fit(public[fitting])
    classifier = LogisticRegression(C=.1, class_weight='balanced', max_iter=1000, random_state=42)
    classifier.fit(scaler.transform(public[fitting]), labels[fitting])
    probability = classifier.predict_proba(scaler.transform(public))[:, 1]
    for row, score in zip(rows, probability):
        row['score'] = float(score)
    np.savez_compressed(output/'classifier.npz', mean=scaler.mean_, scale=scaler.scale_,
                        coef=classifier.coef_[0], intercept=classifier.intercept_[0],
                        embedding_layers=LAYERS, image_size=IMAGE_SIZE,
                        checkpoint_sha256=hashlib.sha256(FEATURES.read_bytes()).hexdigest())
    summary = {split:metrics(labels[splits==split], probability[splits==split])
               for split in ('train','val','test')}
    report = dict(public=summary, excluded=removed, public_images=rows,
                  threshold=.5, source='https://doi.org/10.17632/bn7ch8tvyp.1',
                  scope='Broad public tire photo labels. Fleet condition scores are unvalidated.')
    (output/'public_results.json').write_text(json.dumps(report, indent=2))
    scores = classifier.predict_proba(scaler.transform(fleet_vectors))[:, 1]
    with (output/'fleet_research_scores.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['crop', 'source_photo', 'unvalidated_defect_score'])
        writer.writerows((row['crop'],row['source_photo'],f'{score:.6f}') for row,score in zip(fleet,scores))
    write_examples(output,rows)
    print(json.dumps({'public':summary,'duplicates_removed':len(removed),'fleet_crops_scored':len(fleet)}, indent=2))


if __name__ == '__main__':
    main()
