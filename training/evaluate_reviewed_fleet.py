"""Compare frozen classifiers on completed, condition-labeled fleet regions."""
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np

from tire_condition_baseline import BASE, FEATURES, features, pixels

FLEET = BASE / 'data/pti_nov23'
RUN = BASE / 'runs/tire-sources-v1'


def main():
    database = FLEET / 'tire_review_v1/labels.sqlite3'
    with sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True) as db:
        reviews = [(photo,json.loads(body)) for photo,body in db.execute('SELECT photo,document FROM reviews')]
    completed = [(photo,doc) for photo,doc in reviews if doc['outcome']!='pending']
    cases = [(photo,r) for photo,doc in completed for r in doc['regions']
             if r['label'] in ('visible_defect','no_visible_issue_in_view')]
    summary = dict(completed_photos=len(completed),draft_photos=len(reviews)-len(completed),
                   assessable_regions=len(cases),labels=dict(Counter(r['label'] for _,r in cases)),
                   metric_unit='Reviewed image region. Repeated views can share a physical tire.',
                   cutoff=.50, models={})
    if cases:
        os.environ.setdefault('YOLO_CONFIG_DIR',str(BASE/'runs/.yolo-config'))
        os.environ.setdefault('MPLCONFIGDIR',str(BASE/'runs/.mpl'))
        os.environ.setdefault('YOLO_OFFLINE','true')
        import torch
        from ultralytics import YOLO
        torch.set_num_threads(4)
        truth=np.array([r['label']=='visible_defect' for _,r in cases])
        with TemporaryDirectory() as tmp:
            paths=[]
            for index,(photo,region) in enumerate(cases):
                image=pixels(FLEET/'images'/photo)
                path=Path(tmp)/f'{index}.png'
                image.crop(region['box']).save(path)
                paths.append(path)
            vectors=features(YOLO(str(FEATURES)),paths)
        for name,path in [('A_pilot',BASE/'runs/tire-condition-pilot/classifier.npz'),
                          ('B_expanded',RUN/'B_expanded.npz'),('C_combined',RUN/'C_combined.npz'),
                          ('D_tyrenet_only',RUN/'D_tyrenet_only.npz')]:
            with np.load(path) as w:
                alerts=(((vectors-w['mean'])/w['scale'])@w['coef']+w['intercept']) >= 0
            summary['models'][name]=dict(tp=int((alerts&truth).sum()),fn=int((~alerts&truth).sum()),
                                         fp=int((alerts&~truth).sum()),tn=int((~alerts&~truth).sum()))
    RUN.mkdir(parents=True,exist_ok=True)
    (RUN/'fleet_status.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
