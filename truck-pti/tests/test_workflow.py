import io
import re
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from pti import create_app


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='.')
        self.app = create_app({'TESTING': True, 'DATA_DIR': Path(self.temp.name)})
        self.client = self.app.test_client()
        html = self.client.get('/').text
        token = re.search(r'name="csrf-token" content="([^"]+)"', html)[1]
        self.headers = {'X-CSRF-Token': token}
        r = self.client.post('/api/inspections', json={'truck_id': 'TRK-104', 'inspection_date': '2026-11-03'}, headers=self.headers)
        self.assertEqual(r.status_code, 201)
        self.id = r.json['id']

    def tearDown(self):
        self.temp.cleanup()

    def image(self, color='gray', size=(600, 600)):
        buffer = io.BytesIO()
        image = Image.new('RGB', size, color)
        exif = Image.Exif(); exif[270] = 'private metadata'
        image.save(buffer, 'JPEG', exif=exif)
        buffer.seek(0)
        return buffer

    def upload(self, buffer=None, name='tire.jpg'):
        return self.client.post(f'/api/inspections/{self.id}/photos', data={'photos': (buffer or self.image(), name)}, headers=self.headers)

    def test_review_persistence_export_and_invalidation(self):
        result = self.upload().json
        self.assertEqual(result['added'], 1)
        photo = result['inspection']['photos'][0]
        stored = self.client.get(photo['url'])
        self.assertEqual(stored.status_code, 200)
        with Image.open(io.BytesIO(stored.data)) as image:
            self.assertFalse(image.getexif())
        stored.close()
        blocked = self.client.patch(f'/api/inspections/{self.id}', json={'reviewed': True}, headers=self.headers)
        self.assertEqual(blocked.status_code, 400)
        update = self.client.patch('/api/photos/' + photo['id'], json={'component': 'tires_wheels', 'finding': 'possible_defect', 'notes': 'Visible cut requires technician review'}, headers=self.headers)
        self.assertEqual(update.status_code, 200)
        done = self.client.patch(f'/api/inspections/{self.id}', json={'reviewed': True, 'notes': 'Request missing views'}, headers=self.headers)
        self.assertEqual(done.json['status'], 'reviewed')
        self.assertEqual(len(done.json['missing_components']), 3)
        # Reopen a separate application against the same database.
        other = create_app({'TESTING': True, 'DATA_DIR': Path(self.temp.name)}).test_client()
        exported = other.get(f'/api/inspections/{self.id}/export')
        self.assertEqual(exported.json['notes'], 'Request missing views')
        self.assertEqual(exported.json['model_status'], 'not_trained')
        self.assertIn('attachment;', exported.headers['Content-Disposition'])
        self.upload(self.image('red'))
        self.assertEqual(self.client.get(f'/api/inspections/{self.id}').json['status'], 'needs_review')

    def test_duplicate_and_invalid_upload(self):
        self.upload()
        self.assertEqual(self.upload(name='different.jpg').json['duplicates'], ['different.jpg'])
        result = self.upload(io.BytesIO(b'not an image'), '../../bad.exe')
        self.assertEqual(result.json['added'], 0)
        self.assertEqual(len(result.json['rejected']), 1)
        self.assertEqual(len(self.client.get(f'/api/inspections/{self.id}').json['photos']), 1)
        oversized = self.upload(io.BytesIO(b'x' * (12 * 1024 * 1024 + 1)))
        self.assertEqual(oversized.json['added'], 0)

    def test_validation_and_csrf(self):
        self.assertEqual(self.client.post('/api/inspections', json={}).status_code, 403)
        self.assertEqual(self.client.post('/api/inspections', json=['invalid'], headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post('/api/inspections', json={'truck_id': 'x', 'inspection_date': 'invalid'}, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.get('/api/inspections/missing').status_code, 404)
        self.assertEqual(self.client.get('/media/missing.jpg').status_code, 404)
        photo = self.upload().json['inspection']['photos'][0]
        self.assertEqual(self.client.patch('/api/photos/' + photo['id'], json={'component': 'engine', 'finding': 'pass'}, headers=self.headers).status_code, 400)

    def test_checklist_request_survives_export_and_tracks_retake(self):
        url = f'/api/inspections/{self.id}'
        item = 'left_front_tire'
        request_url = f'{url}/requests/{item}'
        def view(report):
            return next(v for v in report['view_checklist']['items'] if v['key'] == item)

        self.assertIsNone(self.client.get(url).json['view_checklist'])
        setup = self.client.put(url+'/checklist', json={'profile':'two_axle_straight_v1'}, headers=self.headers)
        self.assertEqual(len(setup.json['view_checklist']['items']), 10)
        self.assertEqual(view(setup.json)['status'], 'missing')
        self.assertEqual(self.client.put(request_url, json={'instruction':'Closer left-front view'}).status_code, 403)
        request = self.client.put(request_url, json={'instruction':'Closer left-front view'}, headers=self.headers)
        self.assertEqual(view(request.json)['request_status'], 'open')
        photo = self.upload().json['inspection']['photos'][0]
        patch = dict(component='tires_wheels', view_key=item, finding='recapture')
        endpoint = '/api/photos/'+photo['id']
        self.assertEqual(view(self.client.patch(endpoint,json=patch,headers=self.headers).json)['status'],'retake')
        self.assertEqual(self.client.patch(endpoint,json=dict(patch,component='body_panels'),headers=self.headers).status_code,400)
        self.client.patch(endpoint,json=dict(patch,finding='no_visible_issue'),headers=self.headers)
        exported = self.client.get(url+'/export').json
        self.assertEqual(view(exported)['photo_ids'], [photo['id']])
        self.assertEqual(view(exported)['request_status'], 'satisfied')
        self.assertEqual(view(exported)['instruction'], 'Closer left-front view')

    def test_quality_hints_and_coverage(self):
        first = self.upload(self.image('black', (200, 200))).json['inspection']['photos'][0]
        self.assertIn('Low light', first['quality']['flags'])
        self.assertIn('Low resolution', first['quality']['flags'])
        self.assertIn('Low detail — check focus', first['quality']['flags'])
        for component, color in zip(['tires_wheels', 'body_panels', 'lights_reflectors', 'mirrors_glass'], ['red', 'green', 'blue', 'white']):
            photo = self.upload(self.image(color)).json['inspection']['photos'][-1]
            response = self.client.patch('/api/photos/' + photo['id'], json={'component': component, 'finding': 'no_visible_issue'}, headers=self.headers)
            self.assertEqual(response.status_code, 200)
        result = self.client.get(f'/api/inspections/{self.id}').json
        self.assertEqual(result['missing_components'], [])
        self.assertEqual(result['pending_photos'], 1)
        self.assertEqual(result['status'], 'needs_review')


if __name__ == '__main__':
    unittest.main()
