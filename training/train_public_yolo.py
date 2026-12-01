"""Fine-tune official YOLO11n on public wheel boxes and score a fixed PTI draft set."""
import argparse
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw
import numpy as np


def match(predictions, truth):
    unmatched=list(truth)
    hits=0
    for _,box in predictions:
        if not unmatched: break
        boxes=np.array(unmatched)
        wh=np.maximum(0,np.minimum(box[2:],boxes[:,2:])-np.maximum(box[:2],boxes[:,:2]))
        intersection=wh.prod(axis=1)
        area=(boxes[:,2:]-boxes[:,:2]).prod(axis=1)
        iou=intersection/(area+np.prod(box[2:]-box[:2])-intersection+1e-12)
        if max(iou)>=.5:
            hits+=1
            unmatched.pop(int(np.argmax(iou)))
    return hits,len(predictions)-hits,len(truth)-hits


def evaluate(model, fleet, outdir, device, imgsz):
    records=json.loads((fleet/'wheel_review_01/annotations.json').read_text())
    sheet=Image.new('RGB',(1000,5*218),'white')
    cases=[]
    for n,r in enumerate(records):
        source=fleet/'images'/(r['id']+'.png')
        result=model.predict(str(source),device=device,imgsz=imgsz,conf=.25,iou=.5,verbose=False)[0]
        boxes=result.boxes.xyxyn.cpu().numpy()
        pred=sorted(zip(result.boxes.conf.cpu().tolist(),boxes),key=lambda p:-p[0])
        tp,fp,fn=match(pred,r['boxes'])
        cases.append({'image':r['id'],'draft_boxes':len(r['boxes']),'tp':tp,'fp':fp,'fn':fn,'predictions':[{'score':c,'xyxyn':b.tolist()} for c,b in pred]})
        with Image.open(source) as im:
            thumb=im.convert('RGB');thumb.thumbnail((246,188))
        d=ImageDraw.Draw(thumb)
        for group,color in ((r['boxes'],'cyan'),([b for _,b in pred],'orange')):
            for box in group:
                d.rectangle(tuple(np.array(box)*[thumb.width,thumb.height,thumb.width,thumb.height]),outline=color,width=2)
        x,y=(n%4)*250,(n//4)*218
        sheet.paste(thumb,(x,y))
        ImageDraw.Draw(sheet).text((x+3,y+190),f"{r['id']}  match {tp}  extra {fp}  miss {fn}",fill='black')
    sheet.save(outdir/'fleet_comparison.jpg',quality=90)
    tp,fp,fn=[sum(c[k] for c in cases) for k in ('tp','fp','fn')]
    summary=dict(images=len(cases),tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),
                 confidence=.25,matching_iou=.5,reference='unconfirmed draft wheel boxes',training_source='public data only')
    (outdir/'fleet_scores.json').write_text(json.dumps({'summary':summary,'cases':cases},indent=2))
    print(json.dumps(summary),flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('dataset',type=Path)
    p.add_argument('--name',required=True)
    p.add_argument('--epochs',type=int,default=8)
    p.add_argument('--size',type=int,default=448)
    p.add_argument('--device',default='cpu')
    args=p.parse_args()
    base=Path(__file__).resolve().parent
    out=base/'runs'/args.name
    if args.name in ('', '.', '..') or Path(args.name).name != args.name: raise ValueError('Use a simple experiment name.')
    if out.exists(): raise SystemExit('Choose a new run name.')
    # All data, checkpoints and configuration remain local.
    os.environ.setdefault('YOLO_CONFIG_DIR',str(base/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR',str(base/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE','true')
    import torch
    torch.set_num_threads(4)
    from ultralytics import YOLO,settings
    settings.update({k: False for k in ('sync','wandb','comet','mlflow','clearml','hub','platform') if k in settings and isinstance(settings[k], bool)})
    model=YOLO(str(base/'data/public-wheels/yolo11n.pt'))
    model.train(data=str(args.dataset.resolve()),epochs=args.epochs,imgsz=args.size,batch=4,
                device=args.device,workers=0,seed=42,amp=False,cache=False,plots=False,
                project=str(out.parent),name=out.name,optimizer='AdamW',lr0=.001,
                warmup_epochs=1,freeze=10,mosaic=.5,close_mosaic=2,verbose=False)
    best=out/'weights/best.pt'
    if not best.is_file():raise RuntimeError(f'Missing checkpoint {best}')
    evaluate(YOLO(str(best)),base/'data/pti_nov23',out,args.device,args.size)


if __name__=='__main__':main()
