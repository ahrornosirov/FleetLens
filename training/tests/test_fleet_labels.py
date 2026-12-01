import csv
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fleet_label_desk import create_app


class LabelDeskTests(unittest.TestCase):
    def test_complete_reopen_and_export_with_manual_tire(self):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp)
            (data/'images').mkdir()
            (data/'tire_review_v1').mkdir()
            (data/'review.csv').write_text('image\nimages/a.png\nimages/b.png\n')
            (data/'tire_review_v1/review.csv').write_text('crop,source_photo\n')
            for name in ['a','b']:
                Image.new('RGB',(200,180)).save(data/'images'/(name+'.png'))
            app=create_app(data)
            c=app.test_client()
            token=re.search(r'name="csrf" content="([^"]+)"',c.get('/').text)[1]
            headers={'X-CSRF-Token':token}
            doc=c.get('/review/a.png').json
            self.assertEqual(doc['regions'],[])
            doc.update(outcome='tires_reviewed',reviewer='QA',truck_id='T1')
            self.assertEqual(c.post('/review/a.png',json=doc,headers=headers).status_code,400)
            doc['regions']=[dict(id='manual-1',box=[1,2,100,102],label='visible_defect',physical_tire_id='R1')]
            self.assertEqual(c.post('/review/a.png',json=doc).status_code,403)
            self.assertEqual(c.post('/review/a.png',json=doc,headers=headers).status_code,200)
            self.assertEqual(c.post('/review/a.png',json=doc,headers=headers).status_code,409)
            self.assertIn('data-photo="b.png"',c.get('/').text)
            reopened=create_app(data).test_client()
            labels=list(csv.DictReader(io.StringIO(reopened.get('/export/regions.csv').text)))
            self.assertEqual(len(labels),1)
            self.assertEqual((labels[0]['physical_tire_id'],labels[0]['label']),('R1','visible_defect'))
            self.assertNotIn('score',str(labels))
            photos=list(csv.DictReader(io.StringIO(reopened.get('/export/photos.csv').text)))
            self.assertEqual([p['outcome'] for p in photos],['tires_reviewed','pending'])
