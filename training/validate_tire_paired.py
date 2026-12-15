"""Compare frozen classifiers on unused public files from six non-training bands."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import re

import numpy as np
from PIL import Image, ImageOps

from fetch_tire_condition import download
from tire_condition_baseline import BASE, DATA, FEATURES, IMAGE_SIZE, LAYERS, pixels, thumbnail_hash
from train_tire_paired import CLASSIFIER, OUTPUT, counts, digest, load_classifier, records, scores

BANDS = [(101,150), (151,250), (251,300), (401,450), (451,550), (551,600)]


def jobs():
    used = {row['sha'] for row in records()}
    for label in ('good', 'defective'):
        catalog = json.loads((DATA / (label+'.json')).read_text())
        for band, (low,high) in enumerate(BANDS):
            options = [r for r in catalog if r['status']=='COMPLETED'
                       and low <= int(re.search(r'\d+',r['filename'])[0]) <= high
                       and r['content_details']['sha256_hash'] not in used]
            options.sort(key=lambda r: hashlib.sha256(r['id'].encode()).digest())
            if len(options) < 10:
                raise ValueError('Incomplete band')
            for r in options[:10]:
                yield label, r, 'test', band


def fetch():
    path = OUTPUT/'fresh-manifest.json'
    if path.exists():
        raise FileExistsError(path)
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = []
        for row in pool.map(download, jobs()):
            rows.append(row)
            if len(rows) % 20 == 0:
                print('Verified', len(rows), flush=True)
    path.write_text(json.dumps(rows, indent=2)+'\n')


def audit():
    from compare_tire_sources import partitions, phash
    from ultralytics import YOLO
    import torch
    torch.set_num_threads(4)
    frozen = json.loads((OUTPUT/'results.json').read_text())
    if frozen['classifier_sha256'] != digest(OUTPUT/'classifier.npz'):
        raise ValueError('Classifier changed')
    guards = [dict(r,split='guard') for r in records()]
    rows = json.loads((OUTPUT/'fresh-manifest.json').read_text())
    if [r['sha256'] for r in rows] != [r['content_details']['sha256_hash'] for _,r,_,_ in jobs()]:
        raise ValueError('Unexpected validation set')
    candidates = []
    for row in rows:
        path = DATA/row['path']
        if digest(path) != row['sha256']:
            raise ValueError('Invalid image checksum')
        photo = pixels(path)
        candidates.append(dict(source='commercial',name=row['source'],sha=row['sha256'],
                               label=row['label'],split='test',pilot_fit=False,
                               dhash=thumbnail_hash(photo),phash=phash(photo),fliphash=phash(ImageOps.mirror(photo))))
    indices, excluded = partitions(guards + candidates)
    selected = [rows[i-len(guards)] for i in indices if i >= len(guards)]
    model = YOLO(str(FEATURES))
    original, paired = [], []
    for start in range(0,len(selected),8):
        batch = [ImageOps.pad(pixels(DATA/r['path']), (IMAGE_SIZE,IMAGE_SIZE), Image.Resampling.BILINEAR,
                              color=(114,114,114)) for r in selected[start:start+8]]
        features = model.embed(batch+[ImageOps.mirror(im) for im in batch], embed=list(LAYERS),
                               imgsz=IMAGE_SIZE,device='cpu',verbose=False)
        a,b = np.split(np.array([v.float().cpu().numpy() for v in features]),2)
        original.extend(a)
        paired.extend((a+b)/2)
    pilot = load_classifier(CLASSIFIER, digest(FEATURES))
    v2 = load_classifier(OUTPUT/'classifier.npz', digest(FEATURES))
    predictions = dict(pilot=scores(np.array(original),pilot), paired_pilot=scores(np.array(paired),pilot),
                       paired_v2=scores(np.array(paired),v2))
    labels = np.array([int(r['label']=='defective') for r in selected])
    result = dict(threshold=.5, pilot_sha256=digest(CLASSIFIER), v2_sha256=frozen['classifier_sha256'],
                  excluded=[r for r in excluded if r['source']=='commercial' and
                            r['name'] in {row['source'] for row in rows}],
                  counts={name:counts(labels,p) for name,p in predictions.items()})
    print(json.dumps(result,indent=2))
    result['photos'] = [dict(row,**{name:float(p[i]) for name,p in predictions.items()})
                        for i,row in enumerate(selected)]
    with (OUTPUT/'fresh-results.json').open('x') as file:
        json.dump(result,file,indent=2,allow_nan=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('fetch','audit'))
    args = parser.parse_args()
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE','true')
    (fetch if args.stage=='fetch' else audit)()
