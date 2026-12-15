"""Upload evaluation photos in the application's own Python and JPEG environment."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'truck-pti'))
from pti import create_app


def prepare(instance, paths, verify):
    client = create_app({'TESTING': True, 'DATA_DIR': instance}).test_client()
    token = re.search(r'name="csrf-token" content="([^"]+)"', client.get('/').text)[1]
    headers = {'X-CSRF-Token': token}
    saved = []
    for path in paths:
        inspection = client.post('/api/inspections', json={'truck_id': 'EVAL', 'inspection_date': '2000-01-01'}, headers=headers)
        if inspection.status_code != 201:
            raise RuntimeError(inspection.text)
        with path.open('rb') as photo:
            upload = client.post(f"/api/inspections/{inspection.json['id']}/photos", data={'photos': (photo, path.name)}, headers=headers)
        if upload.status_code != 200 or upload.json['added'] != 1:
            raise RuntimeError(f'Cannot upload {path.name}: {upload.text}')
        record = upload.json['inspection']['photos'][0]
        row = {'filename': record['filename']}
        if verify:
            assigned = client.patch(f"/api/photos/{record['id']}", headers=headers,
                                    json={'component':'tires_wheels', 'finding':'unreviewed'})
            if assigned.status_code != 200:
                raise RuntimeError(assigned.text)
            live = client.post(f"/api/photos/{record['id']}/tire-check", headers=headers)
            if live.status_code != 200:
                raise RuntimeError(live.text)
            row['pilot'] = live.json
        saved.append(row)
    return saved


if __name__ == '__main__':
    request = json.load(sys.stdin)
    print(json.dumps(prepare(Path(request['instance']), map(Path, request['photos']), request['verify'])))
