"""Train a mirror-invariant tire head on duplicate-filtered public data."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageOps

from check_tire_photo import CLASSIFIER, load_classifier
from tire_condition_baseline import BASE, DATA, FEATURES, IMAGE_SIZE, LAYERS

SOURCE = BASE / 'runs/tire-sources-v1'
OUTPUT = BASE / 'runs/tire-paired-v2'
SOURCES = ('commercial', 'tyrenet')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records():
    return [row for source in SOURCES for row in json.loads((SOURCE / f'{source}.json').read_text())]


def extract(output):
    """Use precisely the same pad-then-mirror operation as the app."""
    from compare_tire_sources import commercial_rows, tyrenet_rows
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    output.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(FEATURES))
    for source, generate in zip(SOURCES, (commercial_rows, tyrenet_rows), strict=True):
        cache = output / f'{source}-paired.npz'
        if cache.exists():
            raise FileExistsError(cache)
        manifest = SOURCE / f'{source}.json'
        expected = json.loads(manifest.read_text())
        original = np.load(SOURCE / f'{source}.npy')
        batch, paired = [], []
        for index, (stored, (row, photo)) in enumerate(zip(expected, generate(), strict=True)):
            if any(stored[k] != row[k] for k in ('name', 'source', 'sha', 'label', 'split')):
                raise ValueError(f'Source changed at {source} row {index}')
            batch.append(ImageOps.pad(photo, (IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR,
                                      color=(114, 114, 114)))
            if len(batch) < 8 and index + 1 < len(expected):
                continue
            inputs = batch + [ImageOps.mirror(im) for im in batch]
            result = model.embed(inputs, embed=list(LAYERS), imgsz=IMAGE_SIZE, device='cpu', verbose=False)
            direct, mirror = np.split(np.array([v.float().cpu().numpy() for v in result]), 2)
            np.testing.assert_allclose(direct, original[len(paired):index+1], atol=1e-4, rtol=1e-4)
            paired.extend((direct + mirror) / 2)
            batch.clear()
            if len(paired) % 200 == 0 or len(paired) == len(expected):
                print(source, len(paired), flush=True)
        np.savez_compressed(cache, vectors=np.array(paired), checkpoint=digest(FEATURES),
                            manifest=digest(manifest), original=digest(SOURCE / f'{source}.npy'))


def split_rows(rows):
    from compare_tire_sources import partitions
    keep, _ = partitions(rows)
    with (SOURCE/'partition_and_scores.csv').open(newline='') as file:
        published = list(csv.DictReader(file))
    for i, prior in zip(keep, published, strict=True):
        if any(prior[k] != rows[i][k] for k in ('name', 'source', 'label', 'split')):
            raise ValueError('Partition changed from the original comparison.')
    train = [i for i in keep if rows[i]['split'] == 'train']
    panels = {src: [i for i in keep if rows[i]['split'] == 'test' and rows[i]['source'] == src]
              for src in SOURCES}
    lookup = {(r['name'], r['sha'], r['label']): i for i, r in enumerate(rows) if r['source']=='commercial'}
    historical = json.loads((BASE / 'runs/tire-cutoff-audit/results.json').read_text())['images']
    pilot = json.loads((CLASSIFIER.parent / 'public_results.json').read_text())['public_images']
    for name, group in [('earlier_audit', historical), ('pilot_test', [r for r in pilot if r['split']=='test'])]:
        panels[name] = [lookup[r['source'], r['sha256'], r['label']] for r in group]
    held = [i for panel in panels.values() for i in panel]
    if set(train).intersection(held) or {rows[i]['sha'] for i in train} & {rows[i]['sha'] for i in held}:
        raise ValueError('Evaluation data in training.')
    return train, panels


def fold_id(row):
    # Keep both classes in each numeric band together. Every fifth TyreNet
    # band was already set aside, leaving four training bands per cycle.
    number = int(re.search(r'\d+', Path(row['name']).stem)[0])
    if row['source'] == 'commercial':
        from fetch_tire_expansion import BANDS
        return next(i for i, (lo, hi, split) in enumerate(BANDS)
                    if split == 'train' and lo <= number <= hi)
    return (0, 1, 3, 4).index(((number - 1) // 30) % 5)


def fit(x, labels, sources, c, balance_sources, positive_cost):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    weights = np.zeros(len(labels))
    for s in SOURCES:
        source = sources == s
        for y in (0, 1):
            group = source & (labels == y)
            if not group.any():
                raise ValueError('Missing class within training source')
            weights[group] = (1 if balance_sources else source.sum()) / group.sum()
    weights[labels == 1] *= positive_cost
    weights /= weights.mean()
    scaler = StandardScaler().fit(x)
    head = LogisticRegression(C=c, max_iter=1000, random_state=42)
    head.fit(scaler.transform(x), labels, sample_weight=weights)
    if head.n_iter_[0] >= head.max_iter:
        raise ValueError('Classifier did not converge')
    return scaler.mean_, scaler.scale_, head.coef_[0], head.intercept_[0]


def scores(x, weights):
    mean, scale, coef, bias = weights
    logits = ((x - mean) / scale) @ coef + bias
    if not np.isfinite(logits).all():
        raise ValueError('Non-finite predictions')
    return 1 / (1 + np.exp(-np.clip(logits, -60, 60)))


def counts(truth, score):
    positive = truth == 1
    alert = score >= .50
    return dict(tp=int(sum(positive & alert)), fn=int(sum(positive & ~alert)),
                fp=int(sum(~positive & alert)), tn=int(sum(~positive & ~alert)))


def select(x, rows):
    if any(r['split'] != 'train' for r in rows):
        raise ValueError('Model selection requires training photos only')
    labels = np.array([int(r['label']=='defective') for r in rows])
    sources = np.array([r['source'] for r in rows])
    folds = np.array([fold_id(r) for r in rows])
    if set(folds) != set(range(4)):
        raise ValueError('Expected four training folds')
    trials = []
    for c in (.001, .01, .1, 1.):
        for balance in (False, True):
            for cost in (1., 2.):
                params = dict(c=c, balance_sources=balance, positive_cost=cost)
                oof = np.full(len(rows), np.nan)
                for fold in range(4):
                    train = folds != fold
                    weights = fit(x[train], labels[train], sources[train], **params)
                    oof[~train] = scores(x[~train], weights)
                by_src = {s: counts(labels[sources==s], oof[sources==s]) for s in SOURCES}
                # Equal weight per source, twice as much cost for the miss rate.
                loss = sum(2*m['fn']/(m['tp']+m['fn']) + m['fp']/(m['tn']+m['fp'])
                           for m in by_src.values()) / (3 * len(SOURCES))
                trials.append(dict(params=params, loss=loss, counts=by_src))
    best = min(trials, key=lambda t: t['loss'])
    return fit(x, labels, sources, **best['params']), best, trials


def evaluate(output):
    from threadpoolctl import threadpool_limits
    rows = records()
    train, panels = split_rows(rows)
    feature_digest = digest(FEATURES)
    blocks = []
    for src in SOURCES:
        with np.load(output / f'{src}-paired.npz', allow_pickle=False) as cache:
            if (cache['checkpoint'].item() != feature_digest or
                    cache['manifest'].item() != digest(SOURCE / f'{src}.json') or
                    cache['original'].item() != digest(SOURCE / f'{src}.npy')):
                raise ValueError('Incompatible cached embeddings')
            blocks.append(cache['vectors'])
    paired = np.concatenate(blocks)
    direct = np.concatenate([np.load(SOURCE / f'{src}.npy') for src in SOURCES])
    if len(paired) != len(rows) or paired.shape != direct.shape:
        raise ValueError('Invalid feature dimensions')
    path = output / 'classifier.npz'
    if path.exists():
        raise FileExistsError(path)
    with threadpool_limits(limits=1):
        weights, best, trials = select(paired[train], [rows[i] for i in train])
    np.savez_compressed(path, mean=weights[0], scale=weights[1], coef=weights[2], intercept=weights[3],
                        embedding_layers=LAYERS, image_size=IMAGE_SIZE, checkpoint_sha256=feature_digest)
    pilot = load_classifier(CLASSIFIER, feature_digest)
    combined = load_classifier(SOURCE / 'C_combined.npz', feature_digest)
    candidate = load_classifier(path, feature_digest)
    predictions = dict(pilot=scores(direct, pilot), paired_pilot=scores(paired, pilot),
                       combined=scores(direct, combined), paired_combined=scores(paired, combined),
                       paired_v2=scores(paired, candidate))
    np.testing.assert_allclose(predictions['paired_v2'], scores(paired, weights))
    labels = np.array([int(r['label']=='defective') for r in rows])
    result = dict(training=Counter(rows[i]['source'] for i in train), chosen=best, threshold=.5,
                  classifier_sha256=digest(path), feature_sha256=feature_digest, panels={})
    with (output / 'predictions.csv').open('x', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['panel','name','label','sha256',*predictions,'pilot_error','v2_error','change'])
        for panel, indices in panels.items():
            result['panels'][panel] = {name: counts(labels[indices], p[indices]) for name,p in predictions.items()}
            for i in indices:
                def error(model):
                    if (predictions[model][i] >= .5) == labels[i]:
                        return ''
                    return 'miss' if labels[i] else 'false_alert'
                before, after = error('pilot'), error('paired_v2')
                change = ('persisted' if before else 'introduced') if after else ('resolved' if before else '')
                writer.writerow([panel, rows[i]['name'], rows[i]['label'], rows[i]['sha'],
                                 *[p[i] for p in predictions.values()], before, after, change])
    (output/'results.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    (output/'selection.json').write_text(json.dumps(trials, indent=2, allow_nan=False)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('extract','train'))
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    (extract if args.stage == 'extract' else evaluate)(args.output)
