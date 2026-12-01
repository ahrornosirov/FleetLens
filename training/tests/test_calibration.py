import re
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibrate_fleet import REVIEWERS, calibration_app, compare_photo


class CalibrationTests(unittest.TestCase):
    def test_reviews_are_independent_and_compared_only_after_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data/'images').mkdir()
            (data/'tire_review_v1').mkdir()
            (data/'review.csv').write_text('image\na.png\nb.png\n')
            (data/'tire_review_v1/review.csv').write_text('crop,source_photo\n')
            Image.new('RGB', (100, 100)).save(data/'images/a.png')
            client = calibration_app(data, ['a.png']).test_client()
            for i, student in enumerate(REVIEWERS):
                root = f'/reviewer/{student}/'
                self.assertNotIn('Discuss photo outcome', client.get('/').text)
                page = client.get(root)
                self.assertIn(root+'static/desk.js', page.text)
                self.assertEqual(client.get(root+'image/b.png').status_code, 404)
                self.assertNotIn('b.png', client.get(root+'export/photos.csv').text)
                with client.get(root+'static/desk.js') as script:
                    self.assertEqual(script.status_code, 200)
                token = re.search(r'name="csrf" content="([^"]+)"', page.text)[1]
                doc = client.get(root+'review/a.png').json
                self.assertEqual((doc['version'], doc['reviewer']), (0, student))
                doc.update(outcome='no_tire_visible' if i else 'unassessable', reviewer='other')
                saved = client.post(root+'review/a.png', json=doc, headers={'X-CSRF-Token': token})
                self.assertEqual(saved.status_code, 200)
                self.assertEqual(client.get(root+'review/a.png').json['reviewer'], student)
            self.assertIn('Discuss photo outcome', client.get('/').text)
            self.assertFalse((data/'tire_review_v1/labels.sqlite3').exists())

    def test_matching_outcomes_can_still_require_discussion(self):
        base = dict(outcome='tires_reviewed', regions=[dict(id='suggested', label='visible_defect')])
        other = dict(outcome='tires_reviewed', regions=[dict(id='suggested', label='unassessable')])
        self.assertIn('suggested tire labels', compare_photo([base, other]))
        added = dict(outcome='tires_reviewed', regions=[*base['regions'], dict(id='manual-2', label='visible_defect')])
        self.assertIn('hand-drawn', compare_photo([base, added]))
