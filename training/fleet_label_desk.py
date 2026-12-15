"""Local, score-blind annotation of the November PTI pilot."""
import argparse
from contextlib import closing
import csv
import io
import json
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory, session
from PIL import Image

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/pti_nov23'
LABELS = {'pending', 'visible_defect', 'no_visible_issue_in_view', 'unassessable'}
OUTCOMES = {'pending', 'tires_reviewed', 'no_tire_visible', 'unassessable'}
PHOTO_FIELDS = ('reviewer', 'truck_id', 'trailer_id', 'inspection_id')
REGION_FIELDS = ('physical_tire_id', 'visible_region', 'defect_type', 'defect_event_id', 'notes')


def create_app(data=DATA, database=None, *, photo_batch=None, reviewer_id=None):
    app = Flask(__name__, template_folder='label_desk', static_folder='label_desk/static')
    app.secret_key = secrets.token_bytes(32)
    app.config.update(MAX_CONTENT_LENGTH=256 * 1024, SESSION_COOKIE_SAMESITE='Strict',
                      SESSION_COOKIE_NAME=f'fleet_cal_{reviewer_id}' if reviewer_id else 'fleet_label_review')
    database = database or data / 'tire_review_v1/labels.sqlite3'
    with closing(sqlite3.connect(database)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS reviews (photo TEXT PRIMARY KEY, version INTEGER, document TEXT)')
    with (data / 'review.csv').open(newline='') as f:
        photos = [Path(row['image']).name for row in csv.DictReader(f)]
    if photo_batch is not None:
        if not photo_batch or not set(photo_batch).issubset(photos):
            raise ValueError('Calibration batch contains unknown photos or is empty.')
        photos = list(photo_batch)
    candidates = {p: [] for p in photos}
    with (data / 'tire_review_v1/review.csv').open(newline='') as f:
        for row in csv.DictReader(f):
            if row['source_photo'] not in candidates:
                continue
            candidates[row['source_photo']].append({
                'id': Path(row['crop']).stem, 'box': [int(row['crop_' + k]) for k in ('x1','y1','x2','y2')],
                'label': row['label'], 'physical_tire_id': row['physical_tire_id'],
                'visible_region': row['visible_region'], 'defect_type': row['defect_type'],
                'defect_event_id': row.get('defect_event_id',''), 'notes': row['reviewer_notes']})
    def original(photo):
        if photo not in candidates:
            abort(404)
        return data / 'images' / photo

    def load(photo, db):
        original(photo)
        row = db.execute('SELECT version, document FROM reviews WHERE photo=?', (photo,)).fetchone()
        if row:
            return dict(version=row[0], **json.loads(row[1]))
        return dict(dict.fromkeys(PHOTO_FIELDS,''), version=0, outcome='pending', regions=candidates[photo], reviewer=reviewer_id or '')

    @app.get('/')
    def index():
        session.setdefault('csrf', secrets.token_hex(32))
        with closing(sqlite3.connect(database)) as db, db:
            finished = {p for p, doc in db.execute('SELECT photo,document FROM reviews')
                        if json.loads(doc)['outcome'] != 'pending'}
        name = request.args.get('photo') or next((p for p in photos if p not in finished),photos[0])
        original(name)
        return render_template('review.html', photo=name, photos=photos, finished=finished, csrf=session['csrf'], reviewer_id=reviewer_id)

    @app.get('/image/<photo>')
    def media(photo):
        path = original(photo)
        return send_from_directory(path.parent, path.name)

    @app.get('/review/<photo>')
    def review(photo):
        with closing(sqlite3.connect(database)) as db, db:
            return jsonify(load(photo, db))

    @app.post('/review/<photo>')
    def save(photo):
        if not session.get('csrf') or not secrets.compare_digest(session['csrf'],request.headers.get('X-CSRF-Token','')):
            abort(403)
        path = original(photo)
        doc = request.get_json()
        if not isinstance(doc,dict):
            abort(400)
        def field(source,key):
            value = source.get(key,'')
            if not isinstance(value,str) or len(value)>1000:
                abort(400, 'Invalid text field.')
            return value.strip()
        clean = {k:field(doc,k) for k in PHOTO_FIELDS}
        if reviewer_id:
            clean['reviewer'] = reviewer_id
        outcome = doc.get('outcome')
        regions = doc.get('regions')
        if outcome not in OUTCOMES or not isinstance(regions,list) or len(regions)>200:
            abort(400,'Invalid review.')
        if outcome != 'pending' and not clean['reviewer']:
            abort(400,'Enter reviewer initials before completing a photo.')
        base = {r['id']:r['box'] for r in candidates[photo]}
        with Image.open(path) as im:
            w,h = im.size
        seen = set()
        clean.update(outcome=outcome,regions=[])
        for r in regions:
            if not isinstance(r,dict): abort(400)
            key,box,label = r.get('id'),r.get('box'),r.get('label')
            if not isinstance(key,str) or len(key)>100 or key in seen or label not in LABELS:
                abort(400,'Invalid or repeated region.')
            if key not in base and not key.startswith('manual-'):
                abort(400,'Unknown region.')
            if (not isinstance(box,list) or len(box)!=4 or any(type(x) is not int for x in box)
                or not (0<=box[0]<box[2]<=w and 0<=box[1]<box[3]<=h)
                or (key in base and box!=base[key])):
                abort(400,'Region lies outside the original image or differs from its candidate.')
            if outcome!='pending' and label=='pending':
                abort(400,'Label every region before completing a photo.')
            if outcome in ('no_tire_visible','unassessable') and label not in ('unassessable','pending'):
                abort(400,'The image outcome disagrees with a region finding.')
            damage_boxes = r.get('damage_boxes', [])
            if (not isinstance(damage_boxes, list) or len(damage_boxes) > 25
                    or (damage_boxes and label != 'visible_defect')):
                abort(400, 'Damage boxes belong to a region marked visible defect.')
            localized = []
            for damage in damage_boxes:
                if not isinstance(damage, dict):
                    abort(400, 'Invalid damage box.')
                coords = damage.get('box')
                if (not isinstance(coords, list) or len(coords) != 4
                        or any(type(value) is not int for value in coords)
                        or not (box[0] <= coords[0] < coords[2] <= box[2]
                                and box[1] <= coords[1] < coords[3] <= box[3])
                        or any(item['box'] == coords for item in localized)):
                    abort(400, 'Each unique damage box must fit inside its tire region.')
                localized.append(dict(box=coords, defect_event_id=field(damage, 'defect_event_id')))
            seen.add(key)
            clean['regions'].append(dict(id=key, box=box, label=label, damage_boxes=localized,
                                         **{k:field(r,k) for k in REGION_FIELDS}))
        if not base.keys()<=seen or (outcome=='tires_reviewed' and not regions):
            abort(400,'Keep all candidate regions and mark any additional tires.')
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            current = load(photo,db)['version']
            if doc.get('version')!=current:
                abort(409,'This photo changed in another tab. Reload before editing.')
            db.execute('INSERT OR REPLACE INTO reviews VALUES (?,?,?)',
                       (photo,current+1,json.dumps(clean)))
        return jsonify(version=current+1)

    @app.get('/export/<kind>.csv')
    def export(kind):
        if kind not in ('photos', 'regions', 'damage'): abort(404)
        fields = ['source_photo','outcome',*PHOTO_FIELDS]
        if kind=='regions':
            fields += ['region_id','origin','x1','y1','x2','y2','label',*REGION_FIELDS]
        if kind == 'damage':
            fields += ['region_id', 'physical_tire_id', 'class', 'x1', 'y1', 'x2', 'y2', 'defect_event_id']
        buf = io.StringIO(newline='')
        writer = csv.DictWriter(buf,fieldnames=fields)
        writer.writeheader()
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('BEGIN')
            for p in photos:
                doc = load(p,db)
                row = dict(source_photo=p,outcome=doc['outcome'],**{k:doc[k] for k in PHOTO_FIELDS})
                if kind=='photos':
                    writer.writerow(row)
                elif kind == 'regions':
                    for r in doc['regions']:
                        writer.writerow(dict(row,region_id=r['id'],origin='manual' if r['id'].startswith('manual-') else 'candidate',
                                             **dict(zip(('x1','y1','x2','y2'),r['box'])),label=r['label'],
                                             **{k:r.get(k,'') for k in REGION_FIELDS}))
                elif doc['outcome'] == 'tires_reviewed':
                    for region in doc['regions']:
                        for damage in region.get('damage_boxes', []):
                            writer.writerow({**row, 'region_id': region['id'],
                                             'physical_tire_id': region['physical_tire_id'],
                                             'class': 'tire_sidewall_cut_or_crack',
                                             **dict(zip(('x1', 'y1', 'x2', 'y2'), damage['box'])),
                                             'defect_event_id': damage['defect_event_id']})
        return Response(buf.getvalue(),mimetype='text/csv',headers={'Content-Disposition':f'attachment; filename=fleet-{kind}.csv'})
    return app


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=5057)
    args=parser.parse_args()
    create_app().run(host='127.0.0.1',port=args.port)
