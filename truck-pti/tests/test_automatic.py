import io
import re
import tempfile
import threading
import unittest
from unittest.mock import patch

from PIL import Image

from pti import automatic, create_app, COMPONENTS


def image(name='one.jpg', color='red'):
    f = io.BytesIO()
    img = Image.new('RGB',(512,512),color)
    img.paste('black',(0,0,256,256))
    img.save(f,'JPEG')
    f.seek(0)
    return f,name


class AutomaticUpload(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = create_app(dict(TESTING=True,DATA_DIR=self.dir.name,AUTO_ANALYZE=True))
        self.client = self.app.test_client()
        html = self.client.get('/').text
        self.assertNotIn('<select',html)
        self.headers = {'X-CSRF-Token':re.search('name="csrf-token" content="([^"]+)"',html)[1]}

    def finish(self):
        queue = self.app.extensions['photo_queue']
        thread = queue.worker
        if thread:
            thread.join(8)
            self.assertFalse(thread.is_alive())

    def tearDown(self):
        self.finish()
        self.dir.cleanup()

    def upload(self, photos):
        return self.client.post('/api/driver/photos', data={'truck_id':'TRK-104','photos':photos}, headers=self.headers)

    def test_upload_only_runs_checks_and_keeps_review_pending(self):
        scores={k:0.1 for k in COMPONENTS}
        scores.update(body_panels=.34,other=.14)
        model=dict(status='completed',detections=[dict(kind='body_scratch',box=[.1,.2,.4,.8],confidence=.31)])
        with patch.object(automatic.tire_check,'run_analysis',return_value=scores), \
             patch.object(automatic.body_check,'available',return_value=True), \
             patch.object(automatic.body_check,'analyze',return_value=model) as check:
            result=self.upload([image(),image('duplicate.jpg')]).json
            self.finish()
            check.assert_called_once()
        self.assertEqual(result['duplicates'],['duplicate.jpg'])
        case=self.client.get('/api/inspections/'+result['inspection']['id']+'/export').json
        self.assertEqual(case['truck_id'], 'TRK-104')
        self.assertEqual(case['photos'][0]['component'],'body_panels')
        self.assertEqual(case['photos'][0]['finding'],'unreviewed')
        self.assertIn('body_panels',case['missing_components'])
        self.assertEqual(case['maintenance_report']['model_cue_photos'],1)
        self.assertEqual(case['pending_photos'],1)

    def test_review_during_analysis_wins(self):
        entered, resume = threading.Event(),threading.Event()
        def delay(*args):
            entered.set()
            resume.wait(5)
            return 'body_panels','analyzed',dict(detections=[])
        with patch.object(automatic,'analyze',side_effect=delay):
            item=self.upload([image()]).json['inspection']
            self.assertTrue(entered.wait(2))
            url='/api/photos/'+item['photos'][0]['id']
            response=self.client.patch(url,headers=self.headers,json=dict(component='landing_gear',finding='recapture'))
            resume.set()
            self.finish()
        self.assertEqual(response.status_code,200)
        p=self.client.get('/api/inspections/'+item['id']).json['photos'][0]
        self.assertEqual((p['component'],p['finding'],p['auto_state']),('landing_gear','recapture','reviewer'))
        self.assertIsNone(p['body_check'])

    def test_failure_does_not_block_rest_of_batch(self):
        with patch.object(automatic,'analyze',side_effect=[ValueError(),('','uncertain',None),('air_connections','manual',None)]):
            result=self.upload([image(),image('two.jpg','blue'),image('three.jpg','green')]).json
            self.finish()
        case=self.client.get('/api/inspections/'+result['inspection']['id']).json
        self.assertEqual([p['auto_state'] for p in case['photos']],['unavailable','uncertain','manual'])
        self.assertEqual(case['pending_photos'],3)
        self.assertTrue(case['attention_required'])

    def test_bad_batch_does_not_create_record(self):
        self.assertEqual(self.upload([(io.BytesIO(b'bad'),'bad.jpg')]).status_code,400)
        for fields in ({}, {'truck_id':'  '}):
            response = self.client.post('/api/driver/photos', data={**fields,'photos':image()}, headers=self.headers)
            self.assertEqual(response.status_code,400)
            self.assertIn('truck_id', response.json['error'])
        self.assertEqual(self.client.get('/api/inspections').json,[])
        self.assertEqual(self.client.post('/api/driver/photos',data={'photos':image()}).status_code,403)

    def test_local_observation_does_not_change_primary_result(self):
        self.app.config['VISION_PORT'] = 11435
        observation = dict(model='qwen2.5vl:3b', component='undercarriage', component_label='Undercarriage', summary='Chassis underside.',
                           visible_defects=[], photo_quality='good', photo_quality_label='Good photo')
        with (
            patch.object(automatic, 'analyze', return_value=('', 'uncertain', None)),
            patch.object(automatic.vision, 'analyze', return_value=observation) as describe,
        ):
            item = self.upload([image()]).json['inspection']
            self.finish()
            report = self.client.get('/api/inspections/'+item['id']+'/export').json
            photo, = report['photos']
            self.assertEqual(photo['auto_state'],'uncertain')
            self.assertEqual(photo['finding'],'unreviewed')
            self.assertEqual(photo['vision_state'],'complete')
            self.assertEqual(photo['vision_observation'],observation)
            self.client.post('/api/inspections/'+item['id']+'/vision-check',headers=self.headers)
            self.finish()
            describe.assert_called_once()

    def test_vision_rescues_uncertain_tire_and_flags_ai_defect(self):
        self.app.config['VISION_PORT'] = 11435
        observation = dict(model='qwen2.5vl:3b', component='tires_wheels', component_label='Tires and wheels',
                           summary='Dual tires.', visible_defects=[dict(what='cut', where='outer sidewall')],
                           photo_quality='good', photo_quality_label='Good photo')
        tire = dict(status='completed', tires=[])
        with (
            patch.object(automatic, 'analyze', return_value=('', 'uncertain', None)),
            patch.object(automatic.vision, 'analyze', return_value=observation),
            patch.object(automatic.tire_check, 'available', return_value=True),
            patch.object(automatic.tire_check, 'analyze', return_value=tire),
        ):
            item = self.upload([image()]).json['inspection']
            self.finish()
            report = self.client.get('/api/inspections/'+item['id']).json
            photo, = report['photos']
            self.assertEqual(photo['component'],'tires_wheels')
            self.assertEqual(photo['auto_state'],'analyzed')
            # The tire detector decides tire alerts; the AI note stays informational.
            self.assertEqual(report['maintenance_report']['model_cue_photos'],0)

    def test_vision_labels_unrouted_part_and_raises_ai_note(self):
        self.app.config['VISION_PORT'] = 11435
        observation = dict(model='qwen2.5vl:3b', component='air_connections', component_label='Air connections',
                           summary='Green hose.', visible_defects=[dict(what='chafed hose', where='left')],
                           photo_quality='good', photo_quality_label='Good photo')
        with (
            patch.object(automatic, 'analyze', return_value=('', 'uncertain', None)),
            patch.object(automatic.vision, 'analyze', return_value=observation),
        ):
            item = self.upload([image()]).json['inspection']
            self.finish()
            report = self.client.get('/api/inspections/'+item['id']).json
            photo, = report['photos']
            self.assertEqual((photo['component'],photo['auto_state']),('air_connections','manual'))
            self.assertIn('AI noted: chafed hose', report['maintenance_report']['evidence'][0]['model_cues'][0]['label'])

    def test_vision_parse_drops_empty_defects(self):
        result = automatic.vision.parse_result(dict(component='body_panels', summary='Trailer wall.',
            visible_defects=[dict(what='none', where='')], photo_quality='blurry'))
        self.assertEqual(result['visible_defects'],[])
        self.assertEqual(result['photo_quality_label'],'Blurry · retake suggested')
        with self.assertRaises(ValueError):
            automatic.vision.parse_result(dict(component='engine', summary='x', visible_defects=[], photo_quality='good'))

    def test_route_bounds(self):
        scores=dict.fromkeys(COMPONENTS,.12)
        scores.update(other=.12,tires_wheels=.29,landing_gear=.289)
        self.assertEqual(automatic.choose_component(scores,COMPONENTS),'')
        scores.update(tires_wheels=.34)
        self.assertEqual(automatic.choose_component(scores,COMPONENTS),'tires_wheels')
        scores.update(other=.4)
        self.assertEqual(automatic.choose_component(scores,COMPONENTS),'')
        with self.assertRaises(ValueError):
            automatic.choose_component(dict(scores,other=float('nan')),COMPONENTS)
