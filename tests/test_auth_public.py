"""Offline integration tests for invitation-based public mode and per-user access."""
import importlib, json, os, sys, tempfile, threading, unittest
from pathlib import Path
from urllib.request import build_opener, HTTPCookieProcessor, Request
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
BASIC={'academic_track':'math','decision_stage':'exploring','candidate_interests':['هنوز نمی‌دانم'],'time_to_decision':'نامشخص','primary_concern':'علاقه'}

class PublicModeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory()
  cls.previous={k:os.environ.get(k) for k in ('CHI_PUBLIC_MODE','CHI_INVITE_CODE','CHI_COOKIE_SECURE','CHI_ALLOW_INSECURE_TEST','CHI_DB_DIR','CHI_DAILY_AI_LIMIT')}
  os.environ.update({'CHI_PUBLIC_MODE':'1','CHI_INVITE_CODE':'correct-invite-code-123456789','CHI_COOKIE_SECURE':'0','CHI_ALLOW_INSECURE_TEST':'1','CHI_DB_DIR':cls.temp.name,'CHI_DAILY_AI_LIMIT':'15'})
  import server
  cls.server=importlib.reload(server)
  from v12_store import V12Store
  from v12_engine import conservative_profile
  cls.server.V12=V12Store(str(Path(cls.temp.name)/'tests.db'),coach=lambda m,n,b:'چه تجربه‌ای داشتی؟',extractor=lambda a,b:conservative_profile(a,b),coverage=lambda a,b:{'sufficient':len(a)>=4,'covered':[],'missing':[]})
  cls.http=ThreadingHTTPServer(('127.0.0.1',0),cls.server.Handler)
  cls.base=f'http://127.0.0.1:{cls.http.server_port}'
  cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
 @classmethod
 def tearDownClass(cls):
  cls.http.shutdown();cls.http.server_close();cls.temp.cleanup()
  for k,v in cls.previous.items():
   if v is None:os.environ.pop(k,None)
   else:os.environ[k]=v
  importlib.reload(cls.server)
 def client(self):return build_opener(HTTPCookieProcessor(CookieJar()))
 def req(self,client,path,payload=None,csrf='',origin=None):
  headers={'Content-Type':'application/json'}
  if csrf:headers['X-CHI-CSRF']=csrf
  if origin is not False:headers['Origin']=origin or self.base
  request=Request(self.base+path,data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode(),headers=headers)
  try:
   with client.open(request,timeout=10) as r:return r.status,json.load(r)
  except HTTPError as e:return e.code,json.load(e)
 def register(self,user):
  c=self.client();status,j=self.req(c,'/api/auth/register',{'username':user,'password':'a-sufficient-password-123','invite':'correct-invite-code-123456789'});self.assertEqual(status,200);return c,j['csrf']
 def test_no_anonymous_access_and_private_legacy(self):
  client=self.client();self.assertEqual(self.req(client,'/api/v12/state',{'session_id':'fake'})[0],401)
  self.assertEqual(self.req(client,'/legacy')[0],404)
  self.assertEqual(self.req(client,'/api/ai/start',{})[0],401)
  self.assertEqual(self.req(client,'/api/health')[1]['mode'],'invitation-only pilot')
 def test_origin_invite_and_auth_required(self):
  c=self.client()
  self.assertEqual(self.req(c,'/api/auth/register',{'username':'bad','password':'password12345','invite':'wrong'})[0],400)
  self.assertEqual(self.req(c,'/api/auth/register',{'username':'newname','password':'password12345','invite':'correct-invite-code-123456789'},origin='https://evil.com')[0],403)
  c,csrf=self.register('alice1')
  self.assertEqual(self.req(c,'/api/v12/start',{'basic':BASIC,'ai_consent':True})[0],403)
  self.assertEqual(self.req(c,'/api/v12/start',{'basic':BASIC,'ai_consent':True},csrf,origin='https://evil.com')[0],403)
  self.assertEqual(self.req(c,'/api/v12/start',{'basic':BASIC},csrf)[0],400)
 def test_account_erasure(self):
  c,csrf=self.register('erase_user')
  status,started=self.req(c,'/api/v12/start',{'basic':BASIC,'ai_consent':True},csrf);self.assertEqual(status,200)
  sid=started['session_id']
  self.assertEqual(self.req(c,'/api/auth/delete-account',{'confirm':'DELETE','password':'wrong'},csrf)[0],400)
  self.assertEqual(self.req(c,'/api/auth/delete-account',{'confirm':'DELETE','password':'a-sufficient-password-123'},csrf)[0],200)
  self.assertEqual(self.req(c,'/api/v12/state',{'session_id':sid},csrf)[0],401)
  from sqlite3 import connect
  with connect(self.server.V12.path) as db:
   self.assertEqual(db.execute('SELECT count(*) FROM journeys WHERE id=?',(sid,)).fetchone()[0],0)
 def test_owner_isolation_and_session_recovery(self):
  alice,ca=self.register('alice2');bob,cb=self.register('bob123')
  status,started=self.req(alice,'/api/v12/start',{'basic':BASIC,'ai_consent':True},ca);self.assertEqual(status,200);sid=started['session_id']
  self.assertEqual(self.req(bob,'/api/v12/state',{'session_id':sid},cb)[0],404)
  self.assertEqual(self.req(bob,'/api/v12/delete',{'session_id':sid},cb)[0],404)
  self.assertEqual(self.req(alice,'/api/v12/state',{'session_id':sid},ca)[0],200)
  self.assertEqual(self.req(alice,'/api/auth/session')[1]['latest_session'],sid)
  self.assertEqual(self.req(alice,'/api/auth/logout',{},ca)[0],200)
  self.assertEqual(self.req(alice,'/api/v12/state',{'session_id':sid},ca)[0],401)
  c=self.client();status,auth=self.req(c,'/api/auth/login',{'username':'alice2','password':'a-sufficient-password-123'});self.assertEqual(status,200)
  self.assertEqual(self.req(c,'/api/v12/state',{'session_id':sid},auth['csrf'])[0],200)
  self.assertEqual(self.req(c,'/api/v12/delete',{'session_id':sid},auth['csrf'])[0],200)
  self.assertEqual(self.req(c,'/api/v12/state',{'session_id':sid},auth['csrf'])[0],404)
if __name__=='__main__':unittest.main()
