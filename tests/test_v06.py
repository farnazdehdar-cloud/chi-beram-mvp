"""V06 hypothesis and actual report wire-contract regression."""
import sys, unittest, json
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ai_sessions import SessionStore
from report_engine import generate,apply_review
ROOT=Path(__file__).resolve().parents[1]
PROFILE=json.loads((ROOT/'AI_Major_Clarity_Coach_Test03_Profile_v0.1.json').read_text(encoding='utf8'))
class V06Tests(unittest.TestCase):
 def store(self):
  store=SessionStore(coach=lambda *args:'چه تجربه‌ای داری؟',extractor=lambda *args:deepcopy(PROFILE))
  start=store.start();sid=start['session_id'];store.reply(sid,'در پروژه مدرسه روی حل مسئله کار کردم');store.stop(sid);return store,sid
 def test_both_sides_recorded_as_direct_student_evidence(self):
  store,sid=self.store()
  result=store.challenge(sid,'مهندسی صنایع','از تحلیل فرایند لذت بردم','محیط عملیاتی برایم خسته‌کننده است','می‌خواهم بیشتر امتحان کنم')
  self.assertEqual(len(result['challenges']),1)
  new=result['profile']['profile']['uncertainties'][-3:]
  self.assertEqual(len(new),3)
  self.assertTrue(all(x['evidence_type']=='direct_statement' and x['review_status']=='extracted' for x in new))
  self.assertTrue(any('مخالف' in x['value'] for x in new))
 def test_prevent_duplicate_and_unscoped(self):
  store,sid=self.store();a=('از تحلیل فرایند لذت بردم','محیط عملیاتی برایم خسته‌کننده است','می‌خواهم بیشتر امتحان کنم')
  with self.assertRaises(ValueError):store.challenge(sid,'مهندسی پزشکی',*a)
  store.challenge(sid,'مهندسی صنایع',*a)
  with self.assertRaises(ValueError):store.challenge(sid,'مهندسی صنایع',*a)
 def test_reject_counter_evidence_not_in_final_report(self):
  store,sid=self.store();store.challenge(sid,'مهندسی صنایع','تحلیل فرایند جذاب است','محیط کار شلوغ را دوست ندارم','هنوز مطمئن نیستم')
  items=store.state(sid)['profile']['profile']['uncertainties'][-3:]
  result=store.review(sid,{items[1]['id']:{'review_status':'rejected'}})
  self.assertEqual(result['stage'],'report')
  texts=[p['text'] for sect in result['report']['report']['sections'] for p in sect['points']]
  self.assertFalse(any('شلوغ' in v for v in texts))
 def test_report_frontend_correct_nested_shape(self):
  js=(ROOT/'static/ai.js').read_text(encoding='utf8')
  self.assertIn('renderReport(data.report.report)',js)
  self.assertIn("'/api/ai/challenge'",(ROOT/'server.py').read_text(encoding='utf8'))
 def test_one_challenge_per_major(self):
  store,sid=self.store()
  a=('به حل مسئله علاقه دارم','از اجرای ریزه‌کاری‌ها خوشم نمی‌آید','باید بیشتر تجربه کنم')
  store.challenge(sid,'مهندسی صنایع',*a)
  store.challenge(sid,'مهندسی کامپیوتر',*a)
  self.assertEqual(len(store.state(sid)['challenges']),2)
if __name__=='__main__':unittest.main()
