import csv
import json
from pathlib import Path
import re
import tempfile
import unittest

from PIL import Image

import pti_label_desk as desk


class LabelDeskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        data = Path(self.tmp.name)
        (data / 'images').mkdir()
        Image.new('RGB', (40, 30), 'gray').save(data / 'images/pti_001.png')
        with (data / 'review.csv').open('w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['image', 'original_member'])
            w.writerow(['images/pti_001.png', 'Pti_photos/PNG image 2.png'])
        (data / 'model_suggestions.json').write_text(json.dumps({'pti_001.png': {'component': 'tires_wheels', 'boxes': []}}))
        self.client = desk.create_app(data).test_client()
        token = re.search(r'name="csrf-token" content="([^"]+)"', self.client.get('/').text)[1]
        self.headers = {'X-CSRF-Token': token}

    def tearDown(self):
        self.tmp.cleanup()

    def test_defect_needs_box_and_type(self):
        doc = dict(component='tires_wheels', condition='visible_defect', quality='good', defects=[])
        with self.assertRaises(ValueError):
            desk.clean(doc)
        doc['defects'] = [dict(type='tire_cracking', box=[.1, .2, .5, .6])]
        self.assertEqual(desk.clean(doc)['defects'][0]['type'], 'tire_cracking')
        with self.assertRaises(ValueError):
            desk.clean(dict(doc, defects=[dict(type='tire_cracking', box=[.5, .2, .1, .6])]))
        with self.assertRaises(ValueError):
            desk.clean(dict(doc, condition='no_visible_issue'))

    def test_save_requires_csrf_and_exports(self):
        doc = dict(component='tires_wheels', condition='no_visible_issue', quality='good', defects=[])
        self.assertEqual(self.client.post('/api/photos/pti_001.png', json=doc).status_code, 403)
        self.assertEqual(self.client.post('/api/photos/pti_001.png', json=doc, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.post('/api/photos/nope.png', json=doc, headers=self.headers).status_code, 404)
        detail = self.client.get('/api/photos/pti_001.png').json
        self.assertEqual(detail['label']['condition'], 'no_visible_issue')
        self.assertEqual(detail['suggestion']['component'], 'tires_wheels')
        exported = self.client.get('/export.json').json
        self.assertEqual(exported['photos'][0]['original'], 'PNG image 2.png')
        self.assertIn('pti_001.png', self.client.get('/export.csv').text)


if __name__ == '__main__':
    unittest.main()
