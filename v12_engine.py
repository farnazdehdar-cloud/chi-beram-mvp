"""MVP+ adaptive interview utilities; evidence-first, no admissions inference."""
import json,re
from ai_engine import (COACH_PROMPT,SCHEMA,CATEGORIES,ALLOWED_MAJORS,_load_json,
                       call_openrouter,validate_extraction,ExtractionError,ModelError,repair_profile_quotes)

MIN_QUESTIONS=4
MAX_QUESTIONS=8
DIMENSIONS={
 'experience':'تجربه واقعی و علاقه به فعالیت‌ها',
 'strength':'توانایی یا دشواری خوداظهاری',
 'work':'ترجیح نوع کار و محیط',
 'values':'اولویت‌ها و ارزش‌های انتخاب',
 'uncertainty':'ابهام‌ها و فشارهای تصمیم‌گیری',
}


def next_question(messages,number,basic,client=call_openrouter):
    if number<1 or number>MAX_QUESTIONS:raise ValueError('question cap')
    context=('You are interviewing a student in Persian. Ask exactly ONE clear question '
             'using exactly one question mark. Do not ask what is already answered. '
             'Do not presume engineering work experience. Ask for concrete experiences, '
             'preferences and doubts. Never recommend a major. '
             f'Question {number} of up to {MAX_QUESTIONS}. '
             'Basic onboarding is trusted user-provided context, not interview answers: '
             +json.dumps(basic,ensure_ascii=False))
    prompt=[{'role':'system','content':COACH_PROMPT.split('## Conversation contract')[0]+'\n'+context}]+messages
    try:
        for attempt in range(2):
            raw=client(prompt,json_output=False)
            if isinstance(raw,str) and raw.strip() and len(raw)<800 and raw.count('؟')+raw.count('?')==1:
                return raw.strip()
            prompt += [{'role':'user','content':'فقط یک سؤال فارسی با یک علامت سؤال بنویس.'}]
    except ModelError:raise
    from ai_engine import SAFE_QUESTIONS
    return SAFE_QUESTIONS[(number-1)%len(SAFE_QUESTIONS)]


def information_coverage(student_answers,basic,client=call_openrouter):
    """Strict model-supported coverage. No unverifiable category can count as covered."""
    if len(student_answers)<MIN_QUESTIONS:return {'sufficient':False,'covered':[],'missing':list(DIMENSIONS)}
    instr=('Evaluate information SUFFICIENCY only, not career suitability. Return JSON object '
           '{"evidence":{"experience":"literal quote or null","strength":"...",'
           '"work":"...","values":"...","uncertainty":"..."}}. '
           'A non-null quote MUST be an exact substring of a student-authored answer; '
           'never count basic onboarding alone, and never invent a quote. '
           'Use null if domain is insufficient. No other keys.')
    try:
        raw=client([{'role':'system','content':instr},
                    {'role':'user','content':json.dumps({'basic':basic,'student_answers':student_answers},ensure_ascii=False)}],json_output=True)
        obj=_load_json(raw)
        evidence=obj.get('evidence',{})
        transcript='\n'.join(student_answers)
        covered=[key for key in DIMENSIONS if isinstance(evidence.get(key),str) and len(evidence[key].strip())>=7 and evidence[key] in transcript]
    except (ValueError,TypeError,KeyError,ModelError):
        covered=[]
    return {'sufficient':len(covered)==len(DIMENSIONS),'covered':covered,
            'missing':[key for key in DIMENSIONS if key not in covered]}


def conservative_profile(student_answers,basic):
    """When extraction is unreliable, preserve student answers verbatim without guessing."""
    stage=basic.get('decision_stage','exploring')
    if stage not in ('no_idea','exploring','comparing','uncertain','unknown'):stage='exploring'
    track=basic.get('academic_track','unknown')
    if track not in ('math','other','unknown'):track='unknown'
    items=[{'id':f'uncertainties_{n:03d}',
            'value':('پاسخ ثبت‌شده شماره '+str(n)+'؛ هنوز دسته‌بندی و تفسیر نشده: '+answer[:350]),
            'evidence':answer[:1000], 'evidence_type':'direct_statement','review_status':'extracted'}
            for n,answer in enumerate(student_answers,1)]
    return {'schema_version':'0.1','student_context':{'decision_stage':stage,
             'academic_track':track,'grade':None,'candidate_major_names':ALLOWED_MAJORS},
           'profile':{k:items if k=='uncertainties' else [] for k in CATEGORIES},
           'candidate_majors':[{'name':major,'reason':'گزینه آزمایشی برای شناخت بیشتر؛ ارزیابی قطعی انجام نشده است.',
                  'evidence_item_ids':[],'review_status':'extracted'} for major in ALLOWED_MAJORS],
           'next_action':'تجربه فعالیت‌های کوتاه و بررسی شواهد جدید درباره دو رشته.',
           'review_completed':False}


def extract_v12(student_answers,basic,client=call_openrouter):
    if not 1<=len(student_answers)<=MAX_QUESTIONS:raise ValueError('answer count out of range')
    track='math' if basic.get('academic_track')=='math' else ('other' if basic.get('academic_track')=='other' else 'unknown')
    stage=basic.get('decision_stage','exploring')
    if stage not in ('no_idea','exploring','comparing','uncertain','unknown'):stage='exploring'
    trusted={'decision_stage':stage,'academic_track':track,'grade':None,'candidate_major_names':ALLOWED_MAJORS}
    # The extractor must not attribute basic-form values to interview answers.
    data={'trusted_student_context':trusted,'student_messages_in_order':student_answers,
          'additional_user_provided_basic_context':basic,'note':'Only quote literal student_messages_in_order. Basic-form facts are stored separately.'}
    raw=client([{'role':'system','content':
           'Return a JSON object ONLY following the schema. Every direct_statement must cite '
           'an EXACT substring of student_messages_in_order. If uncertain, omit item, or '
           'use evidence_type=inference and evidence=null. Never invent a quote. '
           'review_completed=false; all review_status=extracted. '+'\n'+
           json.dumps(SCHEMA,ensure_ascii=False)},
          {'role':'user','content':json.dumps(data,ensure_ascii=False)}],json_output=True)
    try:profile=_load_json(raw)
    except (ValueError,TypeError):raise ExtractionError('پاسخ مدل JSON معتبر نبود.') from None
    # Do NOT fuzzy replace evidence with an unrelated student sentence.
    transcript='\n'.join(student_answers)
    for category in CATEGORIES:
        for item in profile.get('profile',{}).get(category,[]):
            quote=item.get('evidence')
            if not isinstance(quote,str) or not quote or quote not in transcript:
                item['evidence']=None
                item['evidence_type']='inference'
    # Reuse schema checks but validate dynamic trusted context here rather than math-only legacy guard.
    from jsonschema import Draft202012Validator
    errors=list(Draft202012Validator(SCHEMA).iter_errors(profile))
    if errors:raise ExtractionError('ساختار پروفایل معتبر نیست: '+errors[0].message[:110])
    if profile.get('review_completed') is not False:raise ExtractionError('مدل اجازه تأیید پروفایل ندارد.')
    if profile['student_context']!=trusted:raise ExtractionError('اطلاعات پایه باید دقیقاً از ورودی مورد اعتماد گرفته شوند.')
    ids=set()
    for category in CATEGORIES:
        for item in profile['profile'][category]:
            if item['id'] in ids:raise ExtractionError('شناسه تکراری در پروفایل.')
            ids.add(item['id'])
            if item['review_status']!='extracted':raise ExtractionError('وضعیت بازبینی اولیه نامعتبر.')
    if sorted(x['name'] for x in profile['candidate_majors'])!=sorted(ALLOWED_MAJORS):
        raise ExtractionError('رشته‌های خارج از محدوده MVP مجاز نیستند.')
    if any(not set(m['evidence_item_ids']).issubset(ids) for m in profile['candidate_majors']):
        raise ExtractionError('ارجاع به شاهد ناموجود.')
    return profile
