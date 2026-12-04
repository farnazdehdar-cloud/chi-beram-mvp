"""Local-only SQLite persistence for the V1.2 pilot; anonymous bearer session IDs.
Not safe to expose publicly without authentication, TLS, access controls and consent review.
"""
from __future__ import annotations
import json,sqlite3,secrets,threading,time,os
from copy import deepcopy
from pathlib import Path
from ai_engine import AIError
from v12_engine import next_question,information_coverage,extract_v12,MAX_QUESTIONS,MIN_QUESTIONS
from report_engine import apply_review,generate
from activities import ACTIVITIES

DEFAULT_WEIGHTS={'علاقه شخصی':35,'تناسب با توانایی‌ها':25,'استقلال شغلی':20,'درآمد آینده':20}
BASIC_FIELDS={'name','academic_track','decision_stage','candidate_interests','time_to_decision','primary_concern','city','study_city','rank','exam_score','quota','eligibility','preferred_majors','rejected_majors','family_view','career_preferences','study_preferences','phone'}

class V12Store:
 def __init__(self,path=None,coach=next_question,extractor=extract_v12,coverage=information_coverage):
  self.path=str(path or (Path(os.environ.get('CHI_DB_DIR') or (Path(__file__).parent/'local_data'))/'students.sqlite3'))
  Path(self.path).parent.mkdir(parents=True,exist_ok=True)
  self.lock=threading.RLock()
  self.coach=coach;self.extractor=extractor;self.coverage=coverage
  with self._connect() as con:
   con.execute('CREATE TABLE IF NOT EXISTS journeys(id TEXT PRIMARY KEY, created INTEGER NOT NULL, updated INTEGER NOT NULL, payload TEXT NOT NULL)')
 def _connect(self):
  con=sqlite3.connect(self.path,timeout=10)
  con.execute('PRAGMA busy_timeout=10000')
  return con
 def _load(self,sid):
  if not isinstance(sid,str) or not 15<=len(sid)<=100:raise ValueError('شناسه جلسه نامعتبر است.')
  with self._connect() as con:row=con.execute('SELECT payload FROM journeys WHERE id=?',(sid,)).fetchone()
  if row is None:raise ValueError('مسیر ذخیره‌شده یافت نشد.')
  return json.loads(row[0])
 def _save(self,sid,s):
  with self._connect() as con:
   con.execute('UPDATE journeys SET payload=?,updated=? WHERE id=?',(json.dumps(s,ensure_ascii=False),int(time.time()),sid))
 def start(self,basic):
  if not isinstance(basic,dict):raise ValueError('اطلاعات اولیه نامعتبر است.')
  safe={k:v for k,v in basic.items() if k in BASIC_FIELDS}
  for k,v in safe.items():
   if isinstance(v,str) and len(v)>400:raise ValueError('مقدار ورودی بیش از حد طولانی است.')
   if isinstance(v,list) and (len(v)>12 or any(not isinstance(x,str) or len(x)>160 for x in v)):
    raise ValueError('گزینه‌های ورودی نامعتبر است.')
   if not (v is None or isinstance(v,(str,int,float,list))):raise ValueError('نوع داده نامعتبر است.')
  for k in ('academic_track','decision_stage','time_to_decision','primary_concern'):
   if not safe.get(k):raise ValueError('پنج سؤال اولیه را تکمیل کن.')
  # The fifth fixed question is interested majors: 'هنوز نمی‌دانم' is a valid response.
  if not safe.get('candidate_interests'):raise ValueError('رشته‌های موردعلاقه یا «هنوز نمی‌دانم» را انتخاب کن.')
  sid=secrets.token_urlsafe(32)
  first=self.coach([],1,safe)
  s={'basic':safe,'stage':'interview','questions':[first],'student_answers':[],
     'profile':None,'reviewed_profile':None,'report':None,'coverage':None,
     'weights':deepcopy(DEFAULT_WEIGHTS),'activities':[], 'extraction_mode':None,'created':int(time.time())}
  with self.lock:
   with self._connect() as con:
    con.execute('INSERT INTO journeys VALUES (?,?,?,?)',(sid,int(time.time()),int(time.time()),json.dumps(s,ensure_ascii=False)))
  return self._public(sid,s)
 def _public(self,sid,s):
  n=len(s['questions'])
  return {'session_id':sid,'stage':s['stage'],'basic':deepcopy(s['basic']),
          'question_number':n,'max_questions':MAX_QUESTIONS,
          'coach_message':s['questions'][-1] if s['stage']=='interview' and s['questions'] else None,
          'questions':deepcopy(s['questions']), 'student_answers':deepcopy(s['student_answers']),
          'coverage':deepcopy(s['coverage']),'profile':deepcopy(s['profile']),
          'reviewed_profile':deepcopy(s['reviewed_profile']),'report':deepcopy(s['report']),
          'weights':deepcopy(s['weights']),'activities':deepcopy(s['activities']),
          'extraction_mode':s.get('extraction_mode')}
 def state(self,sid):return self._public(sid,self._load(sid))
 def reply(self,sid,answer):
  if not isinstance(answer,str) or not 1<=len(answer.strip())<=1800:raise ValueError('پاسخ باید بین ۱ تا ۱۸۰۰ حرف باشد.')
  with self.lock:
   s=self._load(sid)
   if s['stage']!='interview':raise ValueError('مصاحبه در این مرحله فعال نیست.')
   s['student_answers'].append(answer.strip())
   n=len(s['student_answers'])
   s['stage']='extracting' # commit answer before model operations, enabling retry
   self._save(sid,s)
   if n>=MIN_QUESTIONS:
    evaluation=self.coverage(s['student_answers'],s['basic'])
    s['coverage']=evaluation
    if evaluation['sufficient'] or n>=MAX_QUESTIONS:
     self._save(sid,s)
     return self._extract(sid,s)
   messages=[]
   for idx,question in enumerate(s['questions']):
    messages.append({'role':'assistant','content':question})
    if idx<len(s['student_answers']):messages.append({'role':'user','content':s['student_answers'][idx]})
   question=self.coach(messages,n+1,s['basic'])
   s['questions'].append(question)
   s['stage']='interview';self._save(sid,s)
   return self._public(sid,s)
 def _extract(self,sid,s):
  from v12_engine import conservative_profile
  from ai_engine import ExtractionError
  try:
   profile=self.extractor(s['student_answers'],s['basic'])
   s['extraction_mode']='ai'
  except (ExtractionError,AIError,ValueError,TypeError,KeyError):
   # Explicitly labeled evidence-only fallback. No AI interpretations or invented quotes.
   profile=conservative_profile(s['student_answers'],s['basic'])
   s['extraction_mode']='verbatim_fallback'
  s['profile']=profile;s['stage']='review';self._save(sid,s)
  return self._public(sid,s)
 def retry(self,sid):
  with self.lock:
   s=self._load(sid)
   if s['stage']!='extracting':raise ValueError('در این مرحله نمی‌توان استخراج را تکرار کرد.')
   return self._extract(sid,s)
 def continue_interview(self,sid):
  # Recovery only after a transient next-question/coverage failure.
  with self.lock:
   s=self._load(sid)
   if s['stage']!='extracting' or len(s['student_answers'])>=MAX_QUESTIONS:raise ValueError('ادامه مصاحبه ممکن نیست.')
   messages=[]
   for idx,q in enumerate(s['questions']):
    messages.append({'role':'assistant','content':q})
    if idx<len(s['student_answers']):messages.append({'role':'user','content':s['student_answers'][idx]})
   q=self.coach(messages,len(s['student_answers'])+1,s['basic']);s['questions'].append(q);s['stage']='interview';self._save(sid,s)
   return self._public(sid,s)
 def end_early(self,sid):
  with self.lock:
   s=self._load(sid)
   if s['stage']!='interview' or not s['student_answers']:raise ValueError('ابتدا حداقل یک پاسخ ثبت کن.')
   s['stage']='extracting';self._save(sid,s)
   return self._extract(sid,s)
 def review(self,sid,decisions):
  with self.lock:
   s=self._load(sid)
   if s['stage']!='review':raise ValueError('پروفایل در وضعیت بازبینی نیست.')
   reviewed=apply_review(s['profile'],decisions)
   report=generate(reviewed)
   if report['status']!='ready':raise ValueError(report['message'])
   s['reviewed_profile']=reviewed;s['report']=report;s['stage']='report'
   self._save(sid,s)
   return self._public(sid,s)
 def edit_profile(self,sid,decisions):
  with self.lock:
   s=self._load(sid)
   if s['stage']!='report':raise ValueError('ابتدا بازبینی اولیه را تکمیل کن.')
   reviewed=apply_review(s['reviewed_profile'],decisions)
   report=generate(reviewed)
   if report['status']!='ready':raise ValueError(report['message'])
   s['reviewed_profile']=reviewed;s['report']=report;self._save(sid,s)
   return self._public(sid,s)
 def basic_update(self,sid,data):
  if not isinstance(data,dict):raise ValueError('اطلاعات پایه نامعتبر است.')
  for key,val in data.items():
   if key not in BASIC_FIELDS:raise ValueError('فیلد غیرمجاز: '+key)
   if isinstance(val,str) and len(val)>400:raise ValueError('مقدار بیش از حد مجاز است.')
   if isinstance(val,list) and (len(val)>12 or any(not isinstance(x,str) or len(x)>160 for x in val)):raise ValueError('لیست نامعتبر است.')
   if not (val is None or isinstance(val,(str,int,float,list))):raise ValueError('نوع داده نامعتبر است.')
  with self.lock:
   s=self._load(sid);s['basic'].update(data);self._save(sid,s);return self._public(sid,s)
 def weights_update(self,sid,weights):
  if not isinstance(weights,dict) or set(weights)!=set(DEFAULT_WEIGHTS):raise ValueError('چهار معیار باید مشخص باشند.')
  if any(type(x) is not int or x<0 or x>100 for x in weights.values()) or sum(weights.values())!=100:raise ValueError('جمع وزن‌ها باید ۱۰۰ باشد.')
  with self.lock:
   s=self._load(sid);s['weights']=deepcopy(weights);self._save(sid,s);return self._public(sid,s)
 def activity(self,sid,activity_id,answer,reflection):
  if activity_id not in ACTIVITIES:raise ValueError('فعالیت ناشناخته است.')
  if not isinstance(answer,str) or not 15<=len(answer.strip())<=2500:raise ValueError('پاسخ فعالیت ۱۵ تا ۲۵۰۰ نویسه باشد.')
  if not isinstance(reflection,str) or not 10<=len(reflection.strip())<=1500:raise ValueError('بازتاب فعالیت ۱۰ تا ۱۵۰۰ نویسه باشد.')
  with self.lock:
   s=self._load(sid)
   if s['stage'] not in ('review','report'):raise ValueError('فعالیت پس از مصاحبه انجام می‌شود.')
   record={'id':secrets.token_hex(8),'activity_id':activity_id,'title':ACTIVITIES[activity_id]['title'],
           'answer':answer.strip(),'reflection':reflection.strip(),'at':int(time.time())}
   s['activities'].append(record)
   # Add the student's OWN writing as provisional evidence. It is not proof of talent.
   # Preserve source and review_status; never infer a strength from task success.
   target=s['reviewed_profile'] if s['stage']=='report' else s['profile']
   from jsonschema import Draft202012Validator
   from ai_engine import SCHEMA
   for category,text,label in (
     ('preferences',answer.strip(),'پاسخ دانش‌آموز در تمرین'),
     ('interests',reflection.strip(),'بازتاب خوداظهاری پس از تمرین')):
    items=target['profile'][category]
    if len(items)<20:
     existing=[int(x['id'].rsplit('_',1)[-1]) for x in items if x['id'].rsplit('_',1)[-1].isdigit()]
     item_id=f'{category}_{max(existing,default=0)+1:03d}'
     items.append({'id':item_id,'value':f'{label} «{ACTIVITIES[activity_id]["title"]}»: {text[:320]}',
       'evidence':text[:1000], 'evidence_type':'direct_statement','review_status':'extracted'})
   Draft202012Validator(SCHEMA).validate(target)
   if s['stage']=='report':
    s['reviewed_profile']=target
    s['report']=generate(target)
   else:s['profile']=target
   self._save(sid,s)
   return self._public(sid,s)
 def delete(self,sid):
  with self.lock:
   self._load(sid)
   with self._connect() as con:con.execute('DELETE FROM journeys WHERE id=?',(sid,))
  return {'deleted':True}
