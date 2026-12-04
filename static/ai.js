'use strict';
(()=>{
  let sessionId=null, profile=null, decisions={}, submitting=false, selectedActivity=null, activities={}, challenges=[];
  const el=id=>document.getElementById(id);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const post=async(path,payload)=>{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const x=await r.json();if(!r.ok)throw Error(x.error||'خطای ارتباط');return x;};
  const status=message=>{el('ai-status').textContent=message||'';};
  const step=id=>['ai-intro','ai-chat','ai-review','ai-report'].forEach(k=>el(k).classList.toggle('hidden',id!==k));
  const lock=state=>{submitting=state;['ai-start','ai-send','ai-submit','ai-retry','ai-stop'].forEach(id=>{if(el(id))el(id).disabled=state;});};
  const titles={interests:'علاقه‌ها',strengths:'توانایی‌ها',values:'ارزش‌ها',preferences:'ترجیح‌ها',constraints:'محدودیت‌ها',major_knowledge:'برداشت از رشته‌ها',uncertainties:'ناشناخته‌ها'};
  function bubble(kind,text){const p=document.createElement('div');p.className='ai-bubble '+kind;p.textContent=text;el('ai-history').append(p);p.scrollIntoView({block:'nearest'});}
  el('ai-start').onclick=async()=>{if(submitting)return;lock(true);status('در حال اتصال به کوچ...');try{
    const s=await post('/api/ai/start',{});sessionId=s.session_id;el('ai-history').replaceChildren();el('ai-count').textContent='سؤال ۱ از ۶';bubble('coach',s.coach_message);step('ai-chat');status('');
  }catch(e){status(e.message);}finally{lock(false);}};
  async function deliver(data){if(data.stage==='interview'){el('ai-count').textContent=`سؤال ${data.question_number} از ۶`;bubble('coach',data.coach_message);}
    else if(data.stage==='stopped'){step('ai-intro');status(data.message+' برای شروع دوباره صفحه را تازه‌سازی کن.');}
    else if(data.stage==='review'){profile=data.profile;decisions={};challenges=[];renderReview();step('ai-review');status('پروفایل اولیه تولید شد. هر مورد را بررسی کن.');}
  }
  el('ai-send').onclick=async()=>{if(submitting)return;const answer=el('ai-answer').value.trim();if(!answer){status('پاسخت را بنویس.');return;}lock(true);status('در حال پردازش پاسخ...');try{const result=await post('/api/ai/reply',{session_id:sessionId,answer});bubble('student',answer);el('ai-answer').value='';await deliver(result);status('');}catch(e){status(e.message+' اگر استخراج بعد از سؤال ششم ناموفق شد، «تلاش دوباره» را بزن.');}finally{lock(false);}};
  el('ai-stop').onclick=async()=>{if(submitting)return;lock(true);status('در حال پایان دادن مصاحبه...');try{await deliver(await post('/api/ai/stop',{session_id:sessionId}));}catch(e){status(e.message);}finally{lock(false);}};
  el('ai-retry').onclick=async()=>{if(submitting||!sessionId)return;lock(true);status('تلاش دوباره برای استخراج...');try{await deliver(await post('/api/ai/retry-extraction',{session_id:sessionId}));}catch(e){status(e.message);}finally{lock(false);}};
  function renderReview(){const root=el('ai-items');root.replaceChildren();for(const [cat,title] of Object.entries(titles)){const group=profile.profile[cat];if(!group.length)continue;let h=document.createElement('h3');h.textContent=title;root.append(h);
    for(const item of group){const box=document.createElement('div');box.className='item';box.innerHTML=`<div class="tag">${item.evidence_type==='inference'?'استنباط AI':'گفته مستقیم'}</div><h3>${esc(item.value)}</h3><small>${item.evidence?'شاهد: '+esc(item.evidence):'شاهد مستقیم ثبت نشده'}</small><div class="actions"></div><textarea class="hidden" aria-label="اصلاح عبارت ${esc(item.id)}">${esc(item.value)}</textarea>`;
      for(const [state,label] of [['confirmed','تأیید'],['corrected','اصلاح'],['rejected','رد'],['extracted','نامعلوم بماند']]){const button=document.createElement('button');button.type='button';button.textContent=label;button.className='secondary';button.onclick=()=>{decisions[item.id]={review_status:state};let area=box.querySelector('textarea');area.classList.toggle('hidden',state!=='corrected');if(state==='corrected')decisions[item.id].value=area.value;for(const b of box.querySelectorAll('.actions button'))b.classList.toggle('selected',b===button);};box.querySelector('.actions').append(button);}
      box.querySelector('textarea').oninput=e=>{if(decisions[item.id]?.review_status==='corrected')decisions[item.id].value=e.target.value;};root.append(box);
    }}
  }
  function renderReport(data){el('ai-report-title').textContent=data.report.headline;el('ai-report-limit').textContent=data.report.limitations;const root=el('ai-sections');root.replaceChildren();for(const s of data.report.sections){const card=document.createElement('section');card.className='report-section';const h=document.createElement('h2');h.textContent=s.title;card.append(h);for(const p of s.points){const div=document.createElement('div');div.className='entry';div.textContent=p.text;card.append(div);}if(s.major_views.length){const grid=document.createElement('div');grid.className='columns';for(const v of s.major_views){const col=document.createElement('div');col.className='major';const h=document.createElement('h3');h.textContent=v.name;col.append(h);for(const p of [...v.what_student_said,...v.what_remains_unknown]){const para=document.createElement('p');para.textContent=p.text;col.append(para);}grid.append(col);}card.append(grid);}root.append(card);}}
  async function loadActivities(){try{const r=await fetch('/api/activities');const data=await r.json();activities=Object.fromEntries(data.activities.map(a=>[a.id,a]));}catch(e){status('بارگذاری فعالیت‌ها ناموفق بود.');}}
  function openActivity(id){if(submitting||!sessionId||!activities[id])return;selectedActivity=id;const a=activities[id];el('activity-title').textContent=a.title;el('activity-scenario').textContent=a.scenario;el('activity-question').textContent=a.question;el('activity-reflection-question').textContent=a.reflection;el('activity-note').textContent=a.note;el('activity-form').classList.remove('hidden');el('activity-answer').value='';el('activity-reflection').value='';}
  el('activity-a01').onclick=()=>openActivity('A01');el('activity-a02').onclick=()=>openActivity('A02');
  el('activity-cancel').onclick=()=>el('activity-form').classList.add('hidden');
  el('activity-submit').onclick=async()=>{if(submitting||!selectedActivity)return;lock(true);status('در حال ثبت پاسخ فعالیت...');try{const out=await post('/api/ai/activity',{session_id:sessionId,activity_id:selectedActivity,answer:el('activity-answer').value,reflection:el('activity-reflection').value});profile=out.profile;decisions={};renderReview();el('activity-form').classList.add('hidden');el('activity-'+selectedActivity.toLowerCase()).disabled=true;status('فعالیت ثبت شد؛ پروفایل جدید را در ادامه بازبینی کن.');}catch(e){status(e.message);}finally{lock(false);}};
  // Hypothesis testing: the student explicitly reports BOTH supporting and counter evidence.
  el('challenge-submit').onclick=async()=>{
    if(submitting||!sessionId)return;
    const major=el('challenge-major').value;
    const supporting=el('challenge-supporting').value.trim();
    const conflicting=el('challenge-conflicting').value.trim();
    const reflection=el('challenge-reflection').value.trim();
    lock(true);el('challenge-submit').disabled=true;status('در حال ثبت شواهد موافق و مخالف...');
    try{
      const data=await post('/api/ai/challenge',{session_id:sessionId,major,supporting,conflicting,reflection});
      profile=data.profile;challenges=data.challenges;decisions={};renderReview();
      const done=challenges.map(c=>c.major).join('، ');
      el('challenge-progress').textContent='آزمون‌های ثبت‌شده: '+done;
      for(const id of ['challenge-supporting','challenge-conflicting','challenge-reflection'])el(id).value='';
      status('شواهد هر دو طرف ثبت شدند؛ آنها را در بخش Mirror بررسی کن.');
    }catch(e){status(e.message);}
    finally{lock(false);el('challenge-submit').disabled=false;}
  };
  el('ai-check-llm').onclick=async()=>{if(submitting)return;lock(true);status('در حال ارسال پیام آزمایشی کوتاه به ارائه‌دهنده...');try{const data=await post('/api/llm/check',{consent:true});status(data.success?'اتصال زنده برقرار شد: '+data.provider+' / '+data.model+' | پاسخ مدل: '+data.reply:'اتصال برقرار نشد.');}catch(e){status('تست اتصال ناموفق بود: '+e.message);}finally{lock(false);}};
  el('ai-download').onclick=()=>{const data=window.latestCoachResult;if(!data){status('هنوز گزارشی تولید نشده است.');return;}const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='major-clarity-LIVE-session-v063.json';document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},1000);};
  loadActivities();
  el('ai-submit').onclick=async()=>{if(submitting)return;lock(true);status('در حال ثبت بازبینی...');try{if(!Object.keys(decisions).length)throw Error('برای ثبت بازبینی حداقل یک مورد را بررسی کن.');const data=await post('/api/ai/review',{session_id:sessionId,decisions});renderReport(data.report.report);window.latestCoachResult=data;step('ai-report');status('گزارش تولید شد. موارد ردشده به‌عنوان شاهد وارد گزارش نمی‌شوند.');}catch(e){status(e.message);}finally{lock(false);}};
  fetch('/api/health').then(r=>r.json()).then(x=>{el('ai-config').textContent=x.llm_configured?('ارائه‌دهنده '+x.provider+' / مدل '+x.model+' تنظیم شده است؛ موفقیت اتصال هنگام اولین سؤال مشخص می‌شود.'):('ارائه‌دهنده '+x.provider+' هنوز تنظیم نشده است؛ README را ببین.');}).catch(()=>{});
})();
