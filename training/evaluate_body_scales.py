"""Evaluate body screening on the validation split before replaying a fixed policy on test."""
import argparse
from collections import Counter
import hashlib
import json
import os

from PIL import Image, ImageOps

from audit_body_damage import PUBLIC, assign, read_reference
from check_body_photo import ROOT, WEIGHTS, CLASSES, paired_damage, detect_scales
from photo_orientation import paired_views, mirror_box

from body_scales import SIZES, clusters, select, scratch_review
RUN = ROOT/'runs/body-scales-v1'


def collect(split):
    os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE','true')
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    model = YOLO(str(WEIGHTS))
    assert tuple(model.names.values()) == CLASSES
    folder = RUN/split
    folder.mkdir(exist_ok=True,parents=True)
    paths = sorted(p for p in (PUBLIC/'images'/split).iterdir() if p.is_file() and not p.name.startswith('.'))
    for i,path in enumerate(paths):
        with Image.open(path) as source:
            photo = ImageOps.exif_transpose(source).convert('RGB')
        views, flipped = paired_views(photo)
        raw = detect_scales(model, views)
        (folder/(path.name+'.json')).write_text(json.dumps(dict(size=photo.size,flipped=flipped,raw=raw)))
        if i%40==0: print(i+1,len(paths),flush=True)


def samples(split):
    for path in sorted((PUBLIC/'images'/split).iterdir()):
        if not path.is_file() or path.name.startswith('.'):
            continue
        example = json.loads((RUN/split/(path.name+'.json')).read_text())
        raw = {int(k):v for k,v in example['raw'].items()}
        labels = read_reference(path,split)
        if example['flipped']:
            labels = [(c,mirror_box(b)) for c,b in labels]
        base = [[(c,b,s) for c,b,s in view if s >= .25] for view in raw[512]]
        yield labels, paired_damage(base,example['size']), clusters(raw,example['size'])


def evaluate(data, thresholds=None, *, combined=False):
    counts = {name:Counter(tp=0,fp=0,fn=0) for name in CLASSES}
    for labels, baseline, regions in data:
        boxes = baseline if thresholds is None else select(regions, thresholds)
        if combined:
            boxes = [(CLASSES.index(d['kind']), d['box'], d['confidence'])
                     for d in scratch_review(regions,baseline,False)]
        tally,_ = assign(boxes,labels)
        for name, stats in tally.items():
            counts[name].update(stats)
    for stats in counts.values():
        tp,fp,fn = (stats[k] for k in ('tp','fp','fn'))
        stats.update(precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),
                     f1=2*tp/max(1,2*tp+fp+fn))
    return counts


def summarize(split):
    data = list(samples(split))
    baseline = evaluate(data)
    digest = hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()
    if split == 'val':
        trials = {i/100:evaluate(data,(i/100,)*2) for i in range(7,36)}
        # Fix a threshold per class on validation only. Favor balance of precision and recall.
        thresholds = [max(trials,key=lambda t:(trials[t][name]['f1'],t)) for name in CLASSES]
        priority = [max((t for t in trials if trials[t][name]['fp'] <= baseline[name]['fp']),
                        key=lambda t:(trials[t][name]['f1'],t)) for name in CLASSES]
        (RUN/'selection.json').write_text(json.dumps(dict(thresholds=thresholds, priority=priority, sha256=digest,
            trials=trials),indent=2)+'\n')
    else:
        frozen = json.loads((RUN/'selection.json').read_text())
        if frozen['sha256'] != digest:
            raise ValueError('Checkpoint changed after selection.')
        thresholds = frozen['thresholds']
        priority = frozen['priority']
    summary = dict(split=split, photos=len(data), sha256=digest, sizes=SIZES, thresholds=thresholds,
                   scratch_v2=evaluate(data, combined=True),
                   priority_thresholds=priority, priority=evaluate(data,priority), paired=baseline, multiscale=evaluate(data,thresholds))
    (RUN/(split+'.json')).write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('split',choices=('val','test'))
    parser.add_argument('--cached',action='store_true',help='Reuse the local raw detections.')
    args=parser.parse_args()
    if not args.cached:
        collect(args.split)
    summarize(args.split)
