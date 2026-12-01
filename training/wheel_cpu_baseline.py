"""Train a CPU wheel detector on public boxes and evaluate on independent fleet images."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from sklearn.svm import LinearSVC
from skimage.feature import hog
from numpy.lib.stride_tricks import sliding_window_view


def gradient_features(image, flatten=True):
    return hog(np.asarray(image), orientations=9, pixels_per_cell=(8,8),
               cells_per_block=(2,2), block_norm='L2-Hys', feature_vector=flatten)


def overlap(box, others):
    others=np.asarray(others,dtype=float).reshape(-1,4)
    left=np.maximum(box[:2],others[:,:2])
    right=np.minimum(box[2:],others[:,2:])
    inter=np.maximum(0,right-left).prod(axis=1)
    areas=(others[:,2:]-others[:,:2]).prod(axis=1)
    return inter/(areas+np.prod(np.array(box[2:])-box[:2])-inter+1e-10)


def learn(dataset, records):
    rng=np.random.default_rng(42)
    features,labels=[],[]
    for row in records:
        if row['split']!='train':
            continue
        im=Image.open(dataset/'images/train'/(row['stem']+'.jpg')).convert('L')
        w,h=im.size
        boxes=np.asarray(row['boxes'])*[w,h,w,h]
        for box in boxes:
            if min(box[2:]-box[:2])<8:
                continue
            crop=im.crop(tuple(box)).resize((48,48),Image.Resampling.BILINEAR)
            for patch in (crop,crop.transpose(Image.Transpose.FLIP_LEFT_RIGHT)):
                features.append(gradient_features(patch));labels.append(1)
        for _ in range(70):
            a,b=rng.uniform(.05,.5,2)*[w,h]
            x,y=rng.random(2)*[w-a,h-b]
            box=[x,y,x+a,y+b]
            if np.max(overlap(box,boxes))>.05:
                continue
            patch=im.crop(tuple(box)).resize((48,48),Image.Resampling.BILINEAR)
            features.append(gradient_features(patch));labels.append(0)
    clf=LinearSVC(C=.05,class_weight='balanced',random_state=42,max_iter=10000)
    clf.fit(features,labels)
    return clf.coef_[0],float(clf.intercept_[0]),{'positive_patches':sum(labels),'background_patches':len(labels)-sum(labels)}


def detect(im, weights, bias):
    im=im.convert('L'); w,h=im.size
    proposals=[]
    for frac in (.065,.10,.16,.24,.36,.54,.78):
        for ratio in (.60,1.,1.45):
            target_h=min(im.size)*frac
            sx=48/(target_h*ratio);sy=48/target_h
            rw,rh=round(w*sx),round(h*sy)
            if min(rw,rh)<48:
                continue
            feat=gradient_features(im.resize((rw,rh),Image.Resampling.BILINEAR),False)
            # One fixed 48-pixel window contains 5x5 normalized HOG blocks.
            windows=sliding_window_view(feat,(5,5),axis=(0,1))
            scores=np.einsum('ijabcpq,pqabc->ij',windows,weights.reshape(5,5,2,2,9),optimize=False)+bias
            ys,xs=np.nonzero(scores>=0)
            proposals.extend((float(scores[y,x]),[8*x/rw,8*y/rh,(8*x+48)/rw,(8*y+48)/rh]) for y,x in zip(ys,xs))
    kept=[]
    for score,box in sorted(proposals,key=lambda p:-p[0]):
        if kept and overlap(box,[p[1] for p in kept]).max()>.35:
            continue
        kept.append((score,box))
        if len(kept)==100:
            break
    return kept


def counts(pred, truth, threshold):
    available=list(truth);tp=fp=0
    for score,box in pred:
        if score<threshold:
            continue
        ious=overlap(box,available)
        if len(ious) and max(ious)>=.5:
            tp+=1;available.pop(int(np.argmax(ious)))
        else:
            fp+=1
    return np.array([tp,fp,len(available)])


def summarize(raw):
    tp,fp,fn=map(int,raw)
    return dict(tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),f1=2*tp/max(1,2*tp+fp+fn))


def main():
    p=argparse.ArgumentParser()
    for k in ('dataset','fleet','output'):p.add_argument(k,type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    rows=json.loads((a.dataset/'source.json').read_text())['records']
    weights,bias,patches=learn(a.dataset,rows)
    val=[]
    for row in rows:
        if row['split']=='val':
            val.append((detect(Image.open(a.dataset/'images/val'/(row['stem']+'.jpg')),weights,bias),row['boxes']))
    # Select threshold entirely on public validation images before scoring PTI.
    thresholds=np.arange(0.,1.51,.1)
    summaries=[summarize(sum(counts(pred,truth,t) for pred,truth in val)) for t in thresholds]
    best=max(range(len(thresholds)),key=lambda i:summaries[i]['f1'])
    threshold=float(thresholds[best])
    np.savez_compressed(a.output/'wheel_detector.npz',weights=weights,bias=bias,threshold=threshold)
    results=[];parts=[]
    for row in json.loads((a.fleet/'wheel_review_01/annotations.json').read_text()):
        im=Image.open(a.fleet/'images'/(row['id']+'.png')).convert('RGB')
        pred=detect(im,weights,bias)
        parts.append(counts(pred,row['boxes'],threshold))
        chosen=[(s,b) for s,b in pred if s>=threshold]
        results.append(dict(image=row['id'],predictions=chosen))
        if len(parts)<=8:
            im.thumbnail((260,240));d=ImageDraw.Draw(im)
            for _,box in chosen:d.rectangle(tuple(np.array(box)*[im.width,im.height,im.width,im.height]),outline='orange',width=2)
            if len(parts)==1:sheet=Image.new('RGB',(1040,540),'white')
            j=len(parts)-1;x,y=j%4*260,j//4*270;sheet.paste(im,(x,y));ImageDraw.Draw(sheet).text((x+3,y+240),f"{row['id']} | {len(chosen)} predictions",fill='black')
    sheet.save(a.output/'fleet_predictions.jpg')
    stats=dict(method='HOG linear SVM with multi-scale sliding windows',training=patches,
               public_train=sum(r['split']=='train' for r in rows), public_val=len(val),decision_threshold=threshold,
               public_validation=summaries[best],fleet_images=len(parts),fleet_draft_boxes=sum(x[0]+x[2] for x in parts).item(),fleet=summarize(sum(parts)),
               caveat='All fleet labels are drafts. Related photos may depict the same truck. This task locates wheels only.')
    (a.output/'predictions.json').write_text(json.dumps(results))
    (a.output/'results.json').write_text(json.dumps(stats,indent=2))
    print(json.dumps(stats,indent=2))


if __name__=='__main__':
    main()
