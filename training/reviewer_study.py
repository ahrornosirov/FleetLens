"""Prepare and serve a local paired study of manual and model-assisted review."""
import argparse
from contextlib import closing
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import secrets
import sqlite3
from statistics import median
from tempfile import NamedTemporaryFile

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
APP_DATA = ROOT.parent / 'truck-pti/instance'
RUN = ROOT / 'runs/reviewer-study-pilot.sqlite3'
REVIEWERS = ('230085', '221297', '230033')
ARMS = ('manual', 'assisted')
DECISIONS = ('routine', 'possible_defect', 'retake', 'possible_defect_and_retake')


def connect(path, readonly=False):
    uri = path.resolve().as_uri() + ('?mode=ro' if readonly else '?mode=rw')
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    return closing(db)


def reserved_manifest(path):
    with path.open(newline='', encoding='utf-8-sig') as src:
        records = list(csv.DictReader(src))
    cases = {}
    for row in records:
        key = row['inspection_id'].strip()
        truck = row['truck_id'].strip()
        if row['split'].strip() != 'holdout' or not key or not truck or key in cases:
            raise ValueError('Each final inspection needs a unique ID, known truck and holdout split.')
        cases[key] = truck
    if not cases:
        raise ValueError('The final manifest has no reserved inspections.')
    return cases


def development_images():
    # Every November image was accessible during development. Also check the
    # canonical JPEG that FleetLens stores when a development PNG is uploaded.
    names, digests = set(), set()
    for source in (ROOT/'data/pti_nov23/images').glob('*.png'):
        with Image.open(source) as im:
            original = ImageOps.exif_transpose(im).convert('RGB')
        digests.add(hashlib.sha256(str(original.size).encode()+original.tobytes()).hexdigest())
        derivative = io.BytesIO()
        original.save(derivative, format='JPEG', quality=92)
        digests.add(hashlib.sha256(derivative.getvalue()).hexdigest())
        names.add(source.name.casefold())
    if not names:
        raise ValueError('The development image collection is required for holdout overlap checks.')
    return names, digests


def prepare(instance, output, manifest=None, seed=42, screens=None):
    selected = reserved_manifest(manifest) if manifest else None
    denied_names, denied_hashes = development_images() if selected else (set(), set())
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ValueError('Use a new study filename to preserve earlier decisions.')
    with NamedTemporaryFile(dir=output.parent, suffix='.sqlite3') as temp:
        with connect(instance/'pti.sqlite3', True) as src, closing(sqlite3.connect(temp.name)) as out, out:
            src.execute('BEGIN')
            out.executescript("""
                CREATE TABLE settings (cohort TEXT, seed INTEGER);
                CREATE TABLE cases (id INTEGER PRIMARY KEY, inspection_id TEXT UNIQUE, truck_id TEXT);
                CREATE TABLE photos (id INTEGER PRIMARY KEY, case_id INTEGER, jpeg BLOB, flags TEXT,
                    check_json TEXT, body_json TEXT, source_photo_id TEXT UNIQUE, component TEXT);
                CREATE TABLE tasks (id INTEGER PRIMARY KEY, case_id INTEGER, reviewer TEXT, arm TEXT,
                    seconds REAL, decision TEXT, notes TEXT, UNIQUE(case_id,reviewer), UNIQUE(case_id,arm));
            """)
            out.execute('INSERT INTO settings VALUES (?,?)', ('holdout' if selected else 'pilot',seed))
            ids = [tuple(r) for r in src.execute(
                'SELECT i.id,truck_id FROM inspections i WHERE EXISTS(SELECT 1 FROM photos p WHERE p.inspection_id=i.id) ORDER BY i.id')]
            if selected is not None:
                by_id = dict(ids)
                if any(by_id.get(k) != truck for k,truck in selected.items()):
                    raise ValueError('A selected inspection is empty, missing or has a different truck ID.')
                ids = [(k,by_id[k]) for k in sorted(selected)]
            if not ids:
                raise ValueError('No nonempty inspection sets in the source instance.')
            random.Random(seed).shuffle(ids)
            assigned = list(REVIEWERS)
            random.Random(seed+1).shuffle(assigned)
            hashes = set()
            body_check_table = src.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='body_checks'"
            ).fetchone()
            for i,(inspection_id,truck) in enumerate(ids):
                case = i+1
                out.execute('INSERT INTO cases VALUES (?,?,?)',(case,inspection_id,truck))
                if body_check_table:
                    rows = src.execute('''SELECT p.id,p.filename,p.original_name,p.digest,p.quality,p.component,
                           CASE WHEN p.component='tires_wheels' THEN t.result END AS tire,
                           CASE WHEN p.component='body_panels' THEN b.result END AS body
                           FROM photos p LEFT JOIN tire_checks t ON p.id=t.photo_id
                           LEFT JOIN body_checks b ON p.id=b.photo_id
                           WHERE p.inspection_id=? ORDER BY p.rowid''', (inspection_id,))
                else:
                    rows = src.execute('''SELECT p.id,p.filename,p.original_name,p.digest,p.quality,NULL AS component,
                           t.result AS tire,NULL AS body FROM photos p
                           LEFT JOIN tire_checks t ON p.id=t.photo_id
                           WHERE p.inspection_id=? ORDER BY p.rowid''', (inspection_id,))
                for row in rows:
                    path = instance/'uploads'/Path(row['filename']).name
                    image = path.read_bytes()
                    filehash = hashlib.sha256(image).hexdigest()
                    if selected and (row['digest'] in denied_hashes or filehash in denied_hashes
                                     or row['original_name'].casefold() in denied_names):
                        raise ValueError('A development photo occurs in the proposed holdout.')
                    if selected and (filehash in hashes or row['digest'] in hashes):
                        raise ValueError('Duplicate photo in the final study.')
                    hashes.update([filehash,row['digest']])
                    tire, body = row['tire'], row['body']
                    if screens and row['component'] == 'tires_wheels':
                        tire = json.dumps(screens['tire'](path))
                    if screens and row['component'] == 'body_panels':
                        body = json.dumps(screens['body'](path))
                    out.execute('''INSERT INTO photos(case_id,jpeg,flags,check_json,body_json,source_photo_id,component)
                                   VALUES(?,?,?,?,?,?,?)''',
                                (case,image,json.dumps(json.loads(row['quality'])['flags']),tire,body,
                                 row['id'],row['component']))
                # Rotate the assisted partner each block. Every case goes to two people.
                pair = [assigned[i%3],assigned[(i+1+(i//3)%2)%3]]
                for reviewer,arm in zip(pair,ARMS):
                    out.execute('INSERT INTO tasks(case_id,reviewer,arm) VALUES(?,?,?)',(case,reviewer,arm))
        os.link(temp.name,output)
    return len(ids)


def app_screens():
    import sys

    sys.path.insert(0, str(ROOT.parent / 'truck-pti'))
    from pti import body_check, tire_check

    if not (tire_check.available() and body_check.available()):
        raise ValueError('Install both local app models before freezing the holdout.')
    return {'tire': tire_check.analyze, 'body': body_check.analyze}


def create_app(database):
    assets = ROOT/'reviewer_study'
    app = Flask(__name__,template_folder=str(assets/'templates'),static_folder=str(assets/'static'))
    app.config.update(SECRET_KEY=secrets.token_bytes(32), SESSION_COOKIE_NAME='fleet_reviewer_study',
                      SESSION_COOKIE_SAMESITE='Strict', MAX_CONTENT_LENGTH=32768)

    def token():
        return session.setdefault('csrf',secrets.token_urlsafe(32))

    @app.get('/')
    def index():
        with connect(database,True) as db:
            cohort = db.execute('SELECT cohort FROM settings').fetchone()[0]
            rows = db.execute('SELECT reviewer,count(*) total,count(decision) done FROM tasks GROUP BY reviewer').fetchall()
        return render_template('study_home.html',rows=rows,cohort=cohort,csrf=token())

    @app.post('/start')
    def start():
        if not session.get('csrf') or request.form.get('csrf') != session['csrf']:
            abort(403)
        reviewer = request.form.get('reviewer')
        if reviewer not in REVIEWERS:
            abort(400)
        session['reviewer'] = reviewer
        return redirect(url_for('review'))

    @app.get('/review')
    def review():
        with connect(database,True) as db:
            task = db.execute('SELECT * FROM tasks WHERE reviewer=? AND decision IS NULL ORDER BY id LIMIT 1',
                              (session.get('reviewer'),)).fetchone()
            photos = []
            if task:
                columns = {row['name'] for row in db.execute('PRAGMA table_info(photos)')}
                body = 'body_json' if 'body_json' in columns else 'NULL AS body_json'
                for row in db.execute(f'SELECT id,flags,check_json,{body} FROM photos WHERE case_id=? ORDER BY id',
                                      (task['case_id'],)):
                    photo = {'id':row['id']}
                    if task['arm']=='assisted':
                        photo.update(flags=json.loads(row['flags']),
                                     check=json.loads(row['check_json']) if row['check_json'] else None,
                                     body=json.loads(row['body_json']) if row['body_json'] else None)
                    photos.append(photo)
        return render_template('study_task.html',task=task,photos=photos,csrf=token())

    @app.get('/photo/<int:photo_id>')
    def image(photo_id):
        with connect(database,True) as db:
            row = db.execute('SELECT jpeg FROM photos JOIN tasks ON tasks.case_id=photos.case_id WHERE photos.id=? AND reviewer=? AND decision IS NULL',
                             (photo_id,session.get('reviewer'))).fetchone()
        if not row:
            abort(404)
        resp = send_file(io.BytesIO(row[0]),mimetype='image/jpeg')
        resp.cache_control.no_store=True
        return resp

    @app.post('/finish/<int:task_id>')
    def finish(task_id):
        if not session.get('csrf') or request.headers.get('X-CSRF-Token') != session['csrf']:
            abort(403)
        data=request.get_json()
        if not isinstance(data,dict):
            abort(400)
        secs,action,notes=data.get('seconds'),data.get('decision'),data.get('notes')
        if (type(secs) not in (float,int) or not math.isfinite(secs) or not 0 < secs <= 86400
                or action not in DECISIONS or not isinstance(notes,str) or len(notes)>2000
                or (action!='routine' and not notes.strip())):
            abort(400,'Enter the action and evidence before completing the set.')
        with connect(database) as db,db:
            changed=db.execute('UPDATE tasks SET seconds=?,decision=?,notes=? WHERE id=? AND reviewer=? AND decision IS NULL',
                               (secs,action,notes.strip(),task_id,session.get('reviewer'))).rowcount
        if not changed:
            abort(409,'This task is completed or belongs to another reviewer.')
        return jsonify(saved=True)

    return app


def export(database,out):
    with connect(database,True) as db:
        rows=db.execute('''SELECT cohort,seed,inspection_id,truck_id,reviewer,arm,seconds AS active_seconds,decision,notes
                        FROM tasks JOIN cases ON case_id=cases.id CROSS JOIN settings ORDER BY tasks.id''')
        writer=csv.writer(out)
        writer.writerow([col[0] for col in rows.description])
        writer.writerows(rows)


def read_truth(path):
    truth = {}
    with path.open(newline='', encoding='utf-8-sig') as source:
        reader = csv.DictReader(source)
        if not {'inspection_id', 'defect_present', 'reference'} <= set(reader.fieldnames or ()):
            raise ValueError('Truth CSV needs inspection_id, defect_present and reference.')
        for line, row in enumerate(reader, 2):
            key = (row['inspection_id'] or '').strip()
            label = (row['defect_present'] or '').strip()
            reference = (row['reference'] or '').strip()
            if not key or key in truth or label not in ('yes', 'no', 'unknown'):
                raise ValueError(f'Invalid or repeated ground truth on CSV line {line}.')
            if label != 'unknown' and not reference:
                raise ValueError(f'Known ground truth on CSV line {line} needs a technician reference.')
            truth[key] = label
    return truth


def summary(database, truth=None):
    with connect(database,True) as db:
        rows = db.execute('''SELECT case_id,inspection_id,truck_id,arm,seconds,decision
                             FROM tasks JOIN cases ON cases.id=tasks.case_id ORDER BY case_id''').fetchall()
        cohort = db.execute('SELECT cohort FROM settings').fetchone()[0]
    ids = {row['inspection_id'] for row in rows}
    if truth is not None and truth.keys() - ids:
        raise ValueError('Ground truth includes an inspection absent from this study.')
    cases = {}
    for row in rows:
        if row['decision']:
            cases.setdefault(row['inspection_id'], {})[row['arm']] = row
    pairs = {identifier: pair for identifier, pair in cases.items() if len(pair)==2}
    report = {'cohort':cohort, 'assigned_reviews':len(rows), 'inspection_sets':len(ids),
              'completed_reviews':sum(row['decision'] is not None for row in rows), 'completed_pairs':len(pairs),
              'trucks_with_completed_pairs':len({pair['manual']['truck_id'] for pair in pairs.values()})}
    if pairs:
        for arm in ARMS:
            trials = [pair[arm] for pair in pairs.values()]
            report[arm] = dict(median_active_seconds=round(median(row['seconds'] for row in trials),2),
                               retake_requests=sum('retake' in row['decision'] for row in trials),
                               defect_referrals=sum('possible_defect' in row['decision'] for row in trials))
        report['median_paired_seconds_saved'] = round(median(pair['manual']['seconds']-pair['assisted']['seconds']
                                                             for pair in pairs.values()),2)
    if truth is not None:
        positives = {i for i in pairs if truth.get(i) == 'yes'}
        negatives = {i for i in pairs if truth.get(i) == 'no'}
        report['ground_truth'] = dict(known_positive_pairs=len(positives), known_negative_pairs=len(negatives),
                                      unknown_pairs=len(pairs)-len(positives)-len(negatives))
        for arm in ARMS:
            referred = {i for i,pair in pairs.items() if 'possible_defect' in pair[arm]['decision']}
            retakes = {i for i,pair in pairs.items() if 'retake' in pair[arm]['decision']}
            report.setdefault(arm, {}).update(
                confirmed_positive_sets_referred=len(positives & referred),
                confirmed_positive_sets_without_defect_referral=len(positives - referred),
                confirmed_positive_sets_sent_only_for_retake=len(positives & (retakes - referred)),
                confirmed_negative_sets_referred=len(negatives & referred),
                defect_referral_recall=len(positives & referred)/len(positives) if positives else None,
                false_referral_rate=len(negatives & referred)/len(negatives) if negatives else None,
            )
    return report


if __name__=='__main__':
    import sys
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest='cmd',required=True)
    prep=subs.add_parser('prepare')
    prep.add_argument('--instance',type=Path,default=APP_DATA)
    prep.add_argument('--holdout-manifest',type=Path)
    prep.add_argument('--screen', action='store_true', help='Run the current app models in the holdout snapshot.')
    run=subs.add_parser('serve')
    run.add_argument('--port',type=int,default=5059)
    report=subs.add_parser('summary')
    report.add_argument('--truth',type=Path)
    for parser in [prep,run,subs.add_parser('export'),report]:
        parser.add_argument('--study',type=Path,default=RUN)
    args=cli.parse_args()
    if args.cmd=='prepare':
        if args.screen and not args.holdout_manifest:
            cli.error('--screen requires a holdout manifest.')
        try:
            screens = app_screens() if args.screen else None
            count = prepare(args.instance, args.study, args.holdout_manifest, screens=screens)
        except (ValueError, OSError, sqlite3.Error) as error:
            cli.error(str(error))
        print(f'Prepared {count} inspection sets.')
    elif args.cmd=='serve':
        if not args.study.is_file(): cli.error('Prepare the study first.')
        create_app(args.study).run(host='127.0.0.1',port=args.port)
    elif args.cmd=='summary':
        try:
            truth = read_truth(args.truth) if args.truth else None
            print(json.dumps(summary(args.study, truth), indent=2))
        except ValueError as error:
            cli.error(str(error))
    else:
        export(args.study,sys.stdout)
