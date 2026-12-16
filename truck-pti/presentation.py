"""Reproduce the submitted-photo audit and run the isolated classroom demo."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from pti import create_app

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
RUN = ROOT/'training/runs/tire-paired-v2'
SOURCE = BASE/'instance/tire-v2'
FIXTURE = BASE/'instance/classroom-v2'
MANUAL = {'B1-P08':'landing_gear','B2-P01':'air_connections','B2-P02':'air_connections',
          'B2-P04':'electrical','B2-P05':'landing_gear'}
EXAMPLES = {'B1-P10':'tires_wheels','B2-P06':'body_panels','B2-P05':'landing_gear'}


def make_app(folder):
    return create_app(dict(DATA_DIR=folder, PAIRED_VIEWS=True, TIRE_V2=True, SHOWCASE=True))


def api(app):
    client = app.test_client()
    token = re.search(r'name="csrf-token" content="([^"]+)"',client.get('/').text)[1]
    def call(method, route, **options):
        response = client.open(route, method=method, headers={'X-CSRF-Token':token}, **options)
        if not response.is_json or not 200 <= response.status_code < 300:
            raise RuntimeError(f'{route} returned {response.status_code}: {response.text[:250]}')
        return response.json
    return call


def verify_submissions():
    """Re-run every eligible check on the JPEGs actually stored by FleetLens."""
    expected = json.loads((RUN/'submissions.json').read_text())
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        with closing(sqlite3.connect((SOURCE/'pti.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as src, \
                closing(sqlite3.connect(folder/'pti.sqlite3')) as dst, dst:
            src.backup(dst)
            dst.execute('DELETE FROM tire_checks')
            dst.execute('DELETE FROM body_checks')
        shutil.copytree(SOURCE/'uploads', folder/'uploads')
        call = api(make_app(folder))
        observed = {}
        for case in call('GET','/api/inspections'):
            for photo in case['photos']:
                name = Path(photo['original_name']).stem
                route = '/api/photos/'+photo['id']
                if name in MANUAL:
                    call('PATCH',route,json=dict(component=MANUAL[name],finding='unreviewed'))
                model = {'tires_wheels':'tire','body_panels':'body'}.get(MANUAL.get(name,photo['component']))
                if model:
                    result = call('POST',route+'/'+model+'-check')
                    if result != expected[name]:
                        raise RuntimeError(f'Result changed for {name}. Inspect before presenting.')
                    print(name,model,'verified',flush=True)
                else:
                    print(name,'manual',flush=True)
            saved = call('GET','/api/inspections/'+case['id']+'/export')
            for evidence in saved['maintenance_report']['evidence']:
                observed[Path(evidence['filename']).stem] = {k:evidence[k] for k in
                    ('component','model_status','model_cues','quality_flags','incomplete_tire_check')}
        if set(observed) != {f'B{i}-P{j:02d}' for i in (1,2) for j in range(1,11)}:
            raise RuntimeError('Unexpected photo set.')
        (RUN/'presentation-audit.json').write_text(json.dumps(observed,indent=2,sort_keys=True)+'\n')


def build(originals):
    if FIXTURE.exists():
        raise FileExistsError('Preserve the previous presentation fixture. Use a new path for another run.')
    cases = json.loads((RUN/'app-replay.json').read_text())['photos']
    sample = next(p for p in cases if p['name']=='Defective (733).jpg')
    data = ROOT/'training/data/tire-condition-public'
    source = next(data/p['path'] for p in json.loads((data/'expansion-v1.json').read_text())
                  if p['sha256']==sample['sha256'])
    with TemporaryDirectory(dir=FIXTURE.parent) as temp:
        folder = Path(temp)
        call = api(make_app(folder))
        def add(title, notes):
            record = call('POST','/api/inspections',json=dict(truck_id=title,inspection_date='2026-12-15'))
            url = '/api/inspections/'+record['id']
            call('PATCH',url,json=dict(notes=notes))
            return url
        def upload(url,path,name,component,notes,finding='unreviewed'):
            with path.open('rb') as image:
                record = call('POST',url+'/photos',data={'photos':(image,name)})
            if record['added'] != 1:
                raise RuntimeError(record)
            photo = record['inspection']['photos'][-1]
            endpoint = '/api/photos/'+photo['id']
            call('PATCH',endpoint,json=dict(component=component,finding=finding,notes=notes))
            return endpoint,folder/'uploads'/photo['filename']
        url = add('02 · Public tire close-up','Public example from Pathmanaban et al. (CC BY 4.0). Source label: defective. No fleet finding.')
        ep, saved = upload(url,source,'Public tire 733.jpg','tires_wheels','One tire fills the photo. The first pass found no wheel.')
        if hashlib.sha256(saved.read_bytes()).hexdigest()!=sample['app_jpeg'] or call('POST',ep+'/tire-check')['tires']:
            raise RuntimeError('The close-up no longer matches the benchmark.')
        url = add('01 · PTI examples','Staged examples from two batches. The date is the rehearsal date. Vehicle identity and technician findings are unknown.')
        # Re-upload the original files, then compare with the existing stored JPEGs.
        expected = json.loads((RUN/'submissions.json').read_text())
        folders = sorted((ROOT/'training/data/fleet-collection').glob('attachment-batch-*'))
        for name,component in EXAMPLES.items():
            batch = folders[int(name[1])-1]
            item = next(r for r in json.loads((batch/'predictions.json').read_text())['photos']
                        if r['photo_number']==int(name[-2:]))
            jpg = batch/'instance/uploads'/(item['app_photo_id']+'.jpg')
            folder_source = next(originals.glob(batch.name.split('-')[-1].upper()+'*'))
            number = item['photo_number']
            original = folder_source/f'{number}-Photo-{number}.jpg'
            notes = {'B1-P10':'Two boxes overlap on the left. Check the right tire separately.',
                     'B2-P06':'Review the panel marks against the original image.',
                     'B2-P05':'Staged request for a second angle of the landing gear.'}[name]
            ep,saved = upload(url,original,name+'.jpg',component,notes,
                              'recapture' if component=='landing_gear' else 'unreviewed')
            if saved.read_bytes()!=jpg.read_bytes():
                raise RuntimeError('Uploaded derivative changed for '+name)
            if item['model_route']:
                if call('POST', ep+'/'+item['model_route']+'-check')!=expected[name]:
                    raise RuntimeError('PTI replay mismatch for '+name)
        report = call('GET',url+'/export')
        if report['maintenance_report']['model_cue_photos']!=2 or len(report['maintenance_report']['follow_ups'])!=1:
            raise RuntimeError('Unexpected report')
        shutil.copytree(folder,FIXTURE,ignore=shutil.ignore_patterns('.session-key'))
        print('Presentation fixture verified.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--audit',action='store_true')
    mode.add_argument('--build',type=Path,metavar='ORIGINALS')
    mode.add_argument('--scratch-v2', action='store_true', help='Recheck the demo panels at four image sizes.')
    parser.add_argument('--port',type=int)
    args = parser.parse_args()
    if args.audit:
        verify_submissions()
    elif args.build:
        build(args.build)
    else:
        with TemporaryDirectory() as temp:
            shutil.copytree(FIXTURE,temp,dirs_exist_ok=True)
            app = make_app(temp)
            if args.scratch_v2:
                # Only discard the cached panel results in this temporary demo copy.
                with closing(sqlite3.connect(Path(temp)/'pti.sqlite3')) as db, db:
                    db.execute('DELETE FROM body_checks')
                app.config['SCRATCH_V2'] = True
                call = api(app)
                for case in call('GET','/api/inspections'):
                    for photo in case['photos']:
                        if photo['component'] == 'body_panels':
                            call('POST','/api/photos/'+photo['id']+'/body-check')
            app.run(host='127.0.0.1',port=args.port or (5064 if args.scratch_v2 else 5062),debug=False)
