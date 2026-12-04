"""Safety-gated deterministic report composer (not an LLM).
Uses only supplied profile values and evidence IDs. It intentionally makes no
unverified claims about curricula, salaries, admissions, or job prospects.
"""
from __future__ import annotations
import json
from pathlib import Path
from copy import deepcopy
from jsonschema import Draft202012Validator

HERE=Path(__file__).resolve().parent
PROFILE_SCHEMA=json.loads((HERE/'student_profile.schema.json').read_text(encoding='utf8'))
REPORT_SCHEMA=json.loads((HERE/'major_clarity_report.schema.json').read_text(encoding='utf8'))
CATS=['interests','strengths','values','preferences','constraints','major_knowledge','uncertainties']
SECTION_IDS=['interests_and_evidence','strengths_and_evidence','values_and_preferences','major_comparison','unknowns_and_questions','next_visible_step']
TITLES=['علاقه‌ها و شواهد','توانایی‌های گزارش‌شده و شواهد','ارزش‌ها و ترجیح‌ها','مقایسه دو رشته','اطلاعات نامعلوم و پرسش‌های باز','اقدام عملی بعدی']
MAJORS=['مهندسی کامپیوتر','مهندسی صنایع']

def point(text, ids=(), certainty='unknown'):
    return {'text':text,'evidence_item_ids':list(ids),'certainty':certainty}

def category_items(profile, cat):
    return [x for x in profile['profile'][cat] if x['review_status'] != 'rejected']

def certainty(item):
    if item['review_status']=='corrected':return 'student_corrected'
    if item['review_status']=='confirmed':return 'tentative_inference' if item['evidence_type']=='inference' else 'student_confirmed'
    return 'tentative_inference' if item['evidence_type']=='inference' else 'needs_verification'

def pts(items):
    return [point(x['value'],[x['id']],certainty(x)) for x in items]

def make_section(i,items,views=None):
    return {'id':SECTION_IDS[i],'title':TITLES[i],'points':items,'major_views':views or []}

def generate(profile):
    errors=list(Draft202012Validator(PROFILE_SCHEMA).iter_errors(profile))
    if errors:
        return {'report_version':'0.1','status':'invalid_profile','message':'ساختار پروفایل نامعتبر است.','report':None}
    if profile['review_completed'] is not True:
        return {'report_version':'0.1','status':'review_required','message':'پروفایل هنوز بازبینی و ثبت نهایی نشده است.','report':None}
    interest=pts(category_items(profile,'interests'))
    strength=pts(category_items(profile,'strengths'))
    vp=pts(category_items(profile,'values')+category_items(profile,'preferences')+category_items(profile,'constraints'))
    knowledge=pts(category_items(profile,'major_knowledge'))
    unknown=pts(category_items(profile,'uncertainties'))
    # Major cards MUST be derived from the latest reviewed data, not fixed claims.
    # Only explicitly named majors are attributed to individual major cards.
    major_items=category_items(profile,'major_knowledge')
    views=[]
    for major in MAJORS:
        token='کامپیوتر' if 'کامپیوتر' in major else 'صنایع'
        relevant=[x for x in major_items if token in x['value'] and not all(t in x['value'] for t in ('کامپیوتر','صنایع'))]
        said=pts(relevant)
        if not said:
            said=[point('برداشت مشخصی درباره این رشته در پروفایل بازبینی‌شده ثبت نشده است.',(), 'unknown')]
        # These are NOT claims that the student has failed to investigate.
        # The app has no external source/curriculum verification feature.
        missing=[point('میزان علاقه به فعالیت‌های عملی این رشته هنوز با یک تجربه مستقل در این برنامه سنجیده نشده است.',(), 'unknown'),
                 point('درستی اطلاعات مرتبط با سرفصل‌ها و مسیرهای شغلی با منابع مستقل در این برنامه راستی‌آزمایی نشده است.',(), 'needs_verification')]
        views.append({'name':major,'what_student_said':said,'what_remains_unknown':missing})
    if not interest:interest=[point('علاقه روشن و تأییدشده‌ای ثبت نشده است.')]
    if not strength:strength=[point('توانایی قابل استنادی هنوز ثبت نشده است.')]
    if not vp:vp=[point('ارزش یا ترجیح تأییدشده‌ای هنوز مشخص نیست.')]
    if not unknown:unknown=[point('برای تصمیم بهتر، تجربه عملی و شناخت محتوای هر دو رشته را بررسی کن.')]
    # Never elevate next_action to claimed student ability.
    # Make the next action tangible while preserving the student-provided suggestion.
    next_from_profile=(profile.get('next_action') or '').strip()
    action=('دو تمرین کوتاه انجام بده: (۱) برای مهندسی صنایع، گلوگاه یک فرایند ساده مثل صف سفارش را پیدا کن؛ '
            '(۲) برای مهندسی کامپیوتر، مراحل و حالت‌های خطای یک سامانه رزرو اتاق را طراحی کن. '
            'بعد از هر تمرین، علاقه، دشواری و سؤال‌های باقی‌مانده را ثبت کن؛ نتیجه را انتخاب قطعی تلقی نکن.')
    if next_from_profile:
        action+=' پیشنهاد اولیه ثبت‌شده در پروفایل: '+next_from_profile
    sections=[make_section(0,interest),make_section(1,strength),make_section(2,vp),make_section(3,knowledge,views),make_section(4,unknown),make_section(5,[point(action)])]
    result={'report_version':'0.1','status':'ready','message':'گزارش بر اساس پروفایل بازبینی‌شده تولید شد.',
      'report':{'headline':'گزارش شفاف‌سازی انتخاب میان مهندسی کامپیوتر و مهندسی صنایع',
      'limitations':'این گزارش انتخاب قطعی، امتیاز تناسب یا پیش‌بینی بازار کار نیست. گفته‌های دانش‌آموز را از واقعیت خارجی تأییدشده جدا نگه دار.',
      'sections':sections}}
    validate_report(result,profile)
    return result

def validate_report(report,profile):
    Draft202012Validator(REPORT_SCHEMA).validate(report)
    if report['status']=='ready':
        if not profile['review_completed']:raise ValueError('release gate violation')
        live={x['id'] for cat in CATS for x in profile['profile'][cat] if x['review_status']!='rejected'}
        for s in report['report']['sections']:
            for p in s['points']+[p for v in s['major_views'] for k in ('what_student_said','what_remains_unknown') for p in v[k]]:
                if not set(p['evidence_item_ids']).issubset(live):raise ValueError('rejected or missing evidence ID')
        majors=[v['name'] for v in report['report']['sections'][3]['major_views']]
        if majors!=MAJORS:raise ValueError('major comparison must be symmetric')
    return True

ALLOWED={'confirmed','corrected','rejected','extracted'}
def apply_review(original,decisions):
    """Explicit UI event. Each decision must cite an existing ID; corrections require text.
    Set review_completed only after the user performs a submit action and every item is
    considered or intentionally left extracted. The client must label leftover uncertainty.
    """
    src=deepcopy(original)
    indexed={i['id']:i for cat in CATS for i in src['profile'][cat]}
    if not isinstance(decisions,dict) or not decisions:raise ValueError('submit at least one review decision')
    for item_id,change in decisions.items():
        if item_id not in indexed:raise ValueError('unknown profile item id')
        if not isinstance(change,dict) or change.get('review_status') not in ALLOWED:raise ValueError('invalid review status')
        item=indexed[item_id]; state=change['review_status']
        if state=='corrected':
            val=change.get('value')
            if not isinstance(val,str) or not val.strip():raise ValueError('corrected value required')
            item['value']=val.strip()
        item['review_status']=state
    src['review_completed']=True
    Draft202012Validator(PROFILE_SCHEMA).validate(src)
    return src
