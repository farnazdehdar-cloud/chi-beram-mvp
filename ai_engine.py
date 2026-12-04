"""Optional OpenRouter-backed coach/extractor for the LOCAL MVP.
Never exposes secrets to the web client. No external network use without a key.
"""
from __future__ import annotations
import json
import os
import re
import urllib.error
import urllib.request
from copy import deepcopy
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
COACH_PROMPT = (ROOT / 'AI_Major_Clarity_Coach_v0.2.1.md').read_text(encoding='utf8').split('# Test Checklist')[0]
EXTRACTOR_PROMPT = (ROOT / 'profile_extractor_prompt.md').read_text(encoding='utf8')
SCHEMA = json.loads((ROOT / 'student_profile.schema.json').read_text(encoding='utf8'))
ALLOWED_MAJORS = ['مهندسی کامپیوتر', 'مهندسی صنایع']
CATEGORIES = ['interests','strengths','values','preferences','constraints','major_knowledge','uncertainties']

class AIError(Exception):
    pass

class NotConfigured(AIError):
    pass

class ModelError(AIError):
    pass

class ExtractionError(AIError):
    pass


from llm_providers import provider_status,generate,ProviderError

def configured():
    return provider_status()['configured']

def call_openrouter(messages, *, json_output=False, timeout=50):
    """Backward-compatible entry point; delegates to selected provider."""
    try:return generate(messages,json_output=json_output,timeout=timeout)
    except ProviderError as e:raise ModelError(str(e)) from None


# Explicit fallback questions keep a student from being blocked by model formatting failures.
# They are intentionally generic and do NOT pretend to be adaptive model output.
SAFE_QUESTIONS = (
    'می‌توانی از یک تجربه واقعی بگویی که در آن از حل یک مسئله لذت بردی؟',
    'در آن تجربه دقیقاً چه کاری انجام دادی و کدام بخش برایت جذاب‌تر بود؟',
    'وقتی مسئله سخت شد، چه راه‌هایی را امتحان کردی؟',
    'در کارهای گروهی بیشتر از تحلیل، برنامه‌ریزی یا ساختن کدام بخش لذت می‌بری؟',
    'وقتی آینده شغلی‌ات را تصور می‌کنی، چه چیزی برایت مهم‌تر است و چرا؟',
    'برای انتخاب بین مهندسی صنایع و کامپیوتر، هنوز درباره چه چیزی مطمئن نیستی؟',
)


def _valid_coach_question(value):
    return (isinstance(value, str) and bool(value.strip())
            and len(value.strip()) <= 1300
            and value.count('؟') + value.count('?') == 1)


def coach_question(messages, question_no, client=call_openrouter):
    if not 1 <= question_no <= 6:
        raise ValueError('six-question limit exceeded')
    context=(
        'TRUSTED APP CONTEXT: Student is a mathematics-track university entrance exam student, '
        'comparing only Computer Engineering and Industrial Engineering. Grade unknown. '
        'Do not assume professional experience. This is a local pilot. '
        f'This response MUST contain exactly one new interview question, question {question_no} of at most 6. '
        'No greeting after the first question; keep it concise, Persian, and neutral. '
        'Prioritize concrete experience. The last question must not ask a seventh follow-up. '
        'Output only the coach message and one question, not JSON. '
        'Do not include examples phrased as questions, enumerated alternatives, or multiple question marks.'
    )
    request=[{'role':'system','content':COACH_PROMPT+'\n\n'+context}]+messages
    for attempt in range(2):
        result=client(request,json_output=False)
        if _valid_coach_question(result):
            return result.strip()
        # The model did respond; this is a format violation, not an API credential error.
        # Re-ask just once with explicit feedback; do not leak model content to logs/UI.
        if attempt==0:
            request=request+[
                {'role':'assistant','content':result if isinstance(result,str) else ''},
                {'role':'user','content':(
                    'پاسخ قبلی با قالب مصاحبه سازگار نبود. فقط یک سؤال کوتاه فارسی '
                    'با دقیقاً یک علامت سؤال بنویس. هیچ سؤال یا توضیح دیگری اضافه نکن.'
                )},
            ]
    # The pilot remains usable if the provider repeatedly fails the one-question format.
    # The fallback is a fixed prompt, not evidence of a model-generated adaptive response.
    return SAFE_QUESTIONS[question_no-1]


def _load_json(raw):
    raw=raw.strip()
    if raw.startswith('```'):
        raw=re.sub(r'^```(?:json)?\s*','',raw)
        raw=re.sub(r'\s*```$','',raw)
    return json.loads(raw)


def validate_extraction(profile, student_messages):
    errors=list(Draft202012Validator(SCHEMA).iter_errors(profile))
    if errors:
        raise ExtractionError('پروفایل تولیدشده با Student Profile Schema سازگار نیست: '+errors[0].message[:120])
    if profile['review_completed'] is not False:
        raise ExtractionError('مدل حق ندارد بازبینی دانش‌آموز را تکمیل‌شده اعلام کند.')
    if profile['student_context']['academic_track']!='math':
        raise ExtractionError('رشته تحصیلی مورد اعتماد باید ریاضی باشد.')
    if profile['student_context']['grade'] is not None:
        raise ExtractionError('پایه تحصیلی بدون داده مورد اعتماد نباید حدس زده شود.')
    if profile['student_context']['candidate_major_names']!=ALLOWED_MAJORS:
        raise ExtractionError('خروجی باید فقط دو رشته مجاز را شامل شود.')
    if sorted([x['name'] for x in profile['candidate_majors']])!=sorted(ALLOWED_MAJORS):
        raise ExtractionError('رشته‌های پیشنهادی از محدوده آزمایش خارج است.')
    transcript='\n'.join(student_messages)
    all_ids=set()
    for cat in CATEGORIES:
        for item in profile['profile'][cat]:
            if item['review_status']!='extracted':
                raise ExtractionError('وضعیت اولیه همه موارد باید extracted باشد.')
            if item['id'] in all_ids:
                raise ExtractionError('شناسه پروفایل تکراری است.')
            all_ids.add(item['id'])
            if item['evidence_type']=='direct_statement':
                evidence=item.get('evidence')
                if not isinstance(evidence,str) or not evidence.strip() or evidence not in transcript:
                    raise ExtractionError('نقل‌قول مستقیم باید دقیقاً در پاسخ دانش‌آموز وجود داشته باشد.')
            elif item.get('evidence') is not None and item['evidence'] not in transcript:
                raise ExtractionError('شاهد استنباطی در پاسخ دانش‌آموز وجود ندارد.')
    for major in profile['candidate_majors']:
        if not set(major['evidence_item_ids']).issubset(all_ids):
            raise ExtractionError('ارجاع به شناسه مدرک ناموجود است.')
    return profile



def repair_profile_quotes(profile, student_messages):
    """Match evidence only against actual student-authored messages."""
    import difflib

    for category in CATEGORIES:
        for item in profile["profile"][category]:
            evidence = item.get("evidence")
            if not isinstance(evidence, str) or not evidence.strip():
                continue

            if any(evidence in msg for msg in student_messages):
                continue

            if item.get("evidence_type") != "direct_statement":
                item["evidence"] = None
                continue

            candidates = []
            for msg in student_messages:
                for sentence in re.split(r"[.!؟؛\\n]+", msg):
                    sentence = sentence.strip()
                    if sentence:
                        ratio = difflib.SequenceMatcher(
                            None, evidence.strip(), sentence
                        ).ratio()
                        candidates.append((ratio, sentence))

            if candidates:
                score, matched = max(candidates)
                if score >= 0.80:
                    item["evidence"] = matched
                    continue

            # Never fabricate or substitute unrelated quotes.
            # Validation will reject evidence that cannot be verified.
    return profile


def extract_profile(student_messages, client=call_openrouter):
    if not student_messages or len(student_messages)>6:
        raise ValueError('expected 1 to 6 student answers')
    trusted={ 'decision_stage':'comparing','academic_track':'math','grade':None,
              'candidate_major_names':ALLOWED_MAJORS}
    inputs={ 'trusted_student_context':trusted,
             'student_messages_in_order':student_messages,
             'note':'Student-authored messages only. App will own review_completed and review_status.' }
    prompt=EXTRACTOR_PROMPT+'\n\nUse EXACT student_profile.schema.json contract below and return a JSON object ONLY:\n'+json.dumps(SCHEMA,ensure_ascii=False)
    raw=client([{'role':'system','content':prompt},{'role':'user','content':json.dumps(inputs,ensure_ascii=False)}],json_output=True)
    try:
        result=_load_json(raw)
    except (json.JSONDecodeError,TypeError):
        raise ExtractionError('پروفایل استخراج‌شده JSON معتبر نیست.') from None
    repair_profile_quotes(result, student_messages)
    validate_extraction(result,student_messages)
    return result
