"""HTTP smoke tests without network provider calls or external servers."""
import json,sys,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
from http.server import ThreadingHTTPServer
from v12_store import V12Store
from v12_engine import conservative_profile

BASIC={'academic_track':'math','decision_stage':'exploring','candidate_interests':['هنوز نمی‌دانم'],
       'time_to_decision':'نامشخص','primary_concern':'علاقه'}

class HTTPTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory()
  cls.original=server.V12
  server.V12=V12Store(str(Path(cls.temp.name)/'tests.db'),
    coach=lambda m,n,b:'از چه کاری لذت بردی؟',
    extractor=lambda a,b:conservative_profile(a,b),
    coverage=lambda a,b:{'sufficient':len(a)>=4,'covered':[],'missing':[]})
  cls.httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
  cls.url='http://127.0.0.1:'+str(cls.httpd.server_port)
  cls.worker=threading.Thread(target=cls.httpd.serve_forever,daemon=True);cls.worker.start()
 @classmethod
 def tearDownClass(cls):
  cls.httpd.shutdown();cls.httpd.server_close();server.V12=cls.original;cls.temp.cleanup()
 def post(self,path,payload):
  req=urllib.request.Request(self.url+path,data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=5) as r:return json.load(r)
 def test_frontend_and_activities(self):
  for path in ('/','/legacy','/static/v12.js','/api/v12/activities'):
   with urllib.request.urlopen(self.url+path,timeout=5) as r:self.assertEqual(r.status,200)
 def test_complete_real_http_flow(self):
  s=self.post('/api/v12/start',{'basic':BASIC});sid=s['session_id']
  for i in range(4):s=self.post('/api/v12/reply',{'session_id':sid,'answer':'من از حل مسئله '+str(i)+' لذت می‌برم'})
  self.assertEqual(s['stage'],'review')
  p=s['profile']['profile']['uncertainties'][0]
  s=self.post('/api/v12/review',{'session_id':sid,'decisions':{p['id']:{'review_status':'confirmed'}}})
  self.assertEqual(s['stage'],'report')
  s=self.post('/api/v12/activity',{'session_id':sid,'activity_id':'A03','answer':'دوشنبه مراجعه‌کنندگان نسبتاً کمتر بوده‌اند','reflection':'بررسی جدول‌ها برایم جذاب بود'})
  self.assertEqual(len(s['activities']),1)
  self.assertIn('جذاب بود',str(s['report']))
  self.assertEqual(len(self.post('/api/v12/state',{'session_id':sid})['student_answers']),4)
  self.assertTrue(self.post('/api/v12/delete',{'session_id':sid})['deleted'])
if __name__=='__main__':unittest.main()
