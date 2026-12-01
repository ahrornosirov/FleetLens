"""Frozen-feature comparison of the pilot, expanded commercial tires and TyreNet."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re

import libarchive
import numpy as np
from PIL import Image, ImageOps
from scipy.fft import dctn

from fetch_tire_expansion import MANIFEST
from tire_condition_baseline import BASE, DATA, FEATURES, IMAGE_SIZE, LAYERS, pixels, thumbnail_hash

RUN = BASE / 'runs/tire-sources-v1'
PILOT = BASE / 'runs/tire-condition-pilot'
ARCHIVE = BASE / 'data/tyrenet-v1/source.rar'
ARCHIVE_SHA = 'd6a6946a3452c53c787578e740652a6fa0876e26d42197183aaf967f93847014'
CUTOFF = .50


def json_file(path):
    return json.loads(path.read_text())


def commercial_rows():
    pilot = {r['path']: r['split'] for r in json_file(PILOT/'public_results.json')['public_images']}
    rows = {r['path']:r for r in json_file(DATA/'sample.json')}
    for r in json_file(BASE/'runs/tire-cutoff-audit/manifest.json'):
        rows[r['path']] = r
    expansion = {r['path']: r for r in json_file(MANIFEST)}
    rows.update(expansion)
    for key,r in rows.items():
        # Historic validation/test/audit images act only as leakage guards.
        split = expansion[key]['split'] if key in expansion else 'guard'
        yield dict(source='commercial',name=r['source'],label=r['label'],split=split,
                   pilot_fit=pilot.get(key)=='train',sha=r['sha256']), pixels(DATA/key)


def tyrenet_rows():
    with ARCHIVE.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest() != ARCHIVE_SHA:
            raise ValueError('TyreNet archive checksum mismatch')
    catalog = {r['content_details']['sha256_hash'] for label in ('good','defective')
               for r in json_file(DATA/(label+'.json'))}
    with libarchive.file_reader(str(ARCHIVE)) as archive:
        for entry in archive:
            name = Path(entry.pathname.replace('\\','/'))
            if name.suffix.lower() not in {'.jpg','.jpeg','.png'}:
                continue
            label = name.parent.name.lower()
            if label not in {'good','defective'}:
                raise ValueError(f'Check class directory for {name}')
            number = int(re.search(r'\d+',name.stem)[0])
            raw = b''.join(entry.get_blocks())
            sha = hashlib.sha256(raw).hexdigest()
            # Entire successive bands of 30 stay together; every fifth band is reserved.
            split = 'test' if ((number-1)//30)%5==2 else 'train'
            if sha in catalog:
                split = 'guard'
            with Image.open(io.BytesIO(raw)) as im:
                yield dict(source='tyrenet',name=str(name),label=label,split=split,
                           sha=sha,pilot_fit=False), ImageOps.exif_transpose(im).convert('RGB')


def phash(image):
    thumb = image.convert('L').resize((32,32), Image.Resampling.LANCZOS)
    low = dctn(np.asarray(thumb,dtype=float),norm='ortho')[:8,:8].flatten()
    return int.from_bytes(np.packbits(low > np.median(low[1:])), 'big')


def extract(source):
    os.environ.setdefault('YOLO_CONFIG_DIR',str(BASE/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR',str(BASE/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE','true')
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    model = YOLO(str(FEATURES))
    rows, batch, vectors = [], [], []
    def embed():
        if not batch: return
        feats = model.embed(batch,embed=list(LAYERS),imgsz=IMAGE_SIZE,device='cpu',verbose=False)
        vectors.extend(v.cpu().numpy() for v in feats)
        batch.clear()

    for row,img in (tyrenet_rows() if source=='tyrenet' else commercial_rows()):
        row.update(dhash=thumbnail_hash(img),phash=phash(img),fliphash=phash(ImageOps.mirror(img)))
        rows.append(row)
        batch.append(ImageOps.pad(img,(IMAGE_SIZE,IMAGE_SIZE),Image.Resampling.BILINEAR,color=(114,114,114)))
        if len(batch)==8: embed()
        if len(rows)%200==0: print(source,len(rows),flush=True)
    embed()
    assert len(vectors)==len(rows)
    np.save(RUN/(source+'.npy'),np.array(vectors))
    (RUN/(source+'.json')).write_text(json.dumps(rows))
    print(source,dict(Counter(r['label'] for r in rows)),flush=True)


def partitions(rows):
    # Connected components keep transitive duplicates and mirrored near-matches together.
    parents=list(range(len(rows)))
    def root(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]]
            i=parents[i]
        return i
    for i,a in enumerate(rows):
        for j in range(i):
            b=rows[j]
            if (a['sha']==b['sha'] or (a['dhash']^b['dhash']).bit_count()<=3
                    or min((a['phash']^b['phash']).bit_count(),
                           (a['phash']^b['fliphash']).bit_count())<=5):
                parents[root(i)]=root(j)
    groups=defaultdict(list)
    for i in range(len(rows)): groups[root(i)].append(i)
    selected=[]; audits=[]
    for members in groups.values():
        group=[rows[i] for i in members]
        splits={r['split'] for r in group}
        if len({r['label'] for r in group})>1:
            reason='conflicting labels'
        elif 'guard' in splits:
            reason='historical holdout or shared catalog bytes'
        elif len(splits)>1 or ('test' in splits and any(r['pilot_fit'] for r in group)):
            reason='split collision'
        elif len({r['source'] for r in group})>1 and 'test' in splits:
            reason='test source collision'
        else:
            # Prioritize a commercial image so adding TyreNet preserves B's fit set.
            take=min(members,key=lambda i:(rows[i]['source']!='commercial',rows[i]['name']))
            selected.append(take); members=[i for i in members if i!=take]
            reason='within-partition near duplicate'
        audits.extend({'source':rows[i]['source'],'name':rows[i]['name'],'reason':reason} for i in members)
    return sorted(selected),audits


def evaluate():
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    rows=[]; blocks=[]
    for src in ('commercial','tyrenet'):
        rows.extend(json_file(RUN/(src+'.json')))
        blocks.append(np.load(RUN/(src+'.npy')))
    vectors=np.concatenate(blocks)
    keep,audit=partitions(rows)
    original_rows = json_file(BASE/'runs/tire-cutoff-audit/results.json')['images']
    prior_lookup = {(r['source'],r['label'],r['sha']):i for i,r in enumerate(rows)}
    original_indices = [prior_lookup[('commercial',r['label'],r['sha256'])] for r in original_rows]
    assert not set(original_indices).intersection(keep)
    audit_vectors = vectors[original_indices]
    rows=[rows[i] for i in keep]; vectors=vectors[keep]
    labels=np.array([int(r['label']=='defective') for r in rows])
    split=np.array([r['split'] for r in rows])
    src=np.array([r['source'] for r in rows])
    scores={}; counts={}
    with np.load(PILOT/'classifier.npz') as w:
        feature_digest=hashlib.sha256(FEATURES.read_bytes()).hexdigest()
        assert w['checkpoint_sha256'].item()==feature_digest
        logits=((vectors-w['mean'])/w['scale']) @ w['coef'] + w['intercept']
        scores['A_pilot']=1/(1+np.exp(-np.clip(logits,-60,60)))
    for name,mask in [('B_expanded',(split=='train')&(src=='commercial')),
                      ('C_combined',split=='train'),
                      ('D_tyrenet_only',(split=='train')&(src=='tyrenet'))]:
        counts[name]=dict(Counter(src[mask].tolist()))
        scaler=StandardScaler().fit(vectors[mask])
        head=LogisticRegression(C=.1,class_weight='balanced',max_iter=1000,random_state=42)
        head.fit(scaler.transform(vectors[mask]),labels[mask])
        scores[name]=head.predict_proba(scaler.transform(vectors))[:,1]
        np.savez_compressed(RUN/(name+'.npz'),mean=scaler.mean_,scale=scaler.scale_,coef=head.coef_[0],
                            intercept=head.intercept_[0],embedding_layers=LAYERS,image_size=IMAGE_SIZE,
                            checkpoint_sha256=feature_digest)
    result={}
    for s in ('commercial','tyrenet'):
        test=(src==s)&(split=='test')
        result[s]={}
        for name,score in scores.items():
            alerts=score[test]>=CUTOFF; truth=labels[test].astype(bool)
            def n(mask): return int(mask.sum())
            result[s][name]=dict(tp=n(alerts&truth),fn=n(~alerts&truth),fp=n(alerts&~truth),
                                 tn=n(~alerts&~truth),accuracy=float(np.mean(alerts==truth)))
    # Replay the previous, already reported 47-photo panel as a secondary check.
    # Use the saved heads here, verifying serialization against the primary analysis.
    audit_counts={}
    for name in scores:
        path=PILOT/'classifier.npz' if name=='A_pilot' else RUN/(name+'.npz')
        with np.load(path,allow_pickle=False) as w:
            def predict(x):
                logits=((x-w['mean'])/w['scale'])@w['coef']+w['intercept']
                return 1/(1+np.exp(-np.clip(logits,-60,60)))
            np.testing.assert_allclose(predict(vectors),scores[name],atol=1e-6)
            predictions=predict(audit_vectors)
        if name=='A_pilot':
            np.testing.assert_allclose(predictions,[r['score'] for r in original_rows],atol=1e-5)
        truth=np.array([r['label']=='defective' for r in original_rows])
        alerts=predictions>=CUTOFF
        audit_counts[name]=dict(tp=int((alerts&truth).sum()),fn=int((~alerts&truth).sum()),
                                fp=int((alerts&~truth).sum()),tn=int((~alerts&~truth).sum()),
                                accuracy=float(np.mean(alerts==truth)))
    with (RUN/'partition_and_scores.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['source','name','label','split',*scores])
        for i,r in enumerate(rows):w.writerow([r[k] for k in ('source','name','label','split')]+[float(v[i]) for v in scores.values()])
    (RUN/'exclusions.json').write_text(json.dumps(audit,indent=2))
    summary=dict(cutoff=CUTOFF,training=counts,excluded=dict(Counter(r['reason'] for r in audit)),test=result,previous_audit=audit_counts)
    (RUN/'results.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('commercial','tyrenet','evaluate'))
    args=parser.parse_args()
    RUN.mkdir(exist_ok=True,parents=True)
    if args.stage=='evaluate': evaluate()
    else: extract(args.stage)
