import json,sys,unittest
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ai_sessions import SessionStore
from llm_providers import provider_status,generate,ProviderError

SOURCE=json.loads((Path(__file__).resolve().parents[1]/'AI_Major_Clarity_Coach_Test03_Profile_v0.1.json').read_text(encoding='utf8'))
class V04Tests(unittest.TestCase):
 def _store(self):
  return SessionStore(coach=lambda m,n:'از چه تجربه‌ای لذت بردی؟',extractor=lambda a:deepcopy(SOURCE))
 def test_industry_activity_reaches_mirror_and_report(self):
  store=self._store();sid=store.start()['session_id']
  for i in range(6):out=store.reply(sid,'پاسخ به سؤال '+str(i))
  self.assertEqual(out['stage'],'review')
  added=store.do_activity(sid,'A01','اول کنترل کیفیت را بررسی می‌کنم چون ظرفیتش کمتر است.','بیشتر از تحلیل فرایند لذت بردم و دوست دارم ادامه بدهم.')
  self.assertEqual(added['activity_completed'],'A01')
  self.assertFalse(added['profile']['review_completed'])
  self.assertTrue(any('سناریوی فرضی' in i['value'] for i in added['profile']['profile']['preferences']))
  self.assertEqual(store.review(sid,{'interests_001':{'review_status':'confirmed'}})['report']['status'],'ready')
  with self.assertRaises(ValueError):store.do_activity(sid,'A02','پاسخ حداقلی نسبتاً طولانی','از طراحی لذت بردم')
 def test_duplicate_activity_blocked(self):
  store=self._store();sid=store.start()['session_id']
  for i in range(6):store.reply(sid,'جواب '+str(i))
  store.do_activity(sid,'A02','اول به ظرفیت اتاق‌ها توجه می‌کنم.','بررسی حالت‌های خطا برایم جذاب بود.')
  with self.assertRaises(ValueError):store.do_activity(sid,'A02','دوباره درباره رزرو جواب می‌دهم.','بازتاب تجربه من تکراری است.')
 def test_unknown_activity_blocked(self):
  store=self._store();sid=store.start()['session_id']
  with self.assertRaises(ValueError):store.do_activity(sid,'A99','پاسخی که کافی است','بازتاب تجربه کافی')
 def test_provider_unknown_is_unconfigured(self):
  import os
  original=os.environ.get('LLM_PROVIDER');os.environ['LLM_PROVIDER']='unknown'
  try:
   self.assertFalse(provider_status()['configured'])
   with self.assertRaises(ProviderError):generate([{'role':'user','content':'سلام'}])
  finally:
   if original is None:os.environ.pop('LLM_PROVIDER',None)
   else:os.environ['LLM_PROVIDER']=original
if __name__=='__main__':unittest.main()
