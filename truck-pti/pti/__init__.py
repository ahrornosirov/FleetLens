"""Local PTI review application with an optional experimental tire screen."""
import hashlib
import io
import json
import os
import secrets
import sqlite3
import subprocess
from threading import BoundedSemaphore
import uuid
import warnings
from datetime import date, datetime, timezone
from pathlib import Path

from flask import Flask, abort, g, jsonify, render_template, request, send_from_directory, session
from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError
from werkzeug.exceptions import HTTPException

from . import checklist, tire_check

COMPONENTS = {
    'tires_wheels': 'Tires and wheels',
    'body_panels': 'Body panels',
    'lights_reflectors': 'Lights and reflectors',
    'mirrors_glass': 'Mirrors and glass',
}
FINDINGS = {'unreviewed', 'no_visible_issue', 'possible_defect', 'recapture'}
SCHEMA = '''
CREATE TABLE IF NOT EXISTS inspections (
 id TEXT PRIMARY KEY, truck_id TEXT NOT NULL, inspection_date TEXT NOT NULL,
 created_at TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', reviewed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS photos (
 id TEXT PRIMARY KEY, inspection_id TEXT NOT NULL REFERENCES inspections(id),
 filename TEXT NOT NULL, original_name TEXT NOT NULL, digest TEXT NOT NULL,
 component TEXT NOT NULL DEFAULT '', finding TEXT NOT NULL DEFAULT 'unreviewed',
 notes TEXT NOT NULL DEFAULT '', quality TEXT NOT NULL,
 UNIQUE(inspection_id, digest)
);
CREATE TABLE IF NOT EXISTS inspection_checklists (
 inspection_id TEXT PRIMARY KEY REFERENCES inspections(id), profile TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS photo_views (
 photo_id TEXT PRIMARY KEY REFERENCES photos(id), view_key TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS view_requests (
 inspection_id TEXT NOT NULL REFERENCES inspections(id), view_key TEXT NOT NULL, instruction TEXT NOT NULL,
 PRIMARY KEY(inspection_id,view_key)
);
CREATE TABLE IF NOT EXISTS tire_checks (
 photo_id TEXT PRIMARY KEY REFERENCES photos(id), result TEXT NOT NULL
);
'''


def quality_checks(image):
    """Uncalibrated capture hints, never defect or roadworthiness predictions."""
    gray = ImageOps.grayscale(image)
    gray.thumbnail((512, 512))
    brightness = ImageStat.Stat(gray).mean[0]
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edges = edges.crop((2, 2, edges.width - 2, edges.height - 2)) if min(edges.size) > 4 else edges
    edge_variance = ImageStat.Stat(edges).var[0]
    flags = []
    if brightness < 45:
        flags.append('Low light')
    if brightness > 235:
        flags.append('Very bright')
    if min(image.size) < 480:
        flags.append('Low resolution')
    if edge_variance < 60:
        flags.append('Low detail — check focus')
    return {'flags': flags, 'brightness': round(brightness, 1),
            'edge_variance': round(edge_variance, 1), 'width': image.width,
            'height': image.height, 'method': 'uncalibrated capture heuristics'}


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    data_dir = Path(os.environ.get('PTI_DATA_DIR', Path(__file__).resolve().parent.parent / 'instance'))
    app.config.update(DATA_DIR=data_dir, MAX_CONTENT_LENGTH=40 * 1024 * 1024,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict')
    if test_config:
        app.config.update(test_config)
    data_dir = Path(app.config['DATA_DIR']).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    uploads = data_dir / 'uploads'
    uploads.mkdir(exist_ok=True)
    key_path = data_dir / '.session-key'
    if not key_path.exists():
        key_path.write_bytes(secrets.token_bytes(32))
        key_path.chmod(0o600)
    app.secret_key = key_path.read_bytes()
    model_slot = BoundedSemaphore(1)
    database = data_dir / 'pti.sqlite3'
    with sqlite3.connect(database) as conn:
        conn.executescript(SCHEMA)

    def db():
        if 'db' not in g:
            g.db = sqlite3.connect(database)
            g.db.row_factory = sqlite3.Row
            g.db.execute('PRAGMA foreign_keys = ON')
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if 'db' in g:
            g.db.close()

    @app.before_request
    def protect_mutations():
        if request.method in {'POST', 'PATCH', 'DELETE', 'PUT'}:
            expected = session.get('csrf')
            actual = request.headers.get('X-CSRF-Token', '')
            if not expected or not secrets.compare_digest(expected, actual):
                abort(403, 'Reload the page before making changes.')

    @app.after_request
    def response_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    def get_inspection(inspection_id):
        row = db().execute('SELECT * FROM inspections WHERE id=?', (inspection_id,)).fetchone()
        if row is None:
            abort(404, 'Inspection not found.')
        return dict(row)

    def report(inspection_id):
        result = get_inspection(inspection_id)
        photos = [dict(row) for row in db().execute(
            '''SELECT photos.*, COALESCE(photo_views.view_key,'') AS view_key, tire_checks.result AS tire_check FROM photos
               LEFT JOIN photo_views ON photo_views.photo_id=photos.id
               LEFT JOIN tire_checks ON tire_checks.photo_id=photos.id
               WHERE inspection_id=? ORDER BY photos.rowid''', (inspection_id,))]
        for photo in photos:
            photo['quality'] = json.loads(photo['quality'])
            if photo['tire_check']:
                photo['tire_check'] = json.loads(photo['tire_check'])
            photo['url'] = '/media/' + photo['filename']
        assigned = {photo['component'] for photo in photos}
        missing = [key for key in COMPONENTS if key not in assigned]
        pending = sum(p['finding'] == 'unreviewed' or not p['component'] for p in photos)
        needs_attention = bool(missing or any(p['quality']['flags'] or p['finding'] in {'possible_defect', 'recapture'} for p in photos))
        profile = db().execute('SELECT profile FROM inspection_checklists WHERE inspection_id=?', (inspection_id,)).fetchone()
        view_checklist = None
        if profile:
            requests = dict(db().execute('SELECT view_key,instruction FROM view_requests WHERE inspection_id=?', (inspection_id,)))
            view_checklist = checklist.summarize(photos, requests)
            needs_attention |= any(item['status'] != 'reviewed_view' for item in view_checklist['items'])
        tire_alerts = [dict(photo_id=p['id'], areas=[i for i,t in enumerate(p['tire_check']['tires'], 1)
                                                     if t['status']=='possible_damage'])
                       for p in photos if p['tire_check'] and any(t['status']=='possible_damage' for t in p['tire_check']['tires'])]
        result.update(view_checklist=view_checklist, tire_alerts=tire_alerts, photos=photos, missing_components=missing, pending_photos=pending,
                      status='reviewed' if result['reviewed'] else 'needs_review',
                      attention_required=bool(needs_attention or tire_alerts),
                      model_status='experimental_tire_screen' if any(p['tire_check'] for p in photos) else 'not_trained',
                      scope='Reviewer findings, photo quality hints, and optional experimental tire scores. A physical inspection establishes roadworthiness.',
                      coverage_scope=('Reviewer-assigned primary views on a provisional two-axle straight truck checklist.' if profile
                                      else 'Component groups only. Does not establish coverage of every tire, side, or required vehicle-specific view.'))
        return result

    def json_payload():
        payload = request.get_json()
        if not isinstance(payload, dict):
            abort(400, 'Expected a JSON object.')
        return payload

    def text_field(payload, key, limit, required=False):
        value = payload.get(key, '')
        if not isinstance(value, str) or len(value) > limit:
            abort(400, f'{key} must be text of at most {limit} characters.')
        value = value.strip()
        if required and not value:
            abort(400, f'{key} is required.')
        return value

    @app.get('/')
    def index():
        session.setdefault('csrf', secrets.token_hex(32))
        return render_template('index.html', csrf=session['csrf'])

    @app.get('/api/config')
    def config():
        return jsonify(components=COMPONENTS, checklist_profile=checklist.PROFILE, checklist_label=checklist.PROFILE_LABEL, tire_check_available=tire_check.available(),
                       model_status='experimental_tire_screen' if tire_check.available() else 'not_trained')

    @app.get('/api/inspections')
    def inspections():
        ids = db().execute('SELECT id FROM inspections ORDER BY created_at DESC').fetchall()
        return jsonify([report(row['id']) for row in ids])

    @app.post('/api/inspections')
    def create_inspection():
        payload = json_payload()
        truck_id = text_field(payload, 'truck_id', 80, True)
        inspection_date = text_field(payload, 'inspection_date', 10, True)
        try:
            date.fromisoformat(inspection_date)
        except ValueError:
            abort(400, 'Use a valid inspection date.')
        profile = text_field(payload, 'checklist_profile', 40)
        if profile not in ('', checklist.PROFILE):
            abort(400, 'Choose a supported photo checklist.')
        identifier = uuid.uuid4().hex
        db().execute('INSERT INTO inspections (id,truck_id,inspection_date,created_at) VALUES (?,?,?,?)',
                     (identifier, truck_id, inspection_date, datetime.now(timezone.utc).isoformat()))
        if profile:
            db().execute('INSERT INTO inspection_checklists VALUES (?,?)', (identifier, profile))
        db().commit()
        return jsonify(report(identifier)), 201

    @app.put('/api/inspections/<inspection_id>/checklist')
    def set_checklist(inspection_id):
        get_inspection(inspection_id)
        profile = text_field(json_payload(), 'profile', 40, True)
        if profile != checklist.PROFILE:
            abort(400, 'Choose a supported photo checklist.')
        inserted = db().execute('INSERT OR IGNORE INTO inspection_checklists VALUES (?,?)', (inspection_id, profile))
        if inserted.rowcount:
            db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (inspection_id,))
        db().commit()
        return jsonify(report(inspection_id))

    @app.put('/api/inspections/<inspection_id>/requests/<view_key>')
    def save_request(inspection_id, view_key):
        payload = json_payload()
        instruction = text_field(payload, 'instruction', 500)
        if 'instruction' not in payload or view_key not in checklist.VIEWS:
            abort(400, 'Choose a checklist view and provide a retake instruction.')
        db().execute('BEGIN IMMEDIATE')
        current = report(inspection_id)
        if not current['view_checklist']:
            abort(400, 'Apply the pilot checklist before recording a request.')
        item = next(i for i in current['view_checklist']['items'] if i['key'] == view_key)
        if instruction and item['status'] == 'reviewed_view':
            abort(400, 'This view has usable evidence. Mark an unusable photo for retake first.')
        if instruction != (item['instruction'] or ''):
            if instruction:
                db().execute('INSERT OR REPLACE INTO view_requests VALUES (?,?,?)', (inspection_id,view_key,instruction))
            else:
                db().execute('DELETE FROM view_requests WHERE inspection_id=? AND view_key=?', (inspection_id,view_key))
            db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (inspection_id,))
        db().commit()
        return jsonify(report(inspection_id))

    @app.get('/api/inspections/<inspection_id>')
    def inspection_detail(inspection_id):
        return jsonify(report(inspection_id))

    @app.post('/api/inspections/<inspection_id>/photos')
    def upload_photos(inspection_id):
        get_inspection(inspection_id)
        files = request.files.getlist('photos')
        if not files or len(files) > 30:
            abort(400, 'Choose between 1 and 30 JPEG, PNG or WebP photos.')
        prepared, rejected, duplicates = [], [], []
        known = {r[0] for r in db().execute('SELECT digest FROM photos WHERE inspection_id=?', (inspection_id,))}
        for file in files:
            name = Path(file.filename or 'photo').name[:200]
            try:
                raw = file.read(12 * 1024 * 1024 + 1)
                if len(raw) > 12 * 1024 * 1024:
                    raise ValueError('Photo exceeds 12 MB.')
                with warnings.catch_warnings():
                    warnings.simplefilter('error', Image.DecompressionBombWarning)
                    with Image.open(io.BytesIO(raw), formats=['JPEG', 'PNG', 'WEBP']) as opened:
                        if opened.width * opened.height > 30_000_000:
                            raise ValueError('Photo exceeds 30 megapixels.')
                        image = ImageOps.exif_transpose(opened).convert('RGB')
                        image.load()
                # Canonical pixel digest catches re-encoded identical images too.
                digest = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()
                if digest in known:
                    duplicates.append(name)
                    continue
                known.add(digest)
                quality = quality_checks(image)
                identifier = uuid.uuid4().hex
                filename = identifier + '.jpg'
                buffer = io.BytesIO()
                image.save(buffer, 'JPEG', quality=92)  # Derivative excludes EXIF/GPS.
                prepared.append((identifier, filename, name, digest, quality, buffer.getvalue()))
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
                rejected.append({'name': name, 'reason': str(error) or 'Unreadable photo.'})
        written = []
        try:
            for identifier, filename, name, digest, quality, data in prepared:
                path = uploads / filename
                path.write_bytes(data)
                written.append(path)
                db().execute('INSERT INTO photos (id,inspection_id,filename,original_name,digest,quality) VALUES (?,?,?,?,?,?)',
                             (identifier, inspection_id, filename, name, digest, json.dumps(quality)))
            if prepared:
                db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (inspection_id,))
            db().commit()
        except Exception:
            db().rollback()
            for path in written:
                path.unlink(missing_ok=True)
            raise
        return jsonify(inspection=report(inspection_id), added=len(prepared), rejected=rejected, duplicates=duplicates)

    @app.post('/api/photos/<photo_id>/tire-check')
    def run_tire_check(photo_id):
        row = db().execute('SELECT filename FROM photos WHERE id=?', (photo_id,)).fetchone()
        if row is None:
            abort(404, 'Photo not found.')
        existing = db().execute('SELECT result FROM tire_checks WHERE photo_id=?', (photo_id,)).fetchone()
        if existing:
            return jsonify(json.loads(existing['result']))
        if not tire_check.available():
            abort(503, 'The local tire model is unavailable. Continue with manual review.')
        if not model_slot.acquire(blocking=False):
            abort(503, 'A tire check is already running. Try again when it finishes.')
        try:
            result = tire_check.analyze(uploads / row['filename'])
            db().execute('INSERT OR REPLACE INTO tire_checks (photo_id,result) VALUES (?,?)',
                         (photo_id, json.dumps(result)))
            db().commit()
            return jsonify(result)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as error:
            app.logger.warning('Tire check failed for photo %s (%s)', photo_id, type(error).__name__)
            abort(503, 'The tire check could not finish. Review the photo or try again.')
        finally:
            model_slot.release()

    @app.patch('/api/photos/<photo_id>')
    def update_photo(photo_id):
        row = db().execute('SELECT * FROM photos WHERE id=?', (photo_id,)).fetchone()
        if row is None:
            abort(404, 'Photo not found.')
        payload = json_payload()
        component = text_field(payload, 'component', 40)
        finding = text_field(payload, 'finding', 40, True)
        notes = text_field(payload, 'notes', 2000)
        if component not in {'', *COMPONENTS} or finding not in FINDINGS:
            abort(400, 'Choose a supported component and finding.')
        if 'view_key' in payload:
            view_key = text_field(payload, 'view_key', 40)
            if view_key:
                profile = db().execute('SELECT profile FROM inspection_checklists WHERE inspection_id=?', (row['inspection_id'],)).fetchone()
                if not profile or view_key not in checklist.VIEWS or checklist.VIEWS[view_key][1] != component:
                    abort(400, 'Choose a view that matches the component and inspection checklist.')
                db().execute('INSERT OR REPLACE INTO photo_views VALUES (?,?)', (photo_id,view_key))
            else:
                db().execute('DELETE FROM photo_views WHERE photo_id=?', (photo_id,))
        elif component != row['component']:
            db().execute('DELETE FROM photo_views WHERE photo_id=?', (photo_id,))
        db().execute('UPDATE photos SET component=?,finding=?,notes=? WHERE id=?', (component, finding, notes, photo_id))
        db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (row['inspection_id'],))
        db().commit()
        return jsonify(report(row['inspection_id']))

    @app.patch('/api/inspections/<inspection_id>')
    def update_inspection(inspection_id):
        current = report(inspection_id)
        payload = json_payload()
        notes = text_field(payload, 'notes', 5000)
        reviewed = payload.get('reviewed', False)
        if not isinstance(reviewed, bool):
            abort(400, 'reviewed must be true or false.')
        if reviewed and (not current['photos'] or current['pending_photos']):
            abort(400, 'Assign a component and finding to every photo before completing review.')
        db().execute('UPDATE inspections SET notes=?,reviewed=? WHERE id=?', (notes, reviewed, inspection_id))
        db().commit()
        return jsonify(report(inspection_id))

    @app.get('/api/inspections/<inspection_id>/export')
    def export(inspection_id):
        response = jsonify(report(inspection_id))
        response.headers['Content-Disposition'] = f'attachment; filename="pti-{inspection_id[:8]}.json"'
        return response

    @app.get('/media/<filename>')
    def media(filename):
        if not db().execute('SELECT id FROM photos WHERE filename=?', (filename,)).fetchone():
            abort(404)
        return send_from_directory(uploads, filename)

    return app
