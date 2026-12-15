"""Measure the wheel detector, image gates and classifier after actual app upload."""
import csv
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from check_tire_photo import (CLASSIFIER, FEATURES, PAIRED_CLASSIFIER, WHEELS, classify_regions,
                              extract_tire_regions, load_classifier)
from train_tire_paired import BASE, DATA, OUTPUT, digest


def upload(folder, cases):
    lookup = {}
    for file in (DATA/'sample.json', DATA/'expansion-v1.json', BASE/'runs/tire-cutoff-audit/manifest.json'):
        for row in json.loads(file.read_text()):
            lookup[row['sha256']] = DATA / row['path']
    paths = [lookup[r['sha256']] for r in cases]
    if any(digest(path) != r['sha256'] for path, r in zip(paths, cases, strict=True)):
        raise ValueError('Source photo changed')
    python = BASE.parent / 'truck-pti/.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    batch = dict(instance=folder, photos=list(map(str, paths)), verify=False)
    proc = subprocess.run([str(python), str(BASE/'fleet_eval_uploads.py')], input=json.dumps(batch),
                          text=True, stdout=subprocess.PIPE, check=True)
    return [Path(folder)/'uploads'/photo['filename'] for photo in json.loads(proc.stdout)]


def measure(boxes, vectors, weights, name):
    result = classify_regions(boxes, vectors, weights, name)
    alert = any(t['status']=='possible_damage' for t in result['tires'])
    state = ('no_box' if not boxes else 'quality_gate' if not vectors else
             'alert' if alert else 'below_threshold')
    return dict(state=state, boxes=result['tires'])


def audit():
    out = OUTPUT/'app-replay.json'
    if out.exists():
        raise FileExistsError(out)
    with (OUTPUT/'predictions.csv').open(newline='') as f:
        cases = [r for r in csv.DictReader(f) if r['panel'] != 'tyrenet']
    files = dict(pilot=CLASSIFIER, v2=PAIRED_CLASSIFIER, wheels=WHEELS, features=FEATURES)
    hashes = {key:digest(path) for key,path in files.items()}
    if hashes['v2'] != json.loads((OUTPUT/'results.json').read_text())['classifier_sha256']:
        raise ValueError('Candidate changed')
    pilot = load_classifier(CLASSIFIER, hashes['features'])
    candidate = load_classifier(PAIRED_CLASSIFIER, hashes['features'])
    results = []
    with TemporaryDirectory() as folder:
        paths = upload(folder, cases)
        for case, path in zip(cases, paths, strict=True):
            row = {k:case[k] for k in ('panel','name','label','sha256')}
            row['app_jpeg'] = digest(path)
            direct = extract_tire_regions(path)
            row['pilot'] = measure(*direct, pilot, 'pilot')
            paired = extract_tire_regions(path, paired=True)
            row['paired_pilot'] = measure(*paired, pilot, 'paired_pilot')
            row['paired_v2'] = measure(*paired, candidate, 'paired_v2')
            # Simulate operator confirmation only on a photo with zero wheel boxes.
            if not paired[0]:
                retry = extract_tire_regions(path, paired=True, closeup=True)
                row['retry_pilot'] = measure(*retry, pilot, 'paired_pilot')
                row['retry_v2'] = measure(*retry, candidate, 'paired_v2')
            results.append(row)
            if len(results)%20==0:
                print(len(results),flush=True)
    out.write_text(json.dumps(dict(hashes=hashes,photos=results),indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    audit()
