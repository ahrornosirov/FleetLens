from pathlib import Path
import re
from tempfile import TemporaryDirectory

from pti import create_app

with TemporaryDirectory() as location:
    app = create_app({'DATA_DIR': location})
    client = app.test_client()
    token = re.search(r'name="csrf-token" content="([^"]+)"', client.get('/').text)[1]
    headers = {'X-CSRF-Token': token}
    record = client.post('/api/inspections', headers=headers,
                         json={'truck_id':'TIRE-PREVIEW', 'inspection_date':'2026-11-23'}).json
    image = Path('../training/data/pti_nov23/images/pti_104.png')
    with image.open('rb') as source:
        response = client.post('/api/inspections/' + record['id'] + '/photos', headers=headers,
                               data={'photos': (source, 'wheel-close-up.png')})
    assert response.json['added'] == 1
    app.run(host='127.0.0.1',port=5056)
