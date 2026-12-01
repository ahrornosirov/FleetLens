"""Serve the team's independent ten-photo fleet labeling exercise locally."""
from contextlib import closing
import json
import sqlite3

from flask import Flask, render_template
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from fleet_label_desk import DATA, create_app

REVIEWERS = ('230085', '221297', '230033')
# Development photos only. Keep this exercise out of final fleet test metrics.
PHOTO_BATCH = tuple(f'pti_{number:03}.png' for number in (3, 4, 8, 21, 22, 26, 40, 49, 55, 63))


def compare_photo(documents):
    if len({doc['outcome'] for doc in documents}) > 1:
        return 'Discuss photo outcome'
    labels = [{r['id']: r['label'] for r in doc['regions'] if not r['id'].startswith('manual-')}
              for doc in documents]
    if any(row != labels[0] for row in labels):
        return 'Discuss suggested tire labels'
    if any(r['id'].startswith('manual-') for doc in documents for r in doc['regions']):
        return 'Compare hand-drawn regions on the original'
    return 'Same outcome and suggested tire labels'


def calibration_app(data=DATA, batch=PHOTO_BATCH):
    folder = data / 'tire_review_v1' / 'calibration_v1'
    folder.mkdir(exist_ok=True)
    app = Flask(__name__, template_folder='label_desk', static_folder='label_desk/static')
    databases = {student: folder / f'{student}.sqlite3' for student in REVIEWERS}
    desks = {f'/reviewer/{student}': create_app(data, path, photo_batch=batch, reviewer_id=student)
             for student, path in databases.items()}
    app.wsgi_app = DispatcherMiddleware(app.wsgi_app, desks)

    @app.get('/')
    def index():
        completed = {}
        for student, path in databases.items():
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
                records = {photo: json.loads(doc) for photo, doc in db.execute('SELECT photo,document FROM reviews')
                           if photo in batch}
            completed[student] = {photo: doc for photo, doc in records.items() if doc['outcome'] != 'pending'}
        progress = {student: len(records) for student, records in completed.items()}
        comparison = {}
        if all(count == len(batch) for count in progress.values()):
            comparison = {photo: compare_photo([records[photo] for records in completed.values()]) for photo in batch}
        return render_template('calibration.html', progress=progress, total=len(batch), comparison=comparison)

    return app


if __name__ == '__main__':
    calibration_app().run(host='127.0.0.1', port=5058)
