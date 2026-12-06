'use strict';
(()=>{
const $=id=>document.getElementById(id);let session=null,data=null,decisions={},cognitiveDecisions={},busy=false,activityList=[];let csrfToken='',publicMode=false;
const SERVER_AUTH_BOOTSTRAP=null;
const blocks=['welcome','onboarding','interview','review','dashboard'];
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function show(id){blocks.forEach(n=>$(n).classList.toggle('hidden',n!==id));window.scrollTo({top:0,behavior:'smooth'});}
function info(text,error=false){$('alert').textContent=text||'';$('alert').className=error?'error':'success';}
async function post(path,payload){
 const controller=new AbortController();
 const timeout=setTimeout(()=>controller.abort(),90000);
 try{
  const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json',...(csrfToken?{'X-CHI-CSRF':csrfToken}:{})},body:JSON.stringify(payload),signal:controller.signal});
  const j=await r.json();
  if(!r.ok)throw Error(j.error||'خطای درخواست');
  return j;
 }catch(e){
  if(e.name==='AbortError')throw Error('پاسخ مدل بیش از حد طول کشید. جواب ذخیره‌شده را با «بازیابی گفت‌وگو» بررسی کن.');
  throw e;
 }finally{clearTimeout(timeout);}
}
async function action(callback){if(busy)return;busy=true;document.querySelectorAll('button').forEach(b=>b.disabled=true);info('در حال پردازش...');try{await callback();if(data?.extraction_mode!=='verbatim_fallback')info('');}catch(e){info(e.message,true);}finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);}}
function setSession(d){data=d;session=d.session_id;localStorage.setItem('chi_beram_local_session',session);render();}
function field(k){return $(k).value.trim();}
$('new').onclick=()=>show('onboarding');
$('resume').onclick=()=>action(async()=>{let sid=localStorage.getItem('chi_beram_local_session');if(!sid)throw Error('مسیر ذخیره‌شده‌ای در این مرورگر نیست.');setSession(await post('/api/v12/state',{session_id:sid}));});
$('begin').onclick=()=>action(async()=>{const basic={academic_track:field('track'),decision_stage:field('stage'),candidate_interests:field('majors').split(/[,،]/).map(s=>s.trim()).filter(Boolean),time_to_decision:field('time'),primary_concern:field('concern')};if(publicMode&&!$('aiConsent').checked)throw Error('لطفاً ابتدا رضایت ارسال پاسخ‌ها به مدل AI را اعلام کن.');setSession(await post('/api/v12/start',{basic,ai_consent:publicMode?true:undefined}));});
$('send').onclick=()=>action(async()=>{
 const ans=field('answer');if(!ans)throw Error('ابتدا پاسخ را بنویس.');
 const savedSession=session;
 localStorage.setItem('chi_beram_pending_answer',ans);
 let progress=setTimeout(()=>info('پاسخ در حال پردازش توسط AI است. اگر طول کشید، از «بازیابی گفت‌وگو» استفاده کن.'),15000);
 try{
  const result=await post('/api/v12/reply',{session_id:savedSession,answer:ans});
  setSession(result);
  $('answer').value='';
  localStorage.removeItem('chi_beram_pending_answer');
 }catch(e){
  // The backend writes the answer before requesting the model.
  // Refresh the state instead of resubmitting the same answer.
  try{
   const state=await post('/api/v12/state',{session_id:savedSession});
   if(state.student_answers.includes(ans)){
    $('answer').value='';
    localStorage.removeItem('chi_beram_pending_answer');
   }
   setSession(state);
  }catch(_ignored){}
  throw Error(e.message+' اگر جواب نمایش داده نشده، ابتدا «بازیابی گفت‌وگو» را بزن و دوباره ارسال نکن.');
 }finally{clearTimeout(progress);}
});
$('end').onclick=()=>action(async()=>setSession(await post('/api/v12/end',{session_id:session})));
$('retry').onclick=()=>action(async()=>setSession(await post('/api/v12/retry',{session_id:session})));
$('continue').onclick=()=>action(async()=>setSession(await post('/api/v12/continue',{session_id:session})));
$('recover').onclick=()=>action(async()=>{if(!session)throw Error('جلسه فعالی پیدا نشد.');setSession(await post('/api/v12/state',{session_id:session}));if(data.stage==='extracting')info('پاسخ قبلی ذخیره شده است. می‌توانی «تلاش دوباره» یا «ادامه مصاحبه» را انتخاب کنی.',true);});
const cats={interests:'علاقه‌ها',strengths:'توانایی‌های خوداظهاری',values:'ارزش‌ها',preferences:'ترجیحات',constraints:'محدودیت‌ها',major_knowledge:'شناخت رشته‌ها',uncertainties:'ابهام‌ها'};
function displayInterview(){show('interview');$('count').textContent=`سؤال ${data.question_number} از حداکثر ${data.max_questions}`;
 let markup='';data.questions.forEach((q,i)=>{markup+=`<div class="bubble coach">${esc(q)}</div>`;if(data.student_answers[i])markup+=`<div class="bubble student">${esc(data.student_answers[i])}</div>`;});$('history').innerHTML=markup;
 $('retry').classList.toggle('hidden',data.stage!=='extracting');$('continue').classList.toggle('hidden',data.stage!=='extracting'||data.student_answers.length>=8);
 $('send').classList.toggle('hidden',data.stage!=='interview');$('end').classList.toggle('hidden',data.stage!=='interview');
 if(data.stage==='extracting')info('پاسخ ذخیره شد؛ فراخوانی مدل کامل نشد. استخراج را تکرار کن یا ادامه بده.',true);
}
function renderReview(){show('review');decisions={};if(data.extraction_mode==='verbatim_fallback')info('مدل پروفایل قابل اعتبارسنجی نساخت؛ این نسخه فقط پاسخ‌های اصلی تو را ثبت کرده و هیچ استنباطی را به‌عنوان واقعیت اضافه نکرده است.',true);const root=$('reviewItems');root.replaceChildren();let all=0;
 for(const [category,label] of Object.entries(cats)){const items=data.profile.profile[category]||[];if(!items.length)continue;
 const h=document.createElement('h3');h.textContent=label;root.append(h);
 for(const item of items){all++;const box=document.createElement('div');box.className='item';
 box.innerHTML=`<h4>${esc(item.value)}</h4><small>${item.evidence_type==='direct_statement'?'گفته مستقیم':'برداشت اولیه AI'} | ${esc(item.evidence||'شاهد مستقیم موجود نیست')}</small><div class="field"><label>وضعیت بازبینی</label><select><option value="extracted">نامعلوم / هنوز تأیید نکرده‌ام</option><option value="confirmed">تأیید می‌کنم</option><option value="corrected">اصلاح می‌کنم</option><option value="rejected">رد می‌کنم</option></select></div><textarea class="hidden" aria-label="متن اصلاح شده">${esc(item.value)}</textarea>`;
 const select=box.querySelector('select'),ta=box.querySelector('textarea');select.onchange=()=>{decisions[item.id]={review_status:select.value};ta.classList.toggle('hidden',select.value!=='corrected');if(select.value==='corrected')decisions[item.id].value=ta.value;};ta.oninput=()=>{if(decisions[item.id]?.review_status==='corrected')decisions[item.id].value=ta.value;};root.append(box);}
 }
 if(!all)root.innerHTML='<div class="hint">مدل موردی را با شواهد کافی استخراج نکرده است. می‌توانی بازبینی را ثبت کنی و بعداً فعالیت انجام بدهی.</div>';
}
$('confirm').onclick=()=>action(async()=>{if(!Object.keys(decisions).length){let item=Object.values(data.profile.profile).flat()[0];if(item)decisions[item.id]={review_status:'extracted'};else throw Error('پروفایل خالی است؛ برای اصلاح استخراج اقدام کن.');}setSession(await post('/api/v12/review',{session_id:session,decisions}));});
const basicEdits=['name','city','study_city','rank','score','quota','eligibility','family_view','preferred_majors','rejected_majors','career_preferences','study_preferences'];
const mapFields={name:'name',city:'city',study_city:'study_city',rank:'rank',score:'exam_score',quota:'quota',eligibility:'eligibility',family_view:'family_view',preferred_majors:'preferred_majors',rejected_majors:'rejected_majors',career_preferences:'career_preferences',study_preferences:'study_preferences'};
$('saveCognitive').onclick=()=>action(async()=>{if(!Object.keys(cognitiveDecisions).length)throw Error('موردی برای اصلاح انتخاب نکرده‌ای.');setSession(await post('/api/v12/edit-profile',{session_id:session,decisions:cognitiveDecisions}));});
$('saveBasic').onclick=()=>action(async()=>{const update={};for(const id of basicEdits)update[mapFields[id]]=field(id);setSession(await post('/api/v12/basic',{session_id:session,data:update}));});
$('saveWeights').onclick=()=>action(async()=>{const w={};document.querySelectorAll('[data-weight]').forEach(x=>w[x.dataset.weight]=Number(x.value));setSession(await post('/api/v12/weights',{session_id:session,weights:w}));});
function showReport(){const root=$('report');root.replaceChildren();const report=data.report?.report;if(!report){root.textContent='گزارشی موجود نیست.';return;}
 const note=document.createElement('p');note.className='muted';note.textContent=report.limitations;root.append(note);
 for(const sect of report.sections){const section=document.createElement('div');section.className='reportpart';const h=document.createElement('h3');h.textContent=sect.title;section.append(h);
 for(const pt of sect.points){const p=document.createElement('p');p.textContent='• '+pt.text;section.append(p);}
 for(const view of sect.major_views){const h=document.createElement('h4');h.textContent=view.name;section.append(h);for(const pt of [...view.what_student_said,...view.what_remains_unknown]){const p=document.createElement('p');p.textContent=pt.text;section.append(p);}}root.append(section);}
 const priority=document.createElement('div');priority.className='hint';const ordered=Object.entries(data.weights).sort((a,b)=>b[1]-a[1]);priority.textContent='اولویت‌های فعلی تو در خواندن این گزارش: '+ordered.map(([key,value])=>key+' ('+value+'٪)').join(' ← ')+'. این ترتیب تأکید است، نه امتیاز استعداد یا پیش‌بینی قبولی.';root.prepend(priority);
}
function renderDashboard(){show('dashboard');cognitiveDecisions={};for(const id of basicEdits)$(id).value=data.basic[mapFields[id]]??'';
 const cog=$('cognitive');cog.replaceChildren();const prof=data.reviewed_profile||data.profile;
 if(prof){for(const [cat,label] of Object.entries(cats)){const items=prof.profile[cat];if(!items?.length)continue;const section=document.createElement('div');section.className='item';section.innerHTML=`<h4>${esc(label)}</h4>`;items.forEach(item=>{const entry=document.createElement('details');entry.style.margin='9px 0';entry.innerHTML=`<summary>${esc(item.value)} ${item.review_status==='rejected'?'(ردشده)':''}</summary><small>شاهد: ${esc(item.evidence||'نامشخص')}</small><div class="field"><label>وضعیت</label><select><option value="extracted">نامعلوم</option><option value="confirmed">تأیید</option><option value="corrected">اصلاح</option><option value="rejected">رد</option></select></div><textarea class="hidden" aria-label="اصلاح متن">${esc(item.value)}</textarea>`;let select=entry.querySelector('select'),ta=entry.querySelector('textarea');select.value=item.review_status;ta.classList.toggle('hidden',select.value!=='corrected');select.onchange=()=>{cognitiveDecisions[item.id]={review_status:select.value};ta.classList.toggle('hidden',select.value!=='corrected');if(select.value==='corrected')cognitiveDecisions[item.id].value=ta.value;};ta.oninput=()=>{if(cognitiveDecisions[item.id]?.review_status==='corrected')cognitiveDecisions[item.id].value=ta.value;};section.append(entry);});cog.append(section);}}
 const journalSummary=document.createElement('div');journalSummary.className='item';journalSummary.innerHTML='<h4>تجربه‌های تازه و شواهد خوداظهاری</h4>';
 if(!data.activities.length){let p=document.createElement('p');p.textContent='هنوز فعالیتی ثبت نشده است.';journalSummary.append(p);}
 else for(const event of data.activities){let p=document.createElement('p');p.textContent=event.title+': '+event.reflection+' (ثبت‌شده در '+new Date(event.at*1000).toLocaleDateString('fa-IR')+')';journalSummary.append(p);}
 cog.append(journalSummary);
 const weights=$('weightFields');weights.replaceChildren();for(const [key,value] of Object.entries(data.weights)){const line=document.createElement('div');line.className='weights';const label=document.createElement('label');label.textContent=key;const input=document.createElement('input');input.type='number';input.min=0;input.max=100;input.step=5;input.value=value;input.dataset.weight=key;input.oninput=updateTotal;line.append(label,input);weights.append(line);}updateTotal();showReport();
 const activities=$('activities');activities.replaceChildren();for(const activity of activityList){const box=document.createElement('div');box.className='activity';const head=document.createElement('h4');head.textContent=activity.title;box.append(head);const scen=document.createElement('p');scen.textContent=activity.scenario;box.append(scen);const ask=document.createElement('p');ask.textContent=activity.question;box.append(ask);const a=document.createElement('textarea');a.placeholder='راه‌حل یا تلاش تو (حداقل ۱۵ حرف)';box.append(a);const r=document.createElement('textarea');r.placeholder=activity.reflection+' (حداقل ۱۰ حرف)';box.append(r);const button=document.createElement('button');button.className='secondary';button.textContent='ثبت این تجربه';button.onclick=()=>action(async()=>setSession(await post('/api/v12/activity',{session_id:session,activity_id:activity.id,answer:a.value,reflection:r.value})));box.append(button);activities.append(box);}
 const journal=$('journal');journal.replaceChildren();if(!data.activities.length)journal.textContent='هنوز فعالیتی ثبت نشده است.';
 for(const item of [...data.activities].reverse()){const box=document.createElement('div');box.className='item';const h=document.createElement('h4');h.textContent=item.title+' · '+new Date(item.at*1000).toLocaleDateString('fa-IR');box.append(h);const p=document.createElement('p');p.textContent='راه‌حل: '+item.answer;box.append(p);const q=document.createElement('p');q.textContent='بازتاب شخصی: '+item.reflection;box.append(q);journal.append(box);}
}
function updateTotal(){const total=[...document.querySelectorAll('[data-weight]')].reduce((n,x)=>n+Number(x.value||0),0);$('weightTotal').textContent='مجموع: '+total+'٪'+(total===100?' ✓':' (باید ۱۰۰٪ شود)');}
$('export').onclick=()=>{const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='chi-beram-my-data.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1200);};
$('erase').onclick=()=>{if(!confirm('تمام داده‌های این مسیر روی دستگاه حذف شود؟ این کار برگشت‌پذیر نیست.'))return;action(async()=>{await post('/api/v12/delete',{session_id:session});session=null;data=null;localStorage.removeItem('chi_beram_local_session');show('welcome');});};
function render(){if(!data){show('welcome');return;}if(data.stage==='interview'||data.stage==='extracting')displayInterview();else if(data.stage==='review')renderReview();else if(data.stage==='report')renderDashboard();else show('welcome');}
async function authInit(){
 const initial=SERVER_AUTH_BOOTSTRAP;
 if(initial&&initial.public_mode===true){
  publicMode=true;
  const gate=$('authGate');
  gate.classList.remove('hidden');
  $('mainApp').classList.add('hidden');
  if(initial.authenticated){
   csrfToken=initial.csrf||'';
   gate.classList.add('hidden');
   $('mainApp').classList.remove('hidden');
   $('signout').classList.remove('hidden');
   $('accountDeletePanel').classList.remove('hidden');
   if(initial.latest_session){
    localStorage.setItem('chi_beram_local_session',initial.latest_session);
    $('resume').textContent='ادامه مسیر ذخیره‌شده';
   }else{localStorage.removeItem('chi_beram_local_session');}
  }
  return;
 }
 try{
  const cfg=await fetch('/api/auth/config').then(r=>r.json());publicMode=cfg.public_mode;
  if(!publicMode)return;
  const gate=$('authGate');gate.classList.remove('hidden');$('mainApp').classList.add('hidden');
  const state=await fetch('/api/auth/session').then(r=>r.json());
  if(state.authenticated){csrfToken=state.csrf;$('authGate').classList.add('hidden');$('mainApp').classList.remove('hidden');
   $('signout').classList.remove('hidden');$('accountDeletePanel').classList.remove('hidden');
   if(state.latest_session){localStorage.setItem('chi_beram_local_session',state.latest_session);$('resume').textContent='ادامه مسیر ذخیره‌شده';}else{localStorage.removeItem('chi_beram_local_session');}
  }
 }catch(e){$('authError').textContent='ارتباط با سامانه ورود برقرار نشد. صفحه را تازه‌سازی کن.';}
}
async function submitAuth(kind){
 const username=$('authUsername').value.trim(),password=$('authPassword').value,invite=$('authInvite').value;
 const error=$('authError'),login=$('authLogin'),register=$('authRegister');
 const controller=new AbortController();
 const timeout=setTimeout(()=>controller.abort(),120000);
 login.disabled=true;register.disabled=true;
 error.className='muted';
 error.textContent=kind==='register'?'در حال ثبت‌نام... روی میزبانی رایگان، اولین درخواست ممکن است بیش از یک دقیقه طول بکشد.':'در حال ورود... روی میزبانی رایگان، اولین درخواست ممکن است بیش از یک دقیقه طول بکشد.';
 try{
  if(!username||!password)throw Error('نام کاربری و رمز عبور را وارد کن.');
  if(kind==='register'&&!invite)throw Error('برای ثبت‌نام، کد دعوت را هم وارد کن.');
  const r=await fetch(kind==='register'?'/api/auth/register':'/api/auth/login',{
   method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({username,password,...(kind==='register'?{invite}:{})}),
   signal:controller.signal
  });
  const j=await r.json();
  if(!r.ok)throw Error(j.error||'ثبت‌نام یا ورود انجام نشد.');
  csrfToken=j.csrf;
  error.textContent='ورود موفق بود؛ در حال بازکردن مسیر شخصی...';
  location.reload();
 }catch(e){
  error.className='error';
  error.textContent=e.name==='AbortError'?'سرور در دو دقیقه پاسخ نداد. سرویس رایگان ممکن است خواب باشد یا اتصال شبکه مشکل داشته باشد. یک بار صفحه را بارگذاری کن و دوباره تلاش کن.':(e.message||'خطای ارتباط با سرور.');
 }finally{clearTimeout(timeout);login.disabled=false;register.disabled=false;}
}
// Login and registration use native HTML form POST. No fetch handler is attached.
$('deleteAccount').onclick=async()=>{if(!confirm('تمام اطلاعات حساب و تمام مسیرها حذف می‌شوند. مطمئن هستی؟'))return;try{await post('/api/auth/delete-account',{password:$('deletePassword').value,confirm:'DELETE'});localStorage.removeItem('chi_beram_local_session');location.reload();}catch(e){info(e.message,true);}};
$('signout').onclick=async()=>{try{await post('/api/auth/logout',{});}finally{localStorage.removeItem('chi_beram_local_session');location.reload();}};
authInit();
fetch('/api/v12/activities').then(r=>r.json()).then(j=>activityList=j.activities||[]).catch(()=>{});
if(localStorage.getItem('chi_beram_local_session'))$('resume').textContent='ادامه مسیر قبلی';
const savedAnswer=localStorage.getItem('chi_beram_pending_answer');if(savedAnswer&&$('answer'))$('answer').value=savedAnswer;
})();
