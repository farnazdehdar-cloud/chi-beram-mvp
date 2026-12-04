"""Bounded, in-memory local pilot session manager. No durable PII/session persistence."""
from __future__ import annotations
import secrets
import threading
import time
from dataclasses import dataclass,field
from copy import deepcopy
from ai_engine import coach_question, extract_profile
from report_engine import apply_review,generate
from activities import ACTIVITIES

TTL=60*60
MAX_SESSIONS=24

@dataclass
class Session:
    created: float=field(default_factory=time.monotonic)
    updated: float=field(default_factory=time.monotonic)
    questions: int=0
    messages: list=field(default_factory=list)
    student_answers: list=field(default_factory=list)
    stage: str='interview'
    profile: dict|None=None
    reviewed_profile: dict|None=None
    report: dict|None=None
    completed_activities: set=field(default_factory=set)
    challenges: list=field(default_factory=list)
    lock: threading.RLock=field(default_factory=threading.RLock)

class SessionStore:
    def __init__(self,coach=coach_question,extractor=extract_profile):
        self.sessions={};self.lock=threading.RLock();self.coach=coach;self.extractor=extractor
    def _get(self,session_id):
        with self.lock:
            for sid,s in list(self.sessions.items()):
                if time.monotonic()-s.updated>TTL:del self.sessions[sid]
            s=self.sessions.get(session_id)
        if s is None:raise ValueError('جلسه یافت نشد یا منقضی شده است. دوباره شروع کن.')
        return s
    def start(self):
        with self.lock:
            for sid,s in list(self.sessions.items()):
                if time.monotonic()-s.updated>TTL:del self.sessions[sid]
            if len(self.sessions)>=MAX_SESSIONS:raise ValueError('تعداد جلسات آزمایشی به سقف رسید.')
        question=self.coach([],1)
        session=Session(questions=1,messages=[{'role':'assistant','content':question}])
        sid=secrets.token_urlsafe(24)
        with self.lock:self.sessions[sid]=session
        return {'session_id':sid,'stage':'interview','question_number':1,'max_questions':6,'coach_message':question}
    def reply(self,sid,answer):
        if not isinstance(answer,str) or not answer.strip() or len(answer)>1800:
            raise ValueError('پاسخ را بین ۱ تا ۱۸۰۰ نویسه وارد کن.')
        session=self._get(sid)
        with session.lock:
            if session.stage!='interview':raise ValueError('مصاحبه این جلسه پایان یافته است.')
            new_messages=session.messages+[{'role':'user','content':answer.strip()}]
            new_answers=session.student_answers+[answer.strip()]
            if session.questions < 6:
                next_question=self.coach(new_messages,session.questions+1)
                session.messages=new_messages+[{'role':'assistant','content':next_question}]
                session.student_answers=new_answers;session.questions+=1;session.updated=time.monotonic()
                return {'stage':'interview','question_number':session.questions,'max_questions':6,'coach_message':next_question}
            # Commit last answer first; extractor failures can be retried, not re-answered.
            session.messages=new_messages;session.student_answers=new_answers;session.stage='extracting';session.updated=time.monotonic()
            return self._finish_extraction(session)
    def _finish_extraction(self,s):
        profile=self.extractor(s.student_answers)
        s.profile=deepcopy(profile);s.stage='review';s.updated=time.monotonic()
        return {'stage':'review','profile':deepcopy(s.profile),'question_number':s.questions}
    def stop(self,sid):
        s=self._get(sid)
        with s.lock:
            if s.stage!='interview':raise ValueError('این مصاحبه قبلاً پایان یافته است.')
            if not s.student_answers:
                s.stage='stopped';s.updated=time.monotonic()
                return {'stage':'stopped','message':'مصاحبه قبل از ثبت پاسخ متوقف شد.'}
            s.stage='extracting';s.updated=time.monotonic()
            return self._finish_extraction(s)
    def retry_extraction(self,sid):
        s=self._get(sid)
        with s.lock:
            if s.stage!='extracting':raise ValueError('مرحله استخراج فعال نیست.')
            return self._finish_extraction(s)
    def do_activity(self,sid,activity_id,answer,reflection):
        """Record a limited scenario response and self-reflection before Mirror review."""
        if activity_id not in ACTIVITIES:raise ValueError('شناسه فعالیت معتبر نیست.')
        if not isinstance(answer,str) or not 15<=len(answer.strip())<=2500:raise ValueError('پاسخ فعالیت باید بین ۱۵ تا ۲۵۰۰ نویسه باشد.')
        if not isinstance(reflection,str) or not 10<=len(reflection.strip())<=1500:raise ValueError('بازتاب تجربه باید بین ۱۰ تا ۱۵۰۰ نویسه باشد.')
        s=self._get(sid)
        with s.lock:
            if s.stage!='review':raise ValueError('فعالیت فقط قبل از ثبت بازبینی قابل انجام است.')
            if activity_id in s.completed_activities:raise ValueError('این فعالیت قبلاً در این جلسه ثبت شده است.')
            from jsonschema import Draft202012Validator
            from ai_engine import SCHEMA
            from copy import deepcopy
            updated=deepcopy(s.profile)
            def next_id(category):
                nums=[int(item['id'].split('_')[-1]) for item in updated['profile'][category] if item['id'].split('_')[-1].isdigit()]
                return f'{category}_{(max(nums,default=0)+1):03d}'
            # Explicitly categorize as what the student reported about a simulated task.
            updated['profile']['preferences'].append({
                'id':next_id('preferences'),'value':'پاسخ دانش‌آموز به سناریوی فرضی «'+ACTIVITIES[activity_id]['title']+'»: '+answer.strip()[:360],
                'evidence':answer.strip()[:1000], 'evidence_type':'direct_statement','review_status':'extracted'})
            updated['profile']['interests'].append({
                'id':next_id('interests'),'value':'بازتاب خوداظهاری پس از سناریوی فرضی «'+ACTIVITIES[activity_id]['title']+'»: '+reflection.strip()[:360],
                'evidence':reflection.strip()[:1000],'evidence_type':'direct_statement','review_status':'extracted'})
            Draft202012Validator(SCHEMA).validate(updated)
            s.profile=updated;s.completed_activities.add(activity_id);s.updated=time.monotonic()
            return {'stage':'review','profile':deepcopy(updated),'activity_completed':activity_id,'completed_activities':sorted(s.completed_activities)}

    def challenge(self,sid,major,supporting,conflicting,reflection):
        """Collect explicit student evidence both for and against a major hypothesis.
        These are student statements, not LLM diagnoses or proof of occupational fit.
        """
        from ai_engine import SCHEMA, ALLOWED_MAJORS
        from jsonschema import Draft202012Validator
        if major not in ALLOWED_MAJORS:raise ValueError('رشته انتخابی مجاز نیست.')
        for value in (supporting,conflicting,reflection):
            if not isinstance(value,str) or not 10<=len(value.strip())<=700:
                raise ValueError('هر پاسخ آزمون فرضیه باید بین ۱۰ تا ۷۰۰ نویسه باشد.')
        session=self._get(sid)
        with session.lock:
            if session.stage!='review':raise ValueError('آزمون فرضیه فقط پیش از ثبت Mirror ممکن است.')
            if any(c['major']==major for c in session.challenges):
                raise ValueError('برای این رشته قبلاً آزمون فرضیه ثبت شده است.')
            updated=deepcopy(session.profile)
            items=updated['profile']['uncertainties']
            nums=[int(i['id'].split('_')[-1]) for i in items if i['id'].split('_')[-1].isdigit()]
            n=max(nums,default=0)
            record={'major':major,'supporting':supporting.strip(),'conflicting':conflicting.strip(),'reflection':reflection.strip()}
            for label,value in [('شاهد موافق به روایت دانش‌آموز',supporting),('شاهد مخالف به روایت دانش‌آموز',conflicting),('جمع‌بندی بازتاب دانش‌آموز',reflection)]:
                n+=1
                items.append({'id':f'uncertainties_{n:03d}',
                    'value':f'{major} | {label}: {value.strip()[:360]}',
                    'evidence':value.strip(),'evidence_type':'direct_statement','review_status':'extracted'})
            Draft202012Validator(SCHEMA).validate(updated)
            session.profile=updated
            session.challenges.append(record)
            session.updated=time.monotonic()
            return {'stage':'review','profile':deepcopy(updated),'challenges':deepcopy(session.challenges)}

    def review(self,sid,decisions):
        s=self._get(sid)
        with s.lock:
            if s.stage!='review':raise ValueError('این جلسه آماده بازبینی نیست.')
            reviewed=apply_review(s.profile,decisions)
            report=generate(reviewed)
            if report['status']!='ready':raise ValueError(report['message'])
            s.reviewed_profile=reviewed;s.report=report;s.stage='report';s.updated=time.monotonic()
            return {'stage':'report','reviewed_profile':deepcopy(reviewed),'report':deepcopy(report)}
    def state(self,sid):
        s=self._get(sid)
        with s.lock:
            return {'stage':s.stage,'question_number':s.questions,'profile':deepcopy(s.profile) if s.stage=='review' else None,'completed_activities':sorted(s.completed_activities),'challenges':deepcopy(s.challenges),'report':deepcopy(s.report) if s.stage=='report' else None}
