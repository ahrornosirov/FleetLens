import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from PIL import Image

import evaluate_pti_labels as ev
import export_pti_yolo as yolo
import pti_label_desk as desk

TIRE = dict(component='tires_wheels', condition='visible_defect', quality='good', notes='', reviewer='',
            defects=[dict(type='tire_cracking', box=[.2, .2, .4, .5])])
CLEAN = dict(component='body_panels', condition='no_visible_issue', quality='blurry', notes='', reviewer='', defects=[])
UNSURE = dict(component='undercarriage', condition='unassessable', quality='too_dark', notes='', reviewer='', defects=[])
SUGGEST = {
    'a.png': dict(component='tires_wheels', state='analyzed', boxes=[dict(box=[.1, .1, .5, .6], kind='tire_possible_damage', score=.8)],
                  quality=dict(flags=[]), vision=dict(component='landing_gear', visible_defects=[])),
    'b.png': dict(component='body_panels', state='analyzed', boxes=[dict(box=[.7, .7, .8, .8], kind='body_scratch', score=.3)],
                  quality=dict(flags=['Low detail — check focus']), vision=dict(component='body_panels', visible_defects=[dict(what='dent', where='')])),
    'c.png': dict(component='', state='uncertain', boxes=[], quality=dict(flags=[]), vision=dict(component='undercarriage', visible_defects=[])),
}


class EvaluateTests(unittest.TestCase):
    def test_scores(self):
        r = ev.evaluate({'a.png': TIRE, 'b.png': CLEAN, 'c.png': UNSURE}, SUGGEST)
        self.assertEqual(r['parts']['clip_accuracy_when_routed'], 1.0)
        self.assertEqual(r['parts']['clip_abstained'], 1)
        self.assertEqual(r['parts']['vision_accuracy'], round(2 / 3, 3))
        d = r['alerts']['detectors_all_photos']
        self.assertEqual((d['photos'], d['true_alerts'], d['false_alerts'], d['missed']), (2, 1, 1, 0))
        self.assertEqual(r['alerts']['false_alerts'][0]['photo'], 'b.png')
        self.assertEqual((r['boxes']['covered'], r['boxes']['labeled_defects']), (1, 1))
        self.assertEqual(r['quality']['true_alerts'], 1)
        self.assertIn('False alerts: b.png', ev.markdown(r))

    def test_yolo_classes_match_desk_and_export(self):
        self.assertEqual(set(yolo.CLASSES), set(desk.DEFECTS))
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / 'images').mkdir()
            for name in ('a.png', 'b.png', 'c.png'):
                Image.new('RGB', (8, 8)).save(data / 'images' / name)
            with sqlite3.connect(data / 'pti_labels_v1.sqlite3') as db:
                db.execute('CREATE TABLE labels (photo TEXT PRIMARY KEY, document TEXT, saved_at TEXT)')
                for p, l in (('a.png', TIRE), ('b.png', CLEAN), ('c.png', UNSURE)):
                    db.execute('INSERT INTO labels VALUES (?,?,?)', (p, json.dumps(l), ''))
            counts = yolo.export(data, data / 'yolo_v1')
            self.assertEqual((counts['train'] + counts['val'], counts['negatives'], counts['skipped_unassessable'], counts['boxes']), (2, 1, 1, 1))
            line = next((data / 'yolo_v1/labels').rglob('a.txt')).read_text().split()
            self.assertEqual(line[0], str(yolo.CLASSES.index('tire_cracking')))
            self.assertAlmostEqual(float(line[1]), .3)
            self.assertTrue((data / 'yolo_v1/data.yaml').read_text().startswith('path:'))


if __name__ == '__main__':
    unittest.main()
