"""Invitation-only public pilot authentication. Not a substitute for an audited identity platform."""
import hashlib, hmac, os, re, secrets, sqlite3, threading, time
from http.cookies import SimpleCookie
from pathlib import Path

TTL=7*86400
ATTEMPTS={}
ATTEMPTS_LOCK=threading.Lock()

class AuthGate:
 def __init__(self,path=None):
  root=Path(os.environ.get('CHI_DB_DIR') or (Path(__file__).parent/'local_data'))
  root.mkdir(parents=True,exist_ok=True)
  self.path=str(path or root/'auth.sqlite3')
  self.lock=threading.RLock()
  with self.connection() as c:
   c.execute('CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, pw_hash BLOB NOT NULL, created INTEGER NOT NULL)')
   c.execute('CREATE TABLE IF NOT EXISTS logins (token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL, csrf TEXT NOT NULL, expires INTEGER NOT NULL)')
   c.execute('CREATE TABLE IF NOT EXISTS journey_owners (journey_id TEXT PRIMARY KEY, account_id TEXT NOT NULL)')
   c.execute('CREATE TABLE IF NOT EXISTS consents (account_id TEXT NOT NULL, granted_at INTEGER NOT NULL, version TEXT NOT NULL)')
   c.execute('CREATE TABLE IF NOT EXISTS quotas (account_id TEXT NOT NULL, day TEXT NOT NULL, used INTEGER NOT NULL, PRIMARY KEY(account_id,day))')
 def connection(self):
  c=sqlite3.connect(self.path,timeout=10);c.execute('PRAGMA busy_timeout=10000');return c
 def rate_limit(self,key,limit=12,window=900):
  now=time.time()
  with ATTEMPTS_LOCK:
   if len(ATTEMPTS)>2000:
    for k in list(ATTEMPTS):
     ATTEMPTS[k]=[t for t in ATTEMPTS[k] if t>now-window]
     if not ATTEMPTS[k]:del ATTEMPTS[k]
   times=[t for t in ATTEMPTS.get(key,[]) if t>now-window]
   if len(times)>=limit:raise ValueError('تلاش‌های زیاد؛ کمی بعد دوباره امتحان کنید.')
   times.append(now);ATTEMPTS[key]=times
 @staticmethod
 def derive(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,310000)
 def register(self,username,password,invite):
  expected=os.environ.get('CHI_INVITE_CODE','')
  if len(expected)<16 or not hmac.compare_digest(str(invite),expected):raise ValueError('کد دعوت معتبر نیست.')
  if not isinstance(username,str) or not re.fullmatch(r'[a-zA-Z0-9_]{3,30}',username):raise ValueError('نام کاربری باید ۳ تا ۳۰ حرف انگلیسی، عدد یا زیرخط باشد.')
  if not isinstance(password,str) or not 12<=len(password)<=128:raise ValueError('رمز باید حداقل ۱۲ نویسه باشد.')
  salt=os.urandom(16);uid=secrets.token_urlsafe(18)
  with self.lock:
   try:
    with self.connection() as c:c.execute('INSERT INTO accounts VALUES (?,?,?,?,?)',(uid,username.lower(),salt,self.derive(password,salt),int(time.time())))
   except sqlite3.IntegrityError:raise ValueError('این نام کاربری قبلاً ثبت شده است.') from None
  return self.login(username,password)
 def login(self,username,password):
  if not isinstance(username,str) or not isinstance(password,str):raise ValueError('مشخصات ورود نامعتبر است.')
  with self.connection() as c:row=c.execute('SELECT id,salt,pw_hash FROM accounts WHERE username=?',(username.lower(),)).fetchone()
  if not row:
   self.derive('dummy password',b'1234567890123456')
   raise ValueError('نام کاربری یا رمز اشتباه است.')
  uid,salt,pw=row
  if not hmac.compare_digest(self.derive(password,salt),pw):raise ValueError('نام کاربری یا رمز اشتباه است.')
  token=secrets.token_urlsafe(36);csrf=secrets.token_urlsafe(30)
  with self.connection() as c:
   c.execute('DELETE FROM logins WHERE expires<?',(int(time.time()),))
   c.execute('INSERT INTO logins VALUES (?,?,?,?)',(self._hash(token),uid,csrf,int(time.time())+TTL))
  return token,csrf,uid
 @staticmethod
 def _hash(value):return hashlib.sha256(value.encode()).hexdigest()
 def get_session(self,cookie_header):
  try:
   cookies=SimpleCookie();cookies.load(cookie_header or '');token=cookies['chi_session'].value
  except (KeyError,ValueError):return None
  with self.connection() as c:row=c.execute('SELECT account_id,csrf FROM logins WHERE token_hash=? AND expires>?',(self._hash(token),int(time.time()))).fetchone()
  return {'user_id':row[0],'csrf':row[1],'token':token} if row else None
 def logout(self,token):
  with self.connection() as c:c.execute('DELETE FROM logins WHERE token_hash=?',(self._hash(token),))
 def own(self,uid,sid):
  with self.connection() as c:c.execute('INSERT INTO journey_owners VALUES (?,?)',(sid,uid))
 def allowed(self,uid,sid):
  if not isinstance(sid,str):return False
  with self.connection() as c:row=c.execute('SELECT 1 FROM journey_owners WHERE account_id=? AND journey_id=?',(uid,sid)).fetchone()
  return bool(row)
 def unown(self,uid,sid):
  with self.connection() as c:c.execute('DELETE FROM journey_owners WHERE account_id=? AND journey_id=?',(uid,sid))
 def latest(self,uid):
  with self.connection() as c:row=c.execute('SELECT journey_id FROM journey_owners WHERE account_id=? ORDER BY rowid DESC LIMIT 1',(uid,)).fetchone()
  return row[0] if row else None
 def record_consent(self,uid):
  with self.connection() as c:c.execute('INSERT INTO consents VALUES (?,?,?)',(uid,int(time.time()),'pilot-v1'))
 def account_password_ok(self,uid,password):
  if not isinstance(password,str):return False
  with self.connection() as c:row=c.execute('SELECT salt,pw_hash FROM accounts WHERE id=?',(uid,)).fetchone()
  return bool(row and hmac.compare_digest(self.derive(password,row[0]),row[1]))
 def delete_account(self,uid):
  with self.lock:
   with self.connection() as c:
    ids=[row[0] for row in c.execute('SELECT journey_id FROM journey_owners WHERE account_id=?',(uid,))]
   with self.connection() as c:
    c.execute('DELETE FROM journey_owners WHERE account_id=?',(uid,))
    c.execute('DELETE FROM logins WHERE account_id=?',(uid,))
    c.execute('DELETE FROM consents WHERE account_id=?',(uid,))
    c.execute('DELETE FROM quotas WHERE account_id=?',(uid,))
    c.execute('DELETE FROM accounts WHERE id=?',(uid,))
   return ids
 def charge(self,uid):
  day=time.strftime('%Y-%m-%d',time.gmtime());limit=int(os.environ.get('CHI_DAILY_AI_LIMIT','40'))
  with self.lock:
   with self.connection() as c:
    row=c.execute('SELECT used FROM quotas WHERE account_id=? AND day=?',(uid,day)).fetchone()
    if row and row[0]>=limit:raise ValueError('سقف استفاده روزانه از AI تمام شده است.')
    c.execute('INSERT INTO quotas (account_id,day,used) VALUES (?,?,1) ON CONFLICT(account_id,day) DO UPDATE SET used=used+1',(uid,day))
