from collections import Counter
from contextlib import closing
import csv
import io
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reviewer_study import connect, create_app, export, prepare, read_truth, summary


class ReviewerStudyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root/'study.sqlite3'
        (self.root/'uploads').mkdir()
        with closing(sqlite3.connect(self.root/'pti.sqlite3')) as db, db:
            db.executescript("""
                CREATE TABLE inspections(id,truck_id);
                CREATE TABLE photos(id,inspection_id,filename,original_name,digest,quality,finding);
                CREATE TABLE tire_checks(photo_id,result);
            """)
            for i in range(6):
                filename=f'{i}.jpg'
                Image.new('RGB',(100,90),(i*21,10,50)).save(self.root/'uploads'/filename)
                db.execute('INSERT INTO inspections VALUES(?,?)',(str(i),f'T{i}'))
                db.execute('INSERT INTO photos VALUES(?,?,?,?,?,?,?)',(i,str(i),filename,filename,str(i),'{"flags":["Low light"]}','private finding'))
                db.execute('INSERT INTO tire_checks VALUES(?,?)',(i,'{"status":"completed","tires":[{"status":"possible_damage","box":[0,0,1,1]}]}'))
        self.assertEqual(prepare(self.root,self.db),6)

    def test_paired_assignments_and_no_repeat_exposure(self):
        with connect(self.db,True) as db:
            rows = db.execute('SELECT case_id,reviewer,arm FROM tasks').fetchall()
        self.assertEqual(len(rows),12)
        self.assertEqual(len({(r['case_id'],r['reviewer']) for r in rows}),12)
        self.assertEqual(set(Counter((r['reviewer'],r['arm']) for r in rows).values()),{2})
        self.assertEqual(len({(r['case_id'],r['arm']) for r in rows}),12)
        with self.assertRaisesRegex(ValueError,'preserve'):
            prepare(self.root,self.db)

    def test_review_blinding_decision_retry_and_export(self):
        app=create_app(self.db)
        with connect(self.db,True) as db:
            pair=db.execute('SELECT * FROM tasks WHERE case_id=1 ORDER BY id').fetchall()
        for task in pair:
            client=app.test_client()
            with client.session_transaction() as sess:
                sess['csrf']='test'
            client.post('/start',data={'csrf':'test','reviewer':task['reviewer']})
            page=client.get('/review').get_data(as_text=True)
            self.assertEqual('Possible visible damage' in page,task['arm']=='assisted')
            self.assertEqual('Low light' in page,task['arm']=='assisted')
            self.assertNotIn('private finding',page)
            with client.get(re.search(r'src="(/photo/\d+)"',page)[1]) as photo:
                self.assertEqual(photo.mimetype,'image/jpeg')
            endpoint=f'/finish/{task["id"]}'
            action={'decision':'retake','notes':'Photo 1 is too dark','seconds':19}
            self.assertEqual(client.post(endpoint,json=action).status_code,403)
            headers={'X-CSRF-Token':'test'}
            self.assertEqual(client.post(endpoint,json={**action,'seconds':0},headers=headers).status_code,400)
            self.assertEqual(client.post(endpoint,json=action,headers=headers).status_code,200)
            self.assertEqual(client.post(endpoint,json=action,headers=headers).status_code,409)
        result=summary(self.db)
        self.assertEqual((result['completed_pairs'],result['median_paired_seconds_saved']),(1,0))
        buffer=io.StringIO()
        export(self.db,buffer)
        rows=list(csv.DictReader(io.StringIO(buffer.getvalue())))
        self.assertEqual(sum(x['decision']=='retake' for x in rows),2)

    def test_body_cues_are_blind_and_summary_uses_completed_pairs(self):
        with connect(self.db) as db, db:
            db.execute('UPDATE photos SET body_json=? WHERE case_id=1',
                       ('{"detections":[{"kind":"body_dent","box":[0,0,1,1]}]}',))
            pair = db.execute('SELECT * FROM tasks WHERE case_id=1 ORDER BY id').fetchall()
            inspection = db.execute('SELECT inspection_id FROM cases WHERE id=1').fetchone()[0]
            pending = db.execute('SELECT inspection_id FROM cases WHERE id=2').fetchone()[0]
        app = create_app(self.db)
        for task in pair:
            client = app.test_client()
            with client.session_transaction() as sess:
                sess['reviewer'] = task['reviewer']
                sess['csrf'] = 'test'
            page = client.get('/review').text
            self.assertEqual('Possible dent' in page, task['arm']=='assisted')
            data = {'decision':'possible_defect' if task['arm']=='assisted' else 'retake',
                    'notes':'Test annotation', 'seconds':12 if task['arm']=='assisted' else 27}
            response = client.post(f'/finish/{task["id"]}',json=data,headers={'X-CSRF-Token':'test'})
            self.assertEqual(response.status_code,200)

        result = summary(self.db,{inspection:'yes', pending:'no'})
        self.assertEqual(result['ground_truth'], dict(known_positive_pairs=1,known_negative_pairs=0,unknown_pairs=0))
        self.assertEqual(result['manual']['confirmed_positive_sets_sent_only_for_retake'],1)
        self.assertEqual(result['manual']['defect_referral_recall'],0)
        self.assertEqual(result['assisted']['defect_referral_recall'],1)
        self.assertIsNone(result['assisted']['false_referral_rate'])
        self.assertEqual(result['median_paired_seconds_saved'],15)
        with self.assertRaisesRegex(ValueError,'absent'):
            summary(self.db,{'unrelated':'no'})

    def test_truth_requires_technician_reference_for_known_outcome(self):
        truth = self.root/'truth.csv'
        truth.write_text('inspection_id,defect_present,reference\nabc,yes,\n')
        with self.assertRaisesRegex(ValueError,'technician reference'):
            read_truth(truth)
        truth.write_text('inspection_id,defect_present,reference\nabc,unknown,\nxyz,no,review-20\n')
        self.assertEqual(read_truth(truth),{'abc':'unknown','xyz':'no'})

    def test_holdout_rejects_known_development_images(self):
        manifest=self.root/'held.csv'
        manifest.write_text('inspection_id,truck_id,split\n0,T0,holdout\n')
        dest=self.root/'final.sqlite3'
        with patch('reviewer_study.development_images',return_value=({'0.jpg'},set())):
            with self.assertRaisesRegex(ValueError,'development photo'):
                prepare(self.root,dest,manifest)
            self.assertFalse(dest.exists())
        manifest.write_text('inspection_id,truck_id,split\n0,T0,pilot\n')
        with self.assertRaisesRegex(ValueError,'holdout split'):
            prepare(self.root,dest,manifest)

    def test_holdout_screens_are_frozen_without_editing_app_records(self):
        manifest = self.root/'held.csv'
        manifest.write_text('inspection_id,truck_id,split\n0,T0,holdout\n1,T1,holdout\n')
        dest = self.root/'final.sqlite3'
        with connect(self.root/'pti.sqlite3') as db, db:
            db.execute('ALTER TABLE photos ADD COLUMN component TEXT')
            db.execute("UPDATE photos SET component='tires_wheels' WHERE id=0")
            db.execute("UPDATE photos SET component='body_panels' WHERE id=1")
            db.execute('CREATE TABLE body_checks(photo_id, result)')
        screens = {'tire': lambda path: {'test_photo': path.name},
                   'body': lambda path: {'test_photo': path.name}}
        with patch('reviewer_study.development_images', return_value=(set(), set())):
            self.assertEqual(prepare(self.root, dest, manifest, screens=screens), 2)
        with connect(dest, True) as db:
            rows = db.execute('SELECT source_photo_id, check_json, body_json FROM photos ORDER BY source_photo_id')
            self.assertEqual([tuple(row) for row in rows],
                             [('0', '{"test_photo": "0.jpg"}', None), ('1', None, '{"test_photo": "1.jpg"}')])
        with connect(self.root/'pti.sqlite3', True) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM body_checks').fetchone()[0], 0)

if __name__=='__main__':
    unittest.main()
