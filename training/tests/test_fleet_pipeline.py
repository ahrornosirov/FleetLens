from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from evaluate_fleet_pipeline import measure_photo


class AttributionTest(unittest.TestCase):
    def test_missed_rejected_and_unmatched_regions(self):
        doc = {'outcome':'tires_reviewed', 'regions':[
            dict(id='left', box=[0,0,20,20],label='visible_defect'),
            dict(id='right', box=[80,0,100,20],label='visible_defect'),
            dict(id='middle', box=[40,0,60,20],label='unassessable')]}
        heads={'A':{'tires':[dict(box=[0,0,.2,.2],status='insufficient'),dict(box=[.4,0,.6,.2],status='possible_damage')]}}
        case=measure_photo(doc,heads,100,100)
        counts=case['models']['A']['counts']
        self.assertEqual(counts['defect_no_matching_detection'],1)
        self.assertEqual(counts['defect_crop_rejected'],1)
        self.assertEqual(counts['alerts_without_assessable_match'],1)
        self.assertEqual(case['unassessable_regions'],1)
