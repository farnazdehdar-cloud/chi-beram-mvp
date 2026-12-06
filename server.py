"""Local no-cloud report MVP: python server.py [port] (localhost-only)."""
import json, sys, os, secrets, hmac
from ai_engine import configured, AIError
from llm_providers import provider_status, generate as generate_llm, ProviderError
from activities import ACTIVITIES
from ai_sessions import SessionStore
from v12_store import V12Store
from auth_gate import AuthGate
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from report_engine import generate as generate_report, apply_review, PROFILE_SCHEMA, REPORT_SCHEMA
BASE=Path(__file__).parent
STORE=SessionStore()
V12=V12Store()
PUBLIC=os.environ.get("CHI_PUBLIC_MODE")=="1"
AUTH=AuthGate() if PUBLIC else None
if PUBLIC and len(os.environ.get("CHI_INVITE_CODE", ""))<16:
    raise RuntimeError("CHI_INVITE_CODE (at least 16 characters) required in public mode")
if PUBLIC and os.environ.get("CHI_COOKIE_SECURE","1")!="1" and os.environ.get("CHI_ALLOW_INSECURE_TEST")!="1":
    raise RuntimeError("HTTPS cookies required unless explicit local test")
# Legacy patch point retained for older test doubles.
generate=generate_llm
SAMPLE_PROFILE_PATH = BASE / 'AI_Major_Clarity_Coach_Test03_Profile_v0.1.json'
START = json.loads(SAMPLE_PROFILE_PATH.read_text(encoding='utf8')) if SAMPLE_PROFILE_PATH.is_file() else None

class Handler(BaseHTTPRequestHandler):
    def _json(self,data,code=200):
        body=json.dumps(data,ensure_ascii=False).encode('utf8');self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'");self.end_headers();self.wfile.write(body)
    def _file(self,name,mime):
        p=BASE/'static'/name
        data=p.read_bytes()
        csp="default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"
        if name=='v12.html':
            # Free-tier cold starts can delay independent asset requests.
            # Ship the essential CSS and JS with the initial HTML response.
            import hashlib, base64
            html=data.decode('utf8')
            if PUBLIC:
                # Do not expose onboarding before authentication check completes.
                html=html.replace('id="authGate" class="auth-gate hidden"','id="authGate" class="auth-gate"')
                html=html.replace('<main id="mainApp">','<main id="mainApp" class="hidden">')
            css=(BASE/'static'/'v12_theme.css').read_text(encoding='utf8')
            script=(BASE/'static'/'v12.js').read_text(encoding='utf8')
            if PUBLIC:
                # The auth state is bundled with the initial HTML, avoiding
                # network timeouts before the login form becomes usable.
                identity=self._identity()
                auth_bootstrap={
                    'public_mode':True,
                    'authenticated':bool(identity),
                    'csrf':identity['csrf'] if identity else None,
                    'latest_session':AUTH.latest(identity['user_id']) if identity else None
                }
                safe_bootstrap=json.dumps(auth_bootstrap,ensure_ascii=False).replace('<','\\u003c')
                script=script.replace('const SERVER_AUTH_BOOTSTRAP=null;',
                                      'const SERVER_AUTH_BOOTSTRAP='+safe_bootstrap+';')
            html=html.replace('<link rel="stylesheet" href="/static/v12_theme.css">','<style>'+css+'</style>')
            html=html.replace('<script src="/static/v12.js"></script>','<script>'+script+'</script>')
            digest=base64.b64encode(hashlib.sha256(script.encode('utf8')).digest()).decode('ascii')
            csp=csp.replace("script-src 'self'","script-src 'self' 'sha256-"+digest+"'")
            data=html.encode('utf8')
        if name=='demo.html':
            # Allow the self-contained demo script with a strict hash-based CSP.
            import hashlib, base64, re
            match=re.search(rb'<script>(.*?)</script>',data,re.DOTALL)
            if match:
                digest=base64.b64encode(hashlib.sha256(match.group(1)).digest()).decode('ascii')
                csp=csp.replace("script-src 'self'","script-src 'self' 'sha256-"+digest+"'")
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',csp)
        self.end_headers()
        self.wfile.write(data)
    def _identity(self):
        return AUTH.get_session(self.headers.get('Cookie','')) if PUBLIC else None
    def _cookie(self,token,clear=False):
        secure='; Secure' if os.environ.get('CHI_COOKIE_SECURE','1')=='1' else ''
        age='Max-Age=0' if clear else 'Max-Age=604800'
        self.send_header('Set-Cookie',f'chi_session={token}; Path=/; HttpOnly; SameSite=Lax; {age}{secure}')
    def _auth_result(self,token,csrf,uid):
        data=json.dumps({'authenticated':True,'csrf':csrf,'user_id':uid},ensure_ascii=False).encode()
        self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self._cookie(token);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def _same_origin(self):
        origin=self.headers.get('Origin')
        if not origin:return False
        from urllib.parse import urlparse as parse
        parsed=parse(origin)
        host=self.headers.get('Host','').lower()
        if parsed.netloc.lower()!=host:return False
        return parsed.scheme==('https' if os.environ.get('CHI_COOKIE_SECURE','1')=='1' else 'http')
    def do_GET(self):
        path=urlparse(self.path).path
        if path=='/':return self._file('v12.html','text/html; charset=utf-8')
        if path=='/demo':return self._file('demo.html','text/html; charset=utf-8')
        if path=='/legacy':
            if PUBLIC:return self._json({'error':'not_found'},404)
            return self._file('index.html','text/html; charset=utf-8')
        if path=='/static/v12_theme.css':return self._file('v12_theme.css','text/css; charset=utf-8')
        if path=='/static/v12.js':return self._file('v12.js','text/javascript; charset=utf-8')
        if path=='/static/app.js':return self._file('app.js','text/javascript; charset=utf-8')
        if path=='/static/ai.js':return self._file('ai.js','text/javascript; charset=utf-8')
        if path=='/api/auth/config':return self._json({'public_mode':PUBLIC})
        if path=='/api/auth/session':
            ident=self._identity()
            return self._json({'authenticated':bool(ident),'csrf':ident['csrf'] if ident else None,'latest_session':AUTH.latest(ident['user_id']) if ident else None})
        if path=='/api/v12/activities':return self._json({'activities':list(ACTIVITIES.values())})
        if path=='/api/sample-profile':return self._json({'error':'not_found'},404) if PUBLIC else self._json(START)
        if path=='/api/activities':return self._json({'error':'not_found'},404) if PUBLIC else self._json({'activities':list(ACTIVITIES.values())})
        if path=='/api/health':return self._json({'ok':True,'mode':'invitation-only pilot'} if PUBLIC else {'ok':True,'mode':'local pilot','llm_configured':configured(),'provider':provider_status()['provider'],'model':provider_status()['model'],'llm_called_in_this_request':False,'profile_review_mode':'demo/server-held sessions'})
        self._json({'error':'not_found'},404)
    def _form_error(self,message):
        from html import escape
        msg=escape(str(message)[:240])
        doc=('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width, initial-scale=1">'
             '<title>خطا در ورود | چی برم؟</title>'
             '<main style="font:18px Tahoma,sans-serif;max-width:560px;margin:12vh auto;padding:24px;line-height:2">'
             '<h2>ورود یا ثبت‌نام انجام نشد</h2><p>'+msg+'</p>'
             '<a href="/">بازگشت به فرم ورود</a></main></html>').encode('utf-8')
        self.send_response(400)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(doc)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(doc)
    def _form_auth(self,path):
        # Native same-origin form POST fallback avoids JavaScript fetch timeouts.
        from urllib.parse import parse_qs
        try:
            if not PUBLIC:return self._form_error('این روش ورود فقط در نسخه آنلاین فعال است.')
            if not self._same_origin():return self._form_error('مبدأ درخواست معتبر نیست. صفحه را از آدرس اصلی سایت باز کن.')
            sz=int(self.headers.get('Content-Length','0'))
            if sz<1 or sz>4096:return self._form_error('اطلاعات فرم معتبر نیست.')
            if not self.headers.get('Content-Type','').lower().startswith('application/x-www-form-urlencoded'):
                return self._form_error('نوع داده فرم معتبر نیست.')
            fields=parse_qs(self.rfile.read(sz).decode('utf-8'),keep_blank_values=True)
            val=lambda key: fields.get(key,[''])[0]
            AUTH.rate_limit(('auth',self.client_address[0]),limit=12)
            if path.endswith('/register'):
                token,csrf,uid=AUTH.register(val('username'),val('password'),val('invite'))
            else:
                token,csrf,uid=AUTH.login(val('username'),val('password'))
            self.send_response(303)
            self.send_header('Location','/')
            self._cookie(token)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length','0')
            self.end_headers()
        except (ValueError,TypeError,KeyError,UnicodeDecodeError) as err:
            self._form_error(str(err))
        except Exception:
            self._form_error('خطای داخلی ورود. از صفحه اصلی دوباره امتحان کن.')
    def do_POST(self):
        try:
            path=urlparse(self.path).path
            if path in ('/api/auth/form/login','/api/auth/form/register'):
                return self._form_auth(path)
            sz=int(self.headers.get('Content-Length','0'))
            if sz<1 or sz>500000:raise ValueError('payload too large or empty')
            body=json.loads(self.rfile.read(sz).decode('utf8'))
            path=urlparse(self.path).path
            if PUBLIC:
                if path in ('/api/auth/register','/api/auth/login'):
                    AUTH.rate_limit(('auth',self.client_address[0]),limit=12)
                    if not self._same_origin():return self._json({'error':'origin_not_allowed'},403)
                    if path.endswith('/register'):
                        token,csrf,uid=AUTH.register(body.get('username'),body.get('password'),body.get('invite'))
                    else:token,csrf,uid=AUTH.login(body.get('username'),body.get('password'))
                    return self._auth_result(token,csrf,uid)
                ident=self._identity()
                if not ident:return self._json({'error':'ورود لازم است.'},401)
                if not self._same_origin() or not hmac.compare_digest(self.headers.get('X-CHI-CSRF',''),ident['csrf']):
                    return self._json({'error':'درخواست غیرمجاز است.'},403)
                if path=='/api/auth/delete-account':
                    if body.get('confirm') != 'DELETE' or not AUTH.account_password_ok(ident['user_id'],body.get('password')):
                        return self._json({'error':'تأیید یا رمز عبور معتبر نیست.'},400)
                    for sid in AUTH.delete_account(ident['user_id']):
                        try:V12.delete(sid)
                        except ValueError:pass
                    data=b'{"deleted":true}'
                    self.send_response(200);self.send_header('Content-Type','application/json');self._cookie('',True);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
                if path=='/api/auth/logout':
                    AUTH.logout(ident['token'])
                    data=b'{"authenticated":false}'
                    self.send_response(200);self.send_header('Content-Type','application/json');self._cookie('',True);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
                if not path.startswith('/api/v12/'):
                    return self._json({'error':'not_found'},404)
                if path!='/api/v12/start' and not AUTH.allowed(ident['user_id'],body.get('session_id')):
                    return self._json({'error':'مسیر در دسترس نیست.'},404)
                if path=='/api/v12/start' and body.get('ai_consent') is not True:
                    return self._json({'error':'برای استفاده از کوچ AI، موافقت با ارسال پاسخ‌ها به ارائه‌دهنده مدل لازم است.'},400)
                if path in ('/api/v12/start','/api/v12/reply','/api/v12/retry','/api/v12/continue','/api/v12/end'):
                    AUTH.charge(ident['user_id'])
            if path.startswith('/api/v12/'):
                if path=='/api/v12/start':
                    out=V12.start(body.get('basic',{}))
                    if PUBLIC:
                        AUTH.own(ident['user_id'],out['session_id'])
                        AUTH.record_consent(ident['user_id'])
                elif path=='/api/v12/state':out=V12.state(body['session_id'])
                elif path=='/api/v12/reply':out=V12.reply(body['session_id'],body['answer'])
                elif path=='/api/v12/retry':out=V12.retry(body['session_id'])
                elif path=='/api/v12/continue':out=V12.continue_interview(body['session_id'])
                elif path=='/api/v12/end':out=V12.end_early(body['session_id'])
                elif path=='/api/v12/review':out=V12.review(body['session_id'],body['decisions'])
                elif path=='/api/v12/edit-profile':out=V12.edit_profile(body['session_id'],body['decisions'])
                elif path=='/api/v12/basic':out=V12.basic_update(body['session_id'],body['data'])
                elif path=='/api/v12/weights':out=V12.weights_update(body['session_id'],body['weights'])
                elif path=='/api/v12/activity':out=V12.activity(body['session_id'],body['activity_id'],body['answer'],body['reflection'])
                elif path=='/api/v12/delete':
                    out=V12.delete(body['session_id'])
                    if PUBLIC:AUTH.unown(ident['user_id'],body['session_id'])
                else:return self._json({'error':'not_found'},404)
            elif path=='/api/llm/check':
                if body.get('consent') is not True:raise ValueError('برای فراخوانی آزمایشی مدل، رضایت صریح لازم است.')
                if not configured():return self._json({'error':'ابتدا ارائه‌دهنده و کلید API را تنظیم کن.'},503)
                reply=generate([{'role':'user','content':'فقط واژه «آماده» را به زبان فارسی بنویس.'}], )
                status=provider_status()
                out={'success':True,'provider':status['provider'],'model':status['model'],'reply':reply[:150]}
            elif path=='/api/ai/start':
                if not configured():return self._json({'error':'مدل تنظیم نشده؛ Gemini / OpenRouter یا Ollama را مطابق README تنظیم کن.'},503)
                out=STORE.start()
            elif path=='/api/ai/reply':out=STORE.reply(body['session_id'],body['answer'])
            elif path=='/api/ai/retry-extraction':out=STORE.retry_extraction(body['session_id'])
            elif path=='/api/ai/stop':out=STORE.stop(body['session_id'])
            elif path=='/api/ai/review':out=STORE.review(body['session_id'],body['decisions'])
            elif path=='/api/ai/activity':out=STORE.do_activity(body['session_id'],body['activity_id'],body['answer'],body['reflection'])
            elif path=='/api/ai/challenge':out=STORE.challenge(body['session_id'],body['major'],body['supporting'],body['conflicting'],body['reflection'])
            elif path=='/api/ai/state':out=STORE.state(body['session_id'])
            elif path=='/api/report':out=generate_report(body)
            elif path=='/api/review':
                if body.get('profile',{}).get('review_completed'):raise ValueError('cannot edit already-finalized source in this demo')
                reviewed=apply_review(body['profile'],body['decisions'])
                out={'reviewed_profile':reviewed,'report':generate_report(reviewed)}
            else:return self._json({'error':'not_found'},404)
            self._json(out)
        except (AIError,ProviderError) as e:self._json({'error':str(e)},502)
        except (ValueError,KeyError,TypeError,json.JSONDecodeError) as e:self._json({'error':str(e)},400)
        except Exception as e:
            if PUBLIC:self._json({'error':'خطای پردازش درخواست.'},422)
            else:self._json({'error':'validation failed','detail':str(e)[:180]},422)
    def log_message(self,*args):pass

if __name__=='__main__':
    port=int(sys.argv[1]) if len(sys.argv)>1 else 8765
    port=int(os.environ.get('PORT',port))
    host='0.0.0.0' if PUBLIC else '127.0.0.1'
    print(f'Chi Beram MVP: {host}:{port} / public_mode={PUBLIC}',flush=True)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
