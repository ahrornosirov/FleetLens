import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pti import body_check, create_app, tire_check
from pti.checklist import PROFILE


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

    def test_maintenance_report_upgrade_body_and_windshield(self):
        url = f'/api/inspections/{self.id}'
        self.client.put(url+'/checklist', json={'profile':'two_axle_straight_v1'}, headers=self.headers)
        body = self.upload(name='panel.jpg').json['inspection']['photos'][0]
        body_url = '/api/photos/'+body['id']
        body_finding = dict(component='body_panels', view_key='left_body', finding='possible_defect',
                            notes='Visible scuff for review')
        self.assertEqual(self.client.post(body_url+'/body-check', headers=self.headers).status_code, 400)
        self.assertEqual(self.client.patch(body_url, json=body_finding, headers=self.headers).status_code, 200)
        self.client.put(url+'/requests/front_lights', json={'instruction':'Send a front light view'}, headers=self.headers)
        updated = self.client.put(url+'/checklist', json={'profile':PROFILE}, headers=self.headers).json
        self.assertEqual(updated['photos'][0]['view_key'], 'left_body')
        self.assertEqual(len(updated['view_checklist']['items']), 11)
        self.assertIn('front_lights', [r['view_key'] for r in updated['maintenance_report']['follow_ups']])

        model = dict(status='completed', detections=[dict(kind='body_scratch', box=[.1,.1,.2,.2], confidence=.4)])
        with patch.object(body_check, 'available', return_value=True), patch.object(body_check, 'analyze', return_value=model) as analyze:
            self.assertEqual(self.client.post(body_url+'/body-check', headers=self.headers).json, model)
            self.assertEqual(self.client.post(body_url+'/body-check', headers=self.headers).json, model)
            analyze.assert_called_once()

        glass = self.upload(self.image('cyan'), name='glass.jpg').json['inspection']['photos'][-1]
        self.client.patch('/api/photos/'+glass['id'], json={'component':'mirrors_glass', 'view_key':'windshield',
                          'finding':'unassessable', 'notes':'Reflections'}, headers=self.headers)
        self.client.put(url+'/requests/windshield', json={'instruction':'Retake without reflections'}, headers=self.headers)
        other = create_app({'TESTING':True, 'DATA_DIR':self.temp.name}).test_client()
        result = other.get(url+'/export').json['maintenance_report']
        self.assertEqual(result['concerns'], 1)
        self.assertEqual(result['model_cue_photos'], 1)
        body_row, glass_row = result['evidence']
        self.assertEqual(body_row['reviewer_finding'], 'possible_defect')
        self.assertEqual(body_row['model_cues'][0]['box'], [.1,.1,.2,.2])
        self.assertEqual(glass_row['reviewer_finding'], 'unassessable')
        self.assertEqual(glass_row['model_status'], 'manual_review')
        task = next(r for r in result['follow_ups'] if r['view_key']=='windshield')
        self.assertEqual((task['kind'], task['instruction'], task['photo_ids']),
                         ('view_request','Retake without reflections',[glass['id']]))

    def test_mixed_tire_result_and_reassignment_to_manual_review(self):
        photo = self.upload().json['inspection']['photos'][0]
        url = '/api/photos/' + photo['id']
        inspection = '/api/inspections/' + self.id
        def assign(component):
            response = self.client.patch(url, headers=self.headers,
                json=dict(component=component, finding='no_visible_issue'))
            self.assertEqual(response.status_code, 200)
        def check():
            return self.client.post(url+'/tire-check', headers=self.headers)
        result = dict(status='completed', model='tire-condition-pilot', tires=[
            dict(status='possible_damage', box=[0,0,.5,1], score=.8),
            dict(status='insufficient', box=[.5,0,1,1], score=None)])
        with patch.object(tire_check, 'available', return_value=True), \
                patch.object(tire_check, 'analyze', return_value=result) as analyze:
            self.assertEqual(check().status_code, 400)
            assign('tires_wheels')
            reviewed = self.client.patch(inspection, headers=self.headers, json={'reviewed': True})
            self.assertEqual(reviewed.json['status'], 'reviewed')
            self.assertEqual(check().status_code, 200)
            analyze.assert_called_once()
        report = self.client.get(inspection+'/export').json
        self.assertEqual(report['status'], 'needs_review')
        self.assertTrue(report['attention_required'])
        self.assertEqual(report['maintenance_report']['insufficient_photos'], 1)
        self.assertEqual(report['tire_alerts'][0]['areas'], [1])
        assign('landing_gear')
        report = self.client.get(inspection+'/export').json
        self.assertIsNone(report['photos'][0]['tire_check'])
        self.assertEqual(report['tire_alerts'], [])
        self.assertEqual(report['maintenance_report']['insufficient_photos'], 0)
        self.assertEqual(report['maintenance_report']['evidence'][0]['model_status'], 'manual_review')

    def test_tire_retry_requires_confirmation_component_and_empty_detection(self):
        photo = self.upload().json['inspection']['photos'][0]
        url = '/api/photos/' + photo['id']
        retry = {'confirm_single_tire_closeup':True}
        def check(payload):
            return self.client.post(url+'/tire-check',headers=self.headers,json=payload)
        self.assertEqual(check(retry).status_code,400)
        self.app.config.update(TIRE_V2=True,PAIRED_VIEWS=True)
        self.assertEqual(check(retry).status_code,400)
        self.client.patch(url,headers=self.headers,json=dict(component='tires_wheels',finding='unreviewed'))
        self.assertEqual(check(retry).status_code,409)
        empty = dict(model='tire-paired-v2',status='insufficient',tires=[])
        full = dict(model='tire-paired-v2',status='completed',region_source='reviewer_confirmed_closeup',
                    tires=[dict(score=.7,status='possible_damage',box=[0,0,1,1])])
        with patch.object(tire_check,'available',return_value=True), \
                patch.object(tire_check,'analyze',side_effect=[empty,full]) as analyze:
            self.assertEqual(check({}).json,empty)
            self.assertEqual(check({'confirm_single_tire_closeup':'true'}).json,empty)
            self.assertEqual(check(retry).json,full)
            self.assertTrue(analyze.call_args.kwargs['closeup'])
            self.assertEqual(check(retry).json,full)
            self.assertEqual(analyze.call_count,2)
        report = self.client.get('/api/inspections/'+self.id).json['maintenance_report']
        self.assertEqual(report['concerns'],0)
        self.assertEqual(report['evidence'][0]['model_cues'][0]['label'],'Whole tire photo')
        self.app.config['TIRE_V2'] = False
        self.assertEqual(check({}).status_code,409)

    def test_detected_tire_cannot_be_replaced_by_retry(self):
        self.app.config.update(TIRE_V2=True,PAIRED_VIEWS=True)
        photo = self.upload().json['inspection']['photos'][0]
        url = '/api/photos/' + photo['id']
        self.client.patch(url,headers=self.headers,json=dict(component='tires_wheels',finding='unreviewed'))
        model = dict(model='tire-paired-v2',status='insufficient',tires=[dict(status='insufficient')])
        with patch.object(tire_check,'available',return_value=True), patch.object(tire_check,'analyze',return_value=model):
            self.assertEqual(self.client.post(url+'/tire-check',headers=self.headers).json,model)
            self.assertEqual(self.client.post(url+'/tire-check',headers=self.headers,
                              json={'confirm_single_tire_closeup':True}).status_code,409)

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
