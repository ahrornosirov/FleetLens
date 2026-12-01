"""Prepare and serve a local paired study of manual and tire-assisted review."""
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


def prepare(instance, output, manifest=None, seed=42):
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
                CREATE TABLE photos (id INTEGER PRIMARY KEY, case_id INTEGER, jpeg BLOB, flags TEXT, check_json TEXT);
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
            for i,(inspection_id,truck) in enumerate(ids):
                case = i+1
                out.execute('INSERT INTO cases VALUES (?,?,?)',(case,inspection_id,truck))
                rows = src.execute('''SELECT p.filename,p.original_name,p.digest,p.quality,t.result FROM photos p
                    LEFT JOIN tire_checks t ON p.id=t.photo_id WHERE p.inspection_id=? ORDER BY p.rowid''',(inspection_id,))
                for row in rows:
                    image = (instance/'uploads'/Path(row['filename']).name).read_bytes()
                    filehash = hashlib.sha256(image).hexdigest()
                    if selected and (row['digest'] in denied_hashes or filehash in denied_hashes
                                     or row['original_name'].casefold() in denied_names):
                        raise ValueError('A development photo occurs in the proposed holdout.')
                    if selected and (filehash in hashes or row['digest'] in hashes):
                        raise ValueError('Duplicate photo in the final study.')
                    hashes.update([filehash,row['digest']])
                    out.execute('INSERT INTO photos(case_id,jpeg,flags,check_json) VALUES(?,?,?,?)',
                                (case,image,json.dumps(json.loads(row['quality'])['flags']),row['result']))
                # Rotate the assisted partner each block. Every case goes to two people.
                pair = [assigned[i%3],assigned[(i+1+(i//3)%2)%3]]
                for reviewer,arm in zip(pair,ARMS):
                    out.execute('INSERT INTO tasks(case_id,reviewer,arm) VALUES(?,?,?)',(case,reviewer,arm))
        os.link(temp.name,output)
    return len(ids)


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
                for row in db.execute('SELECT id,flags,check_json FROM photos WHERE case_id=? ORDER BY id',(task['case_id'],)):
                    photo = {'id':row['id']}
                    if task['arm']=='assisted':
                        photo.update(flags=json.loads(row['flags']),check=json.loads(row['check_json']) if row['check_json'] else None)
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


def summary(database):
    with connect(database,True) as db:
        rows = db.execute('SELECT case_id,arm,seconds,decision FROM tasks ORDER BY case_id').fetchall()
        cohort = db.execute('SELECT cohort FROM settings').fetchone()[0]
    cases = {}
    for row in rows:
        if row['decision']:
            cases.setdefault(row['case_id'], {})[row['arm']] = row
    pairs = [pair for pair in cases.values() if len(pair)==2]
    report = {'cohort':cohort, 'assigned_reviews':len(rows),
              'completed_reviews':sum(row['decision'] is not None for row in rows), 'completed_pairs':len(pairs)}
    if pairs:
        for arm in ARMS:
            trials = [pair[arm] for pair in pairs]
            report[arm] = dict(median_active_seconds=round(median(row['seconds'] for row in trials),2),
                               retake_requests=sum('retake' in row['decision'] for row in trials),
                               defect_referrals=sum('possible_defect' in row['decision'] for row in trials))
        report['median_paired_seconds_saved'] = round(median(pair['manual']['seconds']-pair['assisted']['seconds'] for pair in pairs),2)
    return report


if __name__=='__main__':
    import sys
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest='cmd',required=True)
    prep=subs.add_parser('prepare')
    prep.add_argument('--instance',type=Path,default=APP_DATA)
    prep.add_argument('--holdout-manifest',type=Path)
    run=subs.add_parser('serve')
    run.add_argument('--port',type=int,default=5059)
    for parser in [prep,run,subs.add_parser('export'),subs.add_parser('summary')]:
        parser.add_argument('--study',type=Path,default=RUN)
    args=cli.parse_args()
    if args.cmd=='prepare':
        print(f'Prepared {prepare(args.instance,args.study,args.holdout_manifest)} inspection sets.')
    elif args.cmd=='serve':
        if not args.study.is_file(): cli.error('Prepare the study first.')
        create_app(args.study).run(host='127.0.0.1',port=args.port)
    elif args.cmd=='summary':
        print(json.dumps(summary(args.study),indent=2))
    else:
        export(args.study,sys.stdout)
