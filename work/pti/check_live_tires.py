import io
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from pti import create_app

with TemporaryDirectory() as location:
    client = create_app({'TESTING': True, 'DATA_DIR': location}).test_client()
    assert client.get('/api/config').json['tire_check_available']
    home = client.get('/').text
    token = re.search(r'name="csrf-token" content="([^"]+)"', home)[1]
    headers = {'X-CSRF-Token': token}
    case = client.post('/api/inspections', headers=headers,
                       json={'truck_id':'QA', 'inspection_date':'2026-11-23'}).json
    base = '/api/inspections/' + case['id']
    buffer = io.BytesIO()
    Image.new('RGB', (640, 640), '#222222').save(buffer, 'PNG')
    buffer.seek(0)
    image = Path('../training/data/pti_nov23/images/pti_104.png')
    with image.open('rb') as source:
        uploaded = client.post(base + '/photos', headers=headers,
                               data={'photos': [(source, 'wheel.png'), (buffer, 'blank.png')]})
    assert uploaded.json['added'] == 2
    wheel, blank = uploaded.json['inspection']['photos']
    for photo in (wheel, blank):
        client.patch('/api/photos/' + photo['id'], headers=headers, json={'component':'tires_wheels', 'finding':'unreviewed'})
    route = '/api/photos/' + wheel['id'] + '/tire-check'
    assert client.post(route).status_code == 403
    scored = client.post(route, headers=headers)
    assert scored.status_code == 200, scored.json
    print('Wheel photo:', scored.json)
    assert any(tire['status'] == 'possible_damage' for tire in scored.json['tires'])
    assert client.post(route, headers=headers).json == scored.json
    abstained = client.post('/api/photos/' + blank['id'] + '/tire-check', headers=headers)
    print('Unusable photo:', abstained.json)
    assert abstained.status_code == 200 and abstained.json['status'] == 'insufficient'
    assert all(tire['score'] is None for tire in abstained.json['tires'])
    result = client.get(base + '/export').json
    assert result['photos'][0]['tire_check'] == scored.json
    assert result['photos'][0]['finding'] == 'unreviewed'
    updated = client.patch('/api/photos/' + wheel['id'], headers=headers, json={
        'component':'tires_wheels', 'finding':'possible_defect', 'notes':'QA reviewer finding'
    })
    assert updated.json['photos'][0]['tire_check'] == scored.json
    reopened = create_app({'TESTING':True,'DATA_DIR':location}).test_client().get(base + '/export').json
    assert reopened['photos'][0]['finding'] == 'possible_defect'
    assert reopened['photos'][0]['tire_check'] == scored.json
    print('Verified abstention, saved results, export, reviewer independence, and database reopen.')
