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
from contextlib import closing
from pathlib import Path

from flask import Flask, abort, g, jsonify, render_template, request, send_from_directory, session
from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError
from werkzeug.exceptions import HTTPException

from . import automatic, body_check, checklist, maintenance, tire_check

COMPONENTS = {
    'tires_wheels': 'Tires and wheels',
    'body_panels': 'Body panels',
    'lights_reflectors': 'Lights and reflectors',
    'mirrors_glass': 'Mirrors and glass',
}
CORE_COMPONENTS = tuple(COMPONENTS)
COMPONENTS.update(air_connections='Trailer air connections', electrical='Trailer electrical socket',
                  landing_gear='Trailer landing gear')
FINDINGS = {'unreviewed', 'no_visible_issue', 'possible_defect', 'recapture', 'unassessable'}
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
CREATE TABLE IF NOT EXISTS auto_checks (
 photo_id TEXT PRIMARY KEY REFERENCES photos(id), state TEXT NOT NULL, suggestion TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS photo_observations (
 photo_id TEXT PRIMARY KEY REFERENCES photos(id), state TEXT NOT NULL, result TEXT
);
CREATE TABLE IF NOT EXISTS body_checks (
 photo_id TEXT PRIMARY KEY REFERENCES photos(id), result TEXT NOT NULL
);
'''


def quality_checks(image):
    """Capture hints, never defect or roadworthiness predictions.

    Cutoffs were set on 126 labeled November field photos (dark night shots, hazy/glare
    lenses, soft focus); they flag about half of the poor photos and a few good night shots.
    """
    rgb = image.convert('RGB')
    rgb.thumbnail((512, 512))
    gray = ImageOps.grayscale(rgb)
    stats = ImageStat.Stat(gray)
    brightness = stats.mean[0]
    histogram = gray.histogram()
    dark_share = sum(histogram[:40]) / max(1, sum(histogram))
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edges = edges.crop((2, 2, edges.width - 2, edges.height - 2)) if min(edges.size) > 4 else edges
    edge_variance = ImageStat.Stat(edges).var[0]
    sharpness = ImageStat.Stat(gray.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], 1, 128))).var[0]
    red, green, blue = rgb.split()
    haze = ImageStat.Stat(ImageChops.darker(red, ImageChops.darker(green, blue)).filter(ImageFilter.MinFilter(15))).mean[0]
    flags = []
    if brightness < 45 or (brightness < 70 and dark_share >= .4):
        flags.append('Low light')
    if brightness > 235:
        flags.append('Very bright')
    if haze >= 100 and sharpness < 420 and stats.stddev[0] <= 60:
        flags.append('Hazy or glare — wipe the lens or change angle')
    if min(image.size) < 480:
        flags.append('Low resolution')
    if edge_variance < 60 or sharpness < 250:
        flags.append('Low detail — check focus')
    return {'flags': flags, 'brightness': round(brightness, 1), 'dark_share': round(dark_share, 3),
            'edge_variance': round(edge_variance, 1), 'sharpness': round(sharpness, 1), 'haze': round(haze, 1),
            'width': image.width, 'height': image.height, 'method': 'capture heuristics tuned on 126 field photos'}


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    data_dir = Path(os.environ.get('PTI_DATA_DIR', Path(__file__).resolve().parent.parent / 'instance'))
    app.config.update(DATA_DIR=data_dir, MAX_CONTENT_LENGTH=40 * 1024 * 1024,
                      AUTO_ANALYZE=False, VISION_PORT=None, RESUME_UNASSIGNED=False, PAIRED_VIEWS=False, TIRE_V2=False, SCRATCH_V2=False, SHOWCASE=False, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict')
    if test_config:
        app.config.update(test_config)
    # Ports share browser cookies. Keep the different local workspaces independent.
    if 'SESSION_COOKIE_NAME' not in (test_config or {}):
        app.config['SESSION_COOKIE_NAME'] = 'pti_' + hashlib.sha256(
            str(Path(app.config['DATA_DIR']).resolve()).encode()).hexdigest()[:12]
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
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executescript(SCHEMA)
        if app.config['AUTO_ANALYZE'] and app.config['RESUME_UNASSIGNED']:
            conn.execute("""INSERT OR IGNORE INTO auto_checks(photo_id,state)
                SELECT p.id,'queued' FROM photos p JOIN inspections i ON i.id=p.inspection_id
                WHERE p.component='' AND p.finding='unreviewed' AND p.notes='' AND i.reviewed=0
                AND NOT EXISTS (SELECT 1 FROM photo_views WHERE photo_id=p.id)
                AND NOT EXISTS (SELECT 1 FROM body_checks WHERE photo_id=p.id)
                AND NOT EXISTS (SELECT 1 FROM tire_checks WHERE photo_id=p.id)""")
    if app.config['AUTO_ANALYZE']:
        queue = automatic.PhotoQueue(app,database,uploads,model_slot,COMPONENTS)
        app.extensions['photo_queue'] = queue
        queue.start()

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
            '''SELECT photos.*, auto_checks.state AS auto_state, auto_checks.suggestion AS auto_component,
                      photo_observations.state AS vision_state, photo_observations.result AS vision_observation,
                      COALESCE(photo_views.view_key,'') AS view_key, CASE WHEN photos.component='tires_wheels' THEN tire_checks.result END AS tire_check,
                      CASE WHEN photos.component='body_panels' THEN body_checks.result END AS body_check
               FROM photos
               LEFT JOIN photo_views ON photo_views.photo_id=photos.id
               LEFT JOIN auto_checks ON auto_checks.photo_id=photos.id
               LEFT JOIN photo_observations ON photo_observations.photo_id=photos.id
               LEFT JOIN tire_checks ON tire_checks.photo_id=photos.id
               LEFT JOIN body_checks ON body_checks.photo_id=photos.id
               WHERE inspection_id=? ORDER BY photos.rowid''', (inspection_id,))]
        for photo in photos:
            photo['quality'] = json.loads(photo['quality'])
            if photo['tire_check']:
                photo['tire_check'] = json.loads(photo['tire_check'])
            if photo['body_check']:
                photo['body_check'] = json.loads(photo['body_check'])
            if photo['vision_observation']:
                photo['vision_observation'] = json.loads(photo['vision_observation'])
            if photo['vision_state'] == 'queued' and not app.config['VISION_PORT']:
                photo['vision_state'] = 'paused'
            photo['url'] = '/media/' + photo['filename']
        assigned = {photo['component'] for photo in photos if photo['auto_state'] in (None,'reviewer')}
        missing = [key for key in CORE_COMPONENTS if key not in assigned]
        pending = sum(p['finding'] == 'unreviewed' or not p['component'] for p in photos)
        needs_attention = bool(missing or any(p['quality']['flags'] or p['finding'] in {'possible_defect', 'recapture', 'unassessable'} for p in photos))
        profile = db().execute('SELECT profile FROM inspection_checklists WHERE inspection_id=?', (inspection_id,)).fetchone()
        view_checklist = None
        if profile:
            requests = dict(db().execute('SELECT view_key,instruction FROM view_requests WHERE inspection_id=?', (inspection_id,)))
            view_checklist = checklist.summarize(photos, requests, profile['profile'])
            needs_attention |= any(item['status'] != 'reviewed_view' for item in view_checklist['items'])
        tire_alerts = [dict(photo_id=p['id'], areas=[i for i,t in enumerate(p['tire_check']['tires'], 1)
                                                     if t['status']=='possible_damage'])
                       for p in photos if p['tire_check'] and any(t['status']=='possible_damage' for t in p['tire_check']['tires'])]
        summary = maintenance.evidence_summary(photos, view_checklist, COMPONENTS)
        model_status = 'not_trained'
        if any(p['body_check'] for p in photos):
            model_status = 'experimental_body_screen'
        if any(p['tire_check'] for p in photos):
            model_status = 'experimental_tire_and_body_screen' if any(
                p['body_check'] for p in photos) else 'experimental_tire_screen'
        result.update(maintenance_report=summary, view_checklist=view_checklist, tire_alerts=tire_alerts, photos=photos, missing_components=missing, pending_photos=pending,
                      status='reviewed' if result['reviewed'] else 'needs_review',
                      attention_required=bool(pending or needs_attention or summary['model_cue_photos'] or summary['insufficient_photos']),
                      model_status=model_status,
                      scope='Reviewer findings, photo quality hints, and optional experimental model cues. A physical inspection establishes roadworthiness.',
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
    @app.get('/review')
    def index():
        if app.config['AUTO_ANALYZE'] and request.path == '/':
            return driver()
        session.setdefault('csrf', secrets.token_hex(32))
        return render_template('index.html', csrf=session['csrf'])

    @app.get('/driver')
    @app.get('/driver/<inspection_id>')
    def driver(inspection_id=None):
        if not app.config['AUTO_ANALYZE']:
            abort(404)
        if inspection_id:
            get_inspection(inspection_id)
        session.setdefault('csrf',secrets.token_hex(32))
        return render_template('driver.html',csrf=session['csrf'],inspection_id=inspection_id or '')

    @app.get('/api/config')
    def config():
        available = tire_check.available(tire_v2=app.config['TIRE_V2'])
        return jsonify(auto_analyze=app.config['AUTO_ANALYZE'], vision_enabled=bool(app.config['VISION_PORT']), components=COMPONENTS, core_components=CORE_COMPONENTS, showcase=app.config['SHOWCASE'], checklist_profile=checklist.PROFILE, checklist_label=checklist.PROFILE_LABEL,
                       tire_check_available=available, tire_v2=app.config['TIRE_V2'],
                       body_check_available=body_check.available(), scratch_v2=app.config['SCRATCH_V2'],
                       model_status='experimental_tire_screen' if available else 'not_trained')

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
        if profile and profile not in checklist.PROFILES:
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
        if profile not in checklist.PROFILES:
            abort(400, 'Choose a supported photo checklist.')
        db().execute('BEGIN IMMEDIATE')
        current = db().execute('SELECT profile FROM inspection_checklists WHERE inspection_id=?',
                               (inspection_id,)).fetchone()
        if current and current['profile'] == checklist.PROFILE and profile == checklist.LEGACY_PROFILE:
            abort(400, 'This inspection already uses the updated checklist.')
        if not current or current['profile'] != profile:
            db().execute('INSERT OR REPLACE INTO inspection_checklists VALUES (?,?)', (inspection_id, profile))
            db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (inspection_id,))
        db().commit()
        return jsonify(report(inspection_id))

    @app.put('/api/inspections/<inspection_id>/requests/<view_key>')
    def save_request(inspection_id, view_key):
        payload = json_payload()
        instruction = text_field(payload, 'instruction', 500)
        if 'instruction' not in payload:
            abort(400, 'Choose a checklist view and provide a retake instruction.')
        db().execute('BEGIN IMMEDIATE')
        current = report(inspection_id)
        if not current['view_checklist']:
            abort(400, 'Apply the pilot checklist before recording a request.')
        item = next((i for i in current['view_checklist']['items'] if i['key'] == view_key), None)
        if not item:
            abort(400, 'Choose a view on the current checklist.')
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

    @app.post('/api/inspections/<inspection_id>/vision-check')
    def queue_observations(inspection_id):
        if not app.config['AUTO_ANALYZE'] or not app.config['VISION_PORT']:
            abort(503,'Local vision review is unavailable in this workspace.')
        get_inspection(inspection_id)
        db().execute("""INSERT INTO photo_observations (photo_id,state)
                        SELECT id,'queued' FROM photos WHERE inspection_id=?
                        ON CONFLICT(photo_id) DO UPDATE SET state='queued'
                        WHERE photo_observations.state='unavailable'""",(inspection_id,))
        db().commit()
        queue.start()
        return jsonify(report(inspection_id))

    @app.post('/api/driver/photos')
    @app.post('/api/inspections/<inspection_id>/photos')
    def upload_photos(inspection_id=None):
        if inspection_id is None:
            if not app.config['AUTO_ANALYZE']:
                abort(404)
            truck = text_field(request.form, 'truck_id', 80, required=True)
        else:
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
        if inspection_id is None and not prepared:
            return jsonify(error='No supported photos received.', rejected=rejected), 400
        written = []
        try:
            if inspection_id is None:
                inspection_id = uuid.uuid4().hex
                db().execute('INSERT INTO inspections (id,truck_id,inspection_date,created_at) VALUES (?,?,?,?)',
                             (inspection_id,truck,date.today().isoformat(),
                              datetime.now(timezone.utc).isoformat()))
            for identifier, filename, name, digest, quality, data in prepared:
                path = uploads / filename
                path.write_bytes(data)
                written.append(path)
                db().execute('INSERT INTO photos (id,inspection_id,filename,original_name,digest,quality) VALUES (?,?,?,?,?,?)',
                             (identifier, inspection_id, filename, name, digest, json.dumps(quality)))
                if app.config['AUTO_ANALYZE']:
                    db().execute("INSERT INTO auto_checks (photo_id,state) VALUES (?,'queued')",(identifier,))
                    if app.config['VISION_PORT']:
                        db().execute("INSERT INTO photo_observations (photo_id,state) VALUES (?,'queued')",(identifier,))
            if prepared:
                db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (inspection_id,))
            db().commit()
        except Exception:
            db().rollback()
            for path in written:
                path.unlink(missing_ok=True)
            raise
        if prepared and app.config['AUTO_ANALYZE']:
            queue.start()
        return jsonify(inspection=report(inspection_id), added=len(prepared), rejected=rejected, duplicates=duplicates)

    @app.post('/api/photos/<photo_id>/tire-check')
    def run_tire_check(photo_id):
        row = db().execute('SELECT filename,component,inspection_id FROM photos WHERE id=?', (photo_id,)).fetchone()
        if row is None:
            abort(404, 'Photo not found.')
        if row['component'] != 'tires_wheels':
            abort(400, 'Assign and save this photo as Tires and wheels first.')
        closeup = request.is_json and json_payload().get('confirm_single_tire_closeup') is True
        if closeup and (not app.config['TIRE_V2'] or row['component'] != 'tires_wheels'):
            abort(400, 'Close-up retry requires a saved tire photo in the v2 workspace.')
        existing = db().execute('SELECT result FROM tire_checks WHERE photo_id=?', (photo_id,)).fetchone()
        if existing:
            cached = json.loads(existing['result'])
            if (cached.get('model') == 'tire-paired-v2') != app.config['TIRE_V2']:
                abort(409, 'This inspection uses a different tire model. Open its original workspace.')
            if not closeup or cached.get('region_source') == 'reviewer_confirmed_closeup':
                return jsonify(cached)
            if cached['tires'] or cached['status'] != 'insufficient':
                abort(409, 'Retry only when the detector found no wheels.')
        elif closeup:
            abort(409, 'Run the wheel detector first.')
        if not tire_check.available(tire_v2=app.config['TIRE_V2']):
            abort(503, 'The local tire model is unavailable. Continue with manual review.')
        if not model_slot.acquire(blocking=False):
            abort(503, 'A tire check is already running. Try again when it finishes.')
        try:
            result = tire_check.analyze(uploads / row['filename'], paired=app.config['PAIRED_VIEWS'],
                                        tire_v2=app.config['TIRE_V2'], closeup=closeup)
            db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (row['inspection_id'],))
            db().execute('INSERT OR REPLACE INTO tire_checks (photo_id,result) VALUES (?,?)',
                         (photo_id, json.dumps(result)))
            db().commit()
            return jsonify(result)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as error:
            app.logger.warning('Tire check failed for photo %s (%s)', photo_id, type(error).__name__)
            abort(503, 'The tire check could not finish. Review the photo or try again.')
        finally:
            model_slot.release()

    @app.post('/api/photos/<photo_id>/body-check')
    def run_body_check(photo_id):
        row = db().execute('SELECT filename, component, inspection_id FROM photos WHERE id=?', (photo_id,)).fetchone()
        if row is None:
            abort(404, 'Photo not found.')
        if row['component'] != 'body_panels':
            abort(400, 'Assign and save this photo as Body panels first.')
        if not model_slot.acquire(blocking=False):
            abort(503, 'A photo check is already running. Try again when it finishes.')
        try:
            existing = db().execute('SELECT result FROM body_checks WHERE photo_id=?', (photo_id,)).fetchone()
            if existing:
                saved = json.loads(existing['result'])
                if (saved.get('inference_method') == 'scratch_multiscale_v1') != app.config['SCRATCH_V2']:
                    abort(409, 'This inspection uses a different body check. Open its original workspace.')
                return jsonify(saved)
            if not body_check.available():
                abort(503, 'The local body model is unavailable. Continue with manual review.')
            result = body_check.analyze(uploads / row['filename'], paired=app.config['PAIRED_VIEWS'],
                                        scratch_v2=app.config['SCRATCH_V2'])
            db().execute('UPDATE inspections SET reviewed=0 WHERE id=?', (row['inspection_id'],))
            db().execute('INSERT INTO body_checks (photo_id,result) VALUES (?,?)', (photo_id, json.dumps(result)))
            db().commit()
            return jsonify(result)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError, AttributeError, TypeError) as error:
            app.logger.warning('Body check failed for photo %s (%s)', photo_id, type(error).__name__)
            abort(503, 'The body check could not finish. Review the photo or try again.')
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
                views = checklist.PROFILES[profile['profile']] if profile else {}
                if view_key not in views or views[view_key][1] != component:
                    abort(400, 'Choose a view that matches the component and inspection checklist.')
                db().execute('INSERT OR REPLACE INTO photo_views VALUES (?,?)', (photo_id,view_key))
            else:
                db().execute('DELETE FROM photo_views WHERE photo_id=?', (photo_id,))
        elif component != row['component']:
            db().execute('DELETE FROM photo_views WHERE photo_id=?', (photo_id,))
        db().execute("UPDATE auto_checks SET state='reviewer' WHERE photo_id=?",(photo_id,))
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
