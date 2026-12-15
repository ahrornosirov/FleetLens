"""Optional integration check against a real model run and its app-generated JPEGs."""
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest

from pti import create_app

TRAINING = Path(__file__).resolve().parents[2] / 'training'
REPLAY = TRAINING / 'runs/tire-paired-v2/app-replay.json'


@unittest.skipUnless(REPLAY.is_file(), 'Requires the paired v2 public replay')
class TireReplayTests(unittest.TestCase):
    def test_retry_matches_real_upload_and_export(self):
        run = json.loads(REPLAY.read_text())
        sample = next(p for p in run['photos'] if p['panel']=='commercial' and p['label']=='defective'
                      and 'retry_v2' in p and p['retry_v2']['state']=='alert')
        source = TRAINING / 'data/tire-condition-public'
        record = next(p for p in json.loads((source/'expansion-v1.json').read_text())
                      if p['sha256']==sample['sha256'])
        with tempfile.TemporaryDirectory() as folder:
            client = create_app(dict(DATA_DIR=folder, PAIRED_VIEWS=True, TIRE_V2=True, TESTING=True)).test_client()
            token = re.search(r'name="csrf-token" content="([^"]+)"',client.get('/').text)[1]
            headers = {'X-CSRF-Token':token}
            case = client.post('/api/inspections', headers=headers,
                               json=dict(truck_id='simulation',inspection_date='2000-01-01')).json['id']
            with (source/record['path']).open('rb') as image:
                upload = client.post(f'/api/inspections/{case}/photos',headers=headers,
                                     data={'photos':(image,'sample.jpg')})
            photo = upload.json['inspection']['photos'][0]
            saved = Path(folder)/'uploads'/photo['filename']
            self.assertEqual(hashlib.sha256(saved.read_bytes()).hexdigest(),sample['app_jpeg'])
            url = '/api/photos/'+photo['id']
            client.patch(url,headers=headers,json=dict(component='tires_wheels',finding='unreviewed'))
            first = client.post(url+'/tire-check',headers=headers)
            self.assertEqual(first.json['tires'],[])
            retry = client.post(url+'/tire-check',headers=headers,json=dict(confirm_single_tire_closeup=True))
            self.assertEqual(retry.json['tires'],sample['retry_v2']['boxes'])
            self.assertEqual(retry.json['artifact_hashes']['classifier'],run['hashes']['v2'])
            export = client.get('/api/inspections/'+case+'/export').json
            self.assertEqual(export['photos'][0]['tire_check'],retry.json)
            self.assertEqual(export['maintenance_report']['concerns'],0)
