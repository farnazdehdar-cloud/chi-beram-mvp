"""MVP v1.2 offline acceptance tests (no provider calls)."""
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v12_store import V12Store
from v12_engine import conservative_profile,information_coverage,extract_v12
from ai_engine import ExtractionError

BASIC={'academic_track':'math','decision_stage':'exploring','candidate_interests':['هنوز نمی‌دانم'],
       'time_to_decision':'۱ تا ۴ هفته','primary_concern':'شناخت علاقه‌ها'}

class V12Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.path=str(Path(self.tmp.name)/'students.db')
  self.s=V12Store(self.path,coach=lambda m,n,b:f'سؤال {n} چیست؟',
                  extractor=lambda a,b:conservative_profile(a,b),
                  coverage=lambda a,b:{'sufficient':len(a)>=4,'covered':list('abcde'),'missing':[]})
 def tearDown(self):self.tmp.cleanup()
 def started(self):return self.s.start(BASIC)['session_id']
 def reach_review(self):
  sid=self.started()
  for i in range(4):self.s.reply(sid,'من از حل مسئله‌های مدرسه لذت می‌برم '+str(i))
  return sid
 def test_five_fixed_and_dynamic_four(self):
  sid=self.started();self.assertEqual(self.s.state(sid)['stage'],'interview')
  for i in range(3):self.assertEqual(self.s.reply(sid,'تجربه مدرسه '+str(i))['stage'],'interview')
  p=self.s.reply(sid,'تجربه مدرسه ۴');self.assertEqual(p['stage'],'review')
  self.assertEqual(len(p['student_answers']),4)
 def test_no_fixed_questions_answered_again_on_resume(self):
  sid=self.started();self.s.reply(sid,'از تحلیل علاقه دارم')
  other=V12Store(self.path,coach=lambda m,n,b:'سؤال بعد؟')
  got=other.state(sid);self.assertEqual(len(got['student_answers']),1)
  self.assertEqual(got['basic']['candidate_interests'],['هنوز نمی‌دانم'])
 def test_full_eight_question_cap(self):
  store=V12Store(self.path,coach=lambda m,n,b:f'سؤال {n} چیست؟',
               extractor=lambda a,b:conservative_profile(a,b),
               coverage=lambda a,b:{'sufficient':False,'covered':[],'missing':['work']})
  sid=store.start(BASIC)['session_id']
  for i in range(7):self.assertEqual(store.reply(sid,'پاسخ '+str(i))['stage'],'interview')
  p=store.reply(sid,'پاسخ نهایی');self.assertEqual(p['stage'],'review');self.assertEqual(len(p['student_answers']),8)
 def test_failed_ai_extraction_uses_verbatim_only_fallback(self):
  store=V12Store(self.path,coach=lambda m,n,b:'چه تجربه‌ای داری؟',
             extractor=lambda a,b:(_ for _ in ()).throw(ExtractionError('invalid quote')),
             coverage=lambda a,b:{'sufficient':True,'covered':[],'missing':[]})
  sid=store.start(BASIC)['session_id']
  for i in range(4):result=store.reply(sid,'من تجربه مدرسه دارم '+str(i))
  self.assertEqual(result['extraction_mode'],'verbatim_fallback')
  evidence=[item['evidence'] for item in result['profile']['profile']['uncertainties']]
  self.assertEqual(evidence,result['student_answers'])
 def test_review_weights_and_activity_after_report(self):
  sid=self.reach_review()
  item=self.s.state(sid)['profile']['profile']['uncertainties'][0]
  result=self.s.review(sid,{item['id']:{'review_status':'confirmed'}})
  self.assertEqual(result['report']['status'],'ready')
  weight={'علاقه شخصی':50,'تناسب با توانایی‌ها':30,'استقلال شغلی':10,'درآمد آینده':10}
  self.s.weights_update(sid,weight)
  with self.assertRaises(ValueError):self.s.weights_update(sid,{**weight,'درآمد آینده':20})
  updated=self.s.activity(sid,'A03','با نگاه به داده‌ها دوشنبه خلوت‌تر است','تجزیه و تحلیل اعداد برای من جالب بود')
  self.assertEqual(updated['stage'],'report')
  self.assertEqual(len(updated['activities']),1)
  self.assertEqual(updated['weights'],weight)
  self.assertIn('جالب بود',str(updated['reviewed_profile']['profile']['interests']))
  self.assertIn('جالب بود',str(updated['report']['report']['sections']))
  second=V12Store(self.path)
  self.assertEqual(len(second.state(sid)['activities']),1)
 def test_edit_profile_and_delete(self):
  sid=self.reach_review();item=self.s.state(sid)['profile']['profile']['uncertainties'][0]
  self.s.review(sid,{item['id']:{'review_status':'confirmed'}})
  result=self.s.edit_profile(sid,{item['id']:{'review_status':'corrected','value':'من این جمله را اصلاح کردم'}})
  self.assertEqual(result['reviewed_profile']['profile']['uncertainties'][0]['value'],'من این جمله را اصلاح کردم')
  self.s.delete(sid)
  with self.assertRaises(ValueError):self.s.state(sid)
 def test_onboarding_required(self):
  with self.assertRaises(ValueError):self.s.start({'academic_track':'math'})
 def test_coverage_verbatim_only(self):
  answers=['از حل مسئله ریاضی در مدرسه لذت می‌برم']*4
  fake=lambda m,json_output=False:'{"evidence":{"experience":"چیزی که دانش‌آموز نگفته است","strength":null,"work":null,"values":null,"uncertainty":null}}'
  assessment=information_coverage(answers,BASIC,client=fake)
  self.assertEqual(assessment['covered'],[])
  self.assertFalse(assessment['sufficient'])

if __name__=='__main__':unittest.main()
