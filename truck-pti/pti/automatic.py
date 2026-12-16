"""Durable local photo queue. A reviewer edit always takes precedence over an inference."""
from contextlib import closing
import json
import math
import sqlite3
import threading

from . import body_check, tire_check, vision

ROUTER = tire_check.TRAINING/'route_photo.py'
SUPPORTED = {'tires_wheels', 'body_panels'}


def choose_component(scores, components):
    if set(scores) != set(components) | {'other'} or any(
            not isinstance(v,(float,int)) or not math.isfinite(v) or abs(v)>1 for v in scores.values()):
        raise ValueError('Invalid routing scores')
    first, second = sorted(scores, key=scores.get, reverse=True)[:2]
    # Broad exterior photos can include a wheel. Abstain more often on competing
    # unsupported views, where an unrelated damage check would be misleading.
    margin = .005 if {first,second} == SUPPORTED else .010
    if first == 'other' or scores[first]<.26 or scores[first]-scores[second]<margin:
        return ''
    return first


def analyze(path, quality, config, components):
    if (quality['brightness'] < 15 or quality['brightness'] > 248
            or min(quality['width'], quality['height']) < 160
            or quality['edge_variance'] < 5):
        return '', 'retake', None
    scores = tire_check.run_analysis(ROUTER, path)
    component = choose_component(scores, components)
    if component not in SUPPORTED:
        return component, 'manual' if component else 'uncertain', None
    if component == 'body_panels':
        if not body_check.available():
            return component, 'unavailable', None
        result = body_check.analyze(path, paired=config['PAIRED_VIEWS'], scratch_v2=config['SCRATCH_V2'])
    else:
        if not tire_check.available(tire_v2=config['TIRE_V2']):
            return component, 'unavailable', None
        result = tire_check.analyze(path, paired=config['PAIRED_VIEWS'], tire_v2=config['TIRE_V2'])
    return component, 'analyzed', result


class PhotoQueue:
    """One worker per local server. Unfinished jobs survive a server restart."""
    def __init__(self, app, database, uploads, slot, components):
        self.app, self.database, self.uploads = app, database, uploads
        self.slot, self.components = slot, components
        self.lock = threading.Lock()
        self.worker = None

    def start(self):
        with self.lock:
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self.drain, daemon=True, name='fleetlens-analysis')
                self.worker.start()

    def drain(self):
        with closing(sqlite3.connect(self.database,timeout=20)) as db:
            db.row_factory = sqlite3.Row
            while True:
                with self.lock:
                    row = db.execute("""SELECT p.* FROM photos p JOIN auto_checks a ON p.id=a.photo_id
                                      WHERE a.state='queued' ORDER BY p.rowid LIMIT 1""").fetchone()
                    context_photo = None
                    if row is None and self.app.config.get('VISION_PORT'):
                        context_photo = db.execute("""SELECT p.id,p.filename FROM photos p
                            JOIN photo_observations o ON p.id=o.photo_id
                            WHERE o.state='queued' ORDER BY p.rowid LIMIT 1""").fetchone()
                    if row is None and context_photo is None:
                        self.worker = None
                        return
                if context_photo is not None:
                    self.observe(db, context_photo)
                    continue
                try:
                    with self.slot:
                        component, state, result = analyze(self.uploads/row['filename'], json.loads(row['quality']),
                                                           self.app.config, self.components)
                except Exception as exc:
                    self.app.logger.warning('Automatic check failed for %s (%s)', row['id'],type(exc).__name__)
                    component, state, result = '', 'unavailable', None
                with db:
                    # Claim only if nobody edited the photo while the model ran.
                    updated = db.execute("""UPDATE auto_checks SET state=?, suggestion=?
                        WHERE photo_id=? AND state='queued' AND EXISTS (
                        SELECT 1 FROM photos p WHERE p.id=photo_id AND p.component=''
                        AND p.finding='unreviewed' AND p.notes='')""", (state,component,row['id']))
                    if not updated.rowcount:
                        db.execute("UPDATE auto_checks SET state='reviewer' WHERE photo_id=? AND state='queued'",(row['id'],))
                        continue
                    if component:
                        db.execute('UPDATE photos SET component=? WHERE id=?',(component,row['id']))
                    if result is not None:
                        table = 'body_checks' if component == 'body_panels' else 'tire_checks'
                        db.execute(f'INSERT OR REPLACE INTO {table} VALUES (?,?)',(row['id'],json.dumps(result,allow_nan=False)))

    def observe(self, db, photo):
        try:
            result = vision.analyze(self.uploads/photo['filename'], self.app.config['VISION_PORT'])
            state = 'complete'
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.app.logger.warning('Vision observation failed for %s (%s: %s)', photo['id'],type(exc).__name__,exc)
            result, state = None, 'unavailable'
        with db:
            db.execute("""UPDATE photo_observations SET state=?, result=?
                          WHERE photo_id=? AND state='queued'""",
                       (state,json.dumps(result) if result else None,photo['id']))
        if result:
            self.rescue(db, photo, result.get('component'))

    def rescue(self, db, photo, component):
        """When CLIP abstained, use the vision model's component: run the detector for a tire or
        panel, otherwise label the photo and leave it for manual fleet review."""
        if component not in self.components:
            return
        row = db.execute("""SELECT 1 FROM auto_checks a JOIN photos p ON p.id=a.photo_id
            WHERE a.photo_id=? AND a.state='uncertain' AND p.component='' AND p.finding='unreviewed'
            AND p.notes=''""", (photo['id'],)).fetchone()
        if row is None:
            return
        # Only the tire detector is trusted on a photo the router could not place; body
        # alerts there were mostly false on field photos, so such photos go to manual review.
        if component != 'tires_wheels':
            with db:
                db.execute("UPDATE auto_checks SET state='manual', suggestion=? WHERE photo_id=? AND state='uncertain'",
                           (component, photo['id']))
                db.execute("UPDATE photos SET component=? WHERE id=? AND component=''", (component, photo['id']))
            return
        config = self.app.config
        try:
            with self.slot:
                if component == 'body_panels':
                    if not body_check.available():
                        return
                    result = body_check.analyze(self.uploads/photo['filename'], paired=config['PAIRED_VIEWS'],
                                                scratch_v2=config['SCRATCH_V2'])
                else:
                    if not tire_check.available(tire_v2=config['TIRE_V2']):
                        return
                    result = tire_check.analyze(self.uploads/photo['filename'], paired=config['PAIRED_VIEWS'],
                                                tire_v2=config['TIRE_V2'])
        except Exception as exc:
            self.app.logger.warning('Rescue check failed for %s (%s)', photo['id'], type(exc).__name__)
            return
        with db:
            updated = db.execute("""UPDATE auto_checks SET state='analyzed', suggestion=? WHERE photo_id=?
                AND state='uncertain' AND EXISTS (SELECT 1 FROM photos p WHERE p.id=photo_id AND p.component=''
                AND p.finding='unreviewed' AND p.notes='')""", (component, photo['id']))
            if updated.rowcount:
                db.execute('UPDATE photos SET component=? WHERE id=?', (component, photo['id']))
                table = 'body_checks' if component == 'body_panels' else 'tire_checks'
                db.execute(f'INSERT OR REPLACE INTO {table} VALUES (?,?)',
                           (photo['id'], json.dumps(result, allow_nan=False)))
