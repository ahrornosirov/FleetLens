import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_referrals import compare


def report(key, score=None, missing=False):
    check = None if score is None else dict(model='pilot', threshold=.5, status='completed',
                tires=[dict(score=score, status='possible_damage' if score>=.5 else 'review_required')])
    return dict(id=key, missing_components=[], view_checklist={'items':[{'photo_ids':[] if missing else ['photo']}]},
                photos=[dict(quality={'flags':[]}, tire_check=check)])


class ReferralTests(unittest.TestCase):
    def test_same_budget_includes_retakes_and_reports_unknowns(self):
        sets=[report('a',.8),report('b',.48),report('c',missing=True)]
        result=compare(sets,2,{'a':'no','b':'no','c':'yes'})
        score,quality=result['policies'].values()
        self.assertEqual((score['known_positive_missed'],quality['known_positive_missed']),(1,0))
        self.assertEqual(quality['requested_views'],1)
        self.assertEqual(len(quality['decisions']),len(score['decisions']))
        self.assertIsNone(compare(sets,2,{'c':'yes'})['policies']['score_quality_coverage']['referral_recall'])
        self.assertEqual(compare(list(reversed(sets)),2),compare(sets,2))

    def test_rejects_invalid_comparisons(self):
        with self.assertRaises(ValueError):
            compare([report('a'),report('a')],1)
        with self.assertRaises(ValueError):
            compare([report('a')],2)
        with self.assertRaises(ValueError):
            compare([report('a')],1,{'x':'no'})
