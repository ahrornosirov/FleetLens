from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_holdout import evaluate


class HoldoutTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.study = self.root / 'study.sqlite3'
        self.manifest = self.root / 'manifest.csv'
        self.truth = self.root / 'truth.csv'
        self.evidence = self.root / 'evidence.csv'
        cases = [(1, 'i1', 't1'), (2, 'i2', 't2'), (3, 'i3', 't3'), (4, 'i4', 't3')]
        self.manifest.write_text('inspection_id,truck_id,trailer_id,split,reservation_reference\n' +
                                 ''.join(f'{case},{truck},,holdout,res-{case}\n' for _, case, truck in cases))
        self.truth.write_text('inspection_id,defect_present,reference\n'
                              'i1,yes,work1\ni2,yes,work2\ni3,no,check3\ni4,unknown,\n')
        self.evidence.write_text(
            'inspection_id,photo_id,event_id,asset_id,label,x1,y1,x2,y2\n'
            'i1,p1,dent,t1,body_dent,0,0,0.4,0.4\n'
            'i1,p1-angle,dent,t1,body_dent,0,0,0.4,0.4\n'
            'i1,lamp,lamp,t1,lights_reflectors,0,0,1,1\n'
            'i2,p2,other_dent,t2,body_dent,0,0,0.4,0.4\n')
        with closing(sqlite3.connect(self.study)) as db, db:
            db.executescript("""
                CREATE TABLE settings(cohort);
                INSERT INTO settings VALUES ('holdout');
                CREATE TABLE cases(id, inspection_id, truck_id);
                CREATE TABLE photos(id INTEGER PRIMARY KEY, case_id, source_photo_id, component, check_json, body_json);
            """)
            db.executemany('INSERT INTO cases VALUES (?,?,?)', cases)
            for case, photo_id, detection in [
                (1, 'p1', [0, 0, 0.4, 0.4]), (1, 'p1-angle', [0, 0, 0.4, 0.4]),
                (2, 'p2', [0.6, 0.6, 1, 1]), (3, 'p3', [0, 0, 0.4, 0.4]),
            ]:
                check = {'model': 'body-damage-12ep-v2', 'threshold': 0.25, 'status': 'completed',
                         'checkpoint_sha256': 'b'*64, 'detections': [{'kind': 'body_dent', 'box': detection}]}
                db.execute('INSERT INTO photos(case_id,source_photo_id,component,body_json) VALUES (?,?,?,?)',
                           (case, photo_id, 'body_panels', json.dumps(check)))
            db.execute('INSERT INTO photos(case_id,source_photo_id,component) VALUES (1,?,?)',
                       ('lamp', 'lights_reflectors'))
            insufficient = {'model': 'tire-condition-pilot', 'threshold': 0.50, 'status': 'insufficient', 'tires': [],
                            'artifact_hashes': dict.fromkeys(('wheel_checkpoint', 'feature_checkpoint', 'classifier'),
                                                             'a'*64)}
            db.execute('INSERT INTO photos(case_id,source_photo_id,component,check_json) VALUES (4,?,?,?)',
                       ('p4', 'tires_wheels', json.dumps(insufficient)))

    def score(self):
        return evaluate(self.study, self.manifest, self.truth, self.evidence)

    def test_counts_distinct_visible_events_and_false_alerts(self):
        result = self.score()
        self.assertEqual(result['trucks'], 3)
        self.assertEqual(result['visible_maintenance_event_recall']['denominator'], 3)
        self.assertEqual(result['visible_maintenance_event_recall']['count'], 1)
        self.assertEqual(result['missed_event_ids'], ['lamp', 'other_dent'])
        self.assertEqual(result['positive_inspections_with_correct_alert']['rate'], 0.5)
        self.assertEqual(result['positive_inspections_with_any_alert']['rate'], 1)
        self.assertEqual(result['negative_inspections_with_false_alert']['rate'], 1)
        self.assertEqual(result['unknown_inspections'], 1)
        self.assertEqual(result['photo_status'], {'completed': 4, 'manual_only': 1, 'insufficient': 1})

    def test_rejects_practice_and_missing_model_outputs(self):
        with closing(sqlite3.connect(self.study)) as db, db:
            db.execute("UPDATE settings SET cohort='pilot'")
        with self.assertRaisesRegex(ValueError, 'Practice photos'):
            self.score()
        with closing(sqlite3.connect(self.study)) as db, db:
            db.execute("UPDATE settings SET cohort='holdout'")
            db.execute("UPDATE photos SET body_json=NULL WHERE source_photo_id='p3'")
        with self.assertRaisesRegex(ValueError, 'frozen body check'):
            self.score()

    def test_rejects_evidence_from_a_different_inspection(self):
        self.evidence.write_text(self.evidence.read_text().replace('i2,p2', 'i2,p1'))
        with self.assertRaisesRegex(ValueError, 'Invalid evidence'):
            self.score()

    def test_rejects_paired_view_candidates_with_the_same_checkpoint(self):
        with closing(sqlite3.connect(self.study)) as db, db:
            record, = db.execute("SELECT body_json FROM photos WHERE source_photo_id='p3'").fetchone()
            candidate = json.loads(record)
            candidate['inference_method'] = 'paired_views_v1'
            db.execute("UPDATE photos SET body_json=? WHERE source_photo_id='p3'", (json.dumps(candidate),))
        with self.assertRaisesRegex(ValueError, 'frozen body check'):
            self.score()


if __name__ == '__main__':
    unittest.main()
