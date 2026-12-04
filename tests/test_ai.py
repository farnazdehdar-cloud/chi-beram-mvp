import json
import sys
import unittest
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ai_engine import coach_question,validate_extraction, ModelError,ExtractionError
from ai_sessions import SessionStore

SRC=json.loads((Path(__file__).resolve().parents[1]/'AI_Major_Clarity_Coach_Test03_Profile_v0.1.json').read_text(encoding='utf8'))
class TestAI(unittest.TestCase):
 def test_coach_one_question(self):
  self.assertEqual(coach_question([],1,client=lambda messages,json_output=False:'چه درس یا فعالیتی برایت جذاب بوده؟'),'چه درس یا فعالیتی برایت جذاب بوده؟')
 def test_coach_two_questions_fallback(self):
  # The legacy local pilot explicitly falls back to one safe question after two bad model outputs.
  result=coach_question([],1,client=lambda messages,json_output=False:'چه درسی؟ چرا؟')
  self.assertEqual(result.count('؟')+result.count('?'),1)
 def test_coach_seventh_question_blocked(self):
  with self.assertRaises(ValueError):coach_question([],7,client=lambda messages,json_output=False:'سؤال؟')
 def test_initial_extraction_rejects_reviewed(self):
  src=deepcopy(SRC);src['review_completed']=True
  with self.assertRaises(ExtractionError):validate_extraction(src,['تست'])
 def test_direct_evidence_must_be_verbatim(self):
  src=deepcopy(SRC)
  with self.assertRaises(ExtractionError):validate_extraction(src,['متنی که هیچ شاهدی در آن نیست'])
 def test_session_six_questions_then_review(self):
  stub=lambda msgs,n: 'مثال مشخصی از تجربه‌ات داری؟'
  calls=[]
  def extractor(answers):
   calls.append(answers)
   src=deepcopy(SRC)
   return src
  store=SessionStore(coach=stub,extractor=extractor)
  start=store.start();sid=start['session_id'];self.assertEqual(start['question_number'],1)
  for i in range(5):
   result=store.reply(sid,'پاسخ دانش‌آموز '+str(i))
   self.assertEqual(result['question_number'],i+2)
   self.assertEqual(result['stage'],'interview')
  result=store.reply(sid,'آخرین پاسخ')
  self.assertEqual(result['stage'],'review');self.assertEqual(len(calls[0]),6)
  with self.assertRaises(ValueError):store.reply(sid,'پاسخ هفتم')
  with self.assertRaises(ValueError):store.review(sid,{})
  result=store.review(sid,{'interests_001':{'review_status':'confirmed'}})
  self.assertEqual(result['report']['status'],'ready')
  self.assertEqual(result['stage'],'report')
  with self.assertRaises(ValueError):store.review(sid,{'interests_001':{'review_status':'confirmed'}})
 def test_extraction_retry_after_failure(self):
  counter=[0]
  def extractor(answers):
   counter[0]+=1
   if counter[0]==1:raise ExtractionError('invalid model data')
   return deepcopy(SRC)
  store=SessionStore(coach=lambda msgs,n:'سؤال؟',extractor=extractor)
  sid=store.start()['session_id']
  for i in range(5):store.reply(sid,'پاسخ')
  with self.assertRaises(ExtractionError):store.reply(sid,'پاسخ ششم')
  self.assertEqual(store.state(sid)['stage'],'extracting')
  self.assertEqual(store.retry_extraction(sid)['stage'],'review')
  self.assertEqual(len(store._get(sid).student_answers),6)
if __name__=='__main__':unittest.main()
