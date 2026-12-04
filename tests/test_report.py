import unittest,json,sys
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from report_engine import generate, apply_review,validate_report
SRC=json.loads((Path(__file__).resolve().parents[1]/'AI_Major_Clarity_Coach_Test03_Profile_v0.1.json').read_text(encoding='utf8'))
class TestReport(unittest.TestCase):
    def test_unreviewed_blocked(self):self.assertEqual(generate(SRC)['status'],'review_required')
    def test_invalid_rejected(self):
        x=deepcopy(SRC);x['profile']['interests'][0]['value']=123
        self.assertEqual(generate(x)['status'],'invalid_profile')
    def test_review_and_schema(self):
        r=apply_review(SRC,{'interests_001':{'review_status':'confirmed'}})
        out=generate(r);self.assertEqual(out['status'],'ready');self.assertEqual(len(out['report']['sections']),6)
        self.assertTrue(validate_report(out,r))
    def test_rejected_item_not_used(self):
        r=apply_review(SRC,{'interests_001':{'review_status':'rejected'}})
        out=generate(r)
        self.assertNotIn('interests_001',json.dumps(out,ensure_ascii=False))
    def test_corrected_uses_revision(self):
        revised='در حل مسئله تجربه‌ای ندارم'
        r=apply_review(SRC,{'interests_001':{'review_status':'corrected','value':revised}})
        out=generate(r)
        self.assertIn(revised,json.dumps(out,ensure_ascii=False))
    def test_unknown_id_blocked(self):
        with self.assertRaises(ValueError):apply_review(SRC,{'unknown':{'review_status':'confirmed'}})
    def test_empty_review_blocked(self):
        with self.assertRaises(ValueError):apply_review(SRC,{})
if __name__=='__main__':unittest.main()
