"""Label desk for PTI photos: component, condition, photo quality and damage boxes.

Model suggestions (from prefill_pti_labels.py) are shown but never saved as labels until a
reviewer confirms them. Labels feed both the test set and future detector / VLM training.

    truck-pti/.venv/bin/python training/pti_label_desk.py   ->  http://127.0.0.1:5070
"""
import argparse
from contextlib import closing
import csv
from datetime import datetime, timezone
import io
import json
import math
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory, session

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data/pti_nov23'
COMPONENTS = {
    'tires_wheels': 'Tires & wheels', 'body_panels': 'Body panels', 'lights_reflectors': 'Lights & reflectors',
    'mirrors_glass': 'Mirrors & glass', 'air_connections': 'Air connections', 'electrical': 'Electrical',
    'landing_gear': 'Landing gear', 'undercarriage': 'Undercarriage', 'overview': 'Whole truck / overview',
    'other': 'Other',
}
CONDITIONS = {'no_visible_issue': 'No visible issue', 'visible_defect': 'Visible defect',
              'unassessable': "Can't tell"}
QUALITY = {'good': 'Good', 'blurry': 'Blurry', 'too_dark': 'Too dark', 'glare': 'Glare / too bright',
           'too_far': 'Too far', 'cut_off': 'Cut off'}
DEFECTS = {
    'tire_tread_wear': 'Tire: tread / shoulder wear', 'tire_cracking': 'Tire: cracking / weathering',
    'tire_cut_chunk': 'Tire: cut or chunk', 'tire_bulge': 'Tire: bulge', 'tire_flat_low': 'Tire: flat / low',
    'wheel_damage': 'Wheel / rim / lug damage', 'body_scratch': 'Body: scratch / scuff', 'body_dent': 'Body: dent',
    'body_hole_tear': 'Body: hole / tear', 'rust': 'Rust / corrosion', 'light_broken': 'Light: broken / out',
    'leak': 'Fluid leak', 'loose_part': 'Loose / hanging part', 'other': 'Other defect',
}


def valid_box(box):
    return (isinstance(box, list) and len(box) == 4
            and all(isinstance(v, (int, float)) and math.isfinite(v) and 0 <= v <= 1 for v in box)
            and box[0] < box[2] and box[1] < box[3])


def clean(doc):
    """Validate a submitted label document; raise ValueError on anything unexpected."""
    if not isinstance(doc, dict):
        raise ValueError('Expected a JSON object.')
    component, condition, quality = doc.get('component'), doc.get('condition'), doc.get('quality')
    if component not in COMPONENTS or condition not in CONDITIONS or quality not in QUALITY:
        raise ValueError('Choose a component, condition and photo quality.')
    defects = doc.get('defects') or []
    if not isinstance(defects, list) or len(defects) > 20:
        raise ValueError('Too many defect boxes.')
    out = []
    for d in defects:
        if not isinstance(d, dict) or d.get('type') not in DEFECTS or not valid_box(d.get('box')):
            raise ValueError('Each box needs a defect type.')
        out.append(dict(type=d['type'], box=[round(v, 4) for v in d['box']]))
    if condition == 'visible_defect' and not out:
        raise ValueError('Draw at least one box around the defect, or choose another condition.')
    if condition != 'visible_defect' and out:
        raise ValueError('Boxes are only for photos marked "Visible defect".')
    notes = doc.get('notes') or ''
    reviewer = doc.get('reviewer') or ''
    if not isinstance(notes, str) or not isinstance(reviewer, str):
        raise ValueError('Invalid text field.')
    return dict(component=component, condition=condition, quality=quality, defects=out,
                notes=notes.strip()[:1000], reviewer=reviewer.strip()[:80])


def create_app(data=DATA, database=None):
    app = Flask(__name__, template_folder='label_desk', static_folder='label_desk/static')
    app.secret_key = secrets.token_bytes(32)
    app.config.update(MAX_CONTENT_LENGTH=64 * 1024, SESSION_COOKIE_SAMESITE='Strict',
                      SESSION_COOKIE_NAME='pti_label_desk')
    database = database or data / 'pti_labels_v1.sqlite3'
    with closing(sqlite3.connect(database)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS labels (photo TEXT PRIMARY KEY, document TEXT, saved_at TEXT)')
    with (data / 'review.csv').open(newline='') as f:
        rows = list(csv.DictReader(f))
    photos = [Path(r['image']).name for r in rows]
    originals = {Path(r['image']).name: Path(r['original_member']).name for r in rows}
    suggestions_file = data / 'model_suggestions.json'
    drafts_file = data / 'draft_labels_claude.json'

    def check(photo):
        if photo not in originals:
            abort(404)
        return photo

    def suggestions():
        try:
            return json.loads(suggestions_file.read_text())
        except (OSError, ValueError):
            return {}

    def drafts():
        try:
            return json.loads(drafts_file.read_text())['labels']
        except (OSError, ValueError, KeyError):
            return {}

    def labels(db):
        return {p: json.loads(d) for p, d in db.execute('SELECT photo, document FROM labels')}

    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/')
    def index():
        session.setdefault('csrf', secrets.token_hex(32))
        return render_template('pti_label.html', csrf=session['csrf'],
                               options=dict(components=COMPONENTS, conditions=CONDITIONS,
                                            quality=QUALITY, defects=DEFECTS))

    @app.get('/api/photos')
    def listing():
        with closing(sqlite3.connect(database)) as db:
            done = labels(db)
        hints = suggestions()
        return jsonify([dict(photo=p, original=originals[p], labeled=p in done,
                             condition=done.get(p, {}).get('condition'), suggested=p in hints) for p in photos])

    @app.get('/api/photos/<photo>')
    def detail(photo):
        check(photo)
        with closing(sqlite3.connect(database)) as db:
            row = db.execute('SELECT document FROM labels WHERE photo=?', (photo,)).fetchone()
        return jsonify(photo=photo, original=originals[photo], label=json.loads(row[0]) if row else None,
                       suggestion=suggestions().get(photo), draft=drafts().get(photo))

    @app.post('/api/photos/<photo>')
    def save(photo):
        check(photo)
        if not secrets.compare_digest(session.get('csrf', ''), request.headers.get('X-CSRF-Token', '')):
            abort(403)
        try:
            doc = clean(request.get_json(silent=True))
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('INSERT OR REPLACE INTO labels VALUES (?,?,?)',
                       (photo, json.dumps(doc), datetime.now(timezone.utc).isoformat()))
        return jsonify(ok=True)

    @app.get('/image/<photo>')
    def image(photo):
        check(photo)
        return send_from_directory(data / 'images', photo)

    @app.get('/export.json')
    def export_json():
        with closing(sqlite3.connect(database)) as db:
            done = labels(db)
        body = json.dumps(dict(schema='pti_labels_v1', options=dict(components=COMPONENTS, conditions=CONDITIONS,
                               quality=QUALITY, defects=DEFECTS),
                               photos=[dict(photo=p, original=originals[p], **done[p]) for p in photos if p in done]),
                          indent=1)
        return Response(body, mimetype='application/json',
                        headers={'Content-Disposition': 'attachment; filename=pti_labels_v1.json'})

    @app.get('/export.csv')
    def export_csv():
        with closing(sqlite3.connect(database)) as db:
            done = labels(db)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(['photo', 'original', 'component', 'condition', 'quality', 'defect_types', 'boxes', 'notes', 'reviewer'])
        for p in photos:
            if p in done:
                d = done[p]
                w.writerow([p, originals[p], d['component'], d['condition'], d['quality'],
                            ';'.join(x['type'] for x in d['defects']), len(d['defects']), d['notes'], d['reviewer']])
        return Response(buf.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename=pti_labels_v1.csv'})

    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=5070)
    args = parser.parse_args()
    create_app().run(host='127.0.0.1', port=args.port, debug=False)
