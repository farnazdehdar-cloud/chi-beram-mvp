"""Provider adapter for the local pilot. Credentials remain server-side.
Supported: OpenRouter, Gemini generateContent, local Ollama. No test calls on import.
"""
import json, os, urllib.request, urllib.error

class ProviderError(Exception): pass


def provider_status():
    p=os.getenv('LLM_PROVIDER','openrouter').lower().strip()
    if p=='gemini':
        return {'provider':p,'configured':bool(os.getenv('GEMINI_API_KEY')),'model':os.getenv('GEMINI_MODEL','gemini-2.5-flash')}
    if p=='ollama':
        return {'provider':p,'configured':True,'model':os.getenv('OLLAMA_MODEL','llama3.2:3b')}
    if p=='openrouter':
        return {'provider':p,'configured':bool(os.getenv('OPENROUTER_API_KEY')) and bool(os.getenv('OPENROUTER_MODEL')),'model':os.getenv('OPENROUTER_MODEL','')}
    return {'provider':p,'configured':False,'model':''}


def _send(url, data, headers, timeout):
    req=urllib.request.Request(url, data=json.dumps(data,ensure_ascii=False).encode('utf8'),headers=headers,method='POST')
    try:
        with urllib.request.urlopen(req,timeout=timeout) as resp:return json.loads(resp.read(2_000_000))
    except urllib.error.HTTPError as err:
        messages={400:'درخواست مدل نامعتبر است.',401:'کلید API معتبر نیست.',402:'اعتبار حساب API کافی نیست.',403:'دسترسی API برای حساب یا منطقه شما مجاز نیست.',404:'آدرس یا نام مدل در دسترس نیست.',429:'محدودیت تعداد درخواست‌های مدل فعال شده است.',503:'سرویس مدل موقتاً در دسترس نیست.'}
        raise ProviderError(f'خطای HTTP {err.code}: '+messages.get(err.code,'پاسخ سرویس مدل با خطا مواجه شد.')) from None
    except (urllib.error.URLError,TimeoutError):raise ProviderError('اتصال به سرویس مدل برقرار نشد؛ اینترنت و آدرس سرویس را بررسی کن.') from None
    except (ValueError,TypeError):raise ProviderError('پاسخ سرویس مدل JSON معتبر نبود.') from None


def generate(messages, *, json_output=False, timeout=50):
    status=provider_status();provider=status['provider']
    if not status['configured']:raise ProviderError('کلید و مدل ارائه‌دهنده انتخابی هنوز تنظیم نشده‌اند.')
    if provider=='gemini':
        key=os.environ['GEMINI_API_KEY'];model=status['model']
        # Provider sends role/system as supported Gemini REST contents.
        system='\n\n'.join(m['content'] for m in messages if m['role']=='system')
        contents=[{'role':'model' if m['role']=='assistant' else 'user','parts':[{'text':m['content']}]} for m in messages if m['role']!='system']
        if not contents:contents=[{'role':'user','parts':[{'text':'مصاحبه را آغاز کن.'}]}]
        data={'systemInstruction':{'parts':[{'text':system}]},'contents':contents,
              'generationConfig':{'temperature':0.2,'maxOutputTokens':4000 if json_output else 1000}}
        if json_output:data['generationConfig']['responseMimeType']='application/json'
        response=_send('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',data,{'Content-Type':'application/json','x-goog-api-key':key},timeout)
        try: result=''.join(p.get('text','') for p in response['candidates'][0]['content']['parts'])
        except (KeyError,IndexError,TypeError):raise ProviderError('Gemini متن قابل استفاده برنگرداند؛ تنظیمات و فیلتر ایمنی مدل را بررسی کن.') from None
    elif provider=='ollama':
        host=os.getenv('OLLAMA_URL','http://127.0.0.1:11434').rstrip('/')
        if host not in ('http://127.0.0.1:11434','http://localhost:11434'):
            raise ProviderError('در نسخه محلی فقط Ollama روی localhost مجاز است.')
        data={'model':status['model'],'messages':messages,'stream':False,'options':{'temperature':0.2}}
        if json_output:data['format']='json'
        response=_send(host+'/api/chat',data,{'Content-Type':'application/json'},timeout)
        try:result=response['message']['content']
        except (KeyError,TypeError):raise ProviderError('Ollama پاسخ قابل خواندن نداد.') from None
    else:
        data={'model':status['model'],'messages':messages,'temperature':0.2,'max_tokens':4000 if json_output else 1000}
        if json_output:data['response_format']={'type':'json_object'}
        response=_send('https://openrouter.ai/api/v1/chat/completions',data,
          {'Content-Type':'application/json','Authorization':'Bearer '+os.environ['OPENROUTER_API_KEY'],'X-Title':'Major Clarity Local Pilot'},timeout)
        try:result=response['choices'][0]['message']['content']
        except (KeyError,IndexError,TypeError):raise ProviderError('OpenRouter پاسخ قابل خواندن نداد.') from None
        if isinstance(result,list):result=''.join(i.get('text','') for i in result if isinstance(i,dict))
    if not isinstance(result,str) or not result.strip():raise ProviderError('مدل متن خالی برگرداند.')
    return result.strip()
