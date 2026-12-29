'use strict';
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=tenka-token]').content;
let state,agent='empress',generation=0,editId=null,prepared=null,previewEpoch=0,historyEpoch=0;
const drafts=Object.create(null);
try{const saved=JSON.parse(localStorage.getItem('tenka-chat-drafts')||'{}');for(const [id,value] of Object.entries(saved))if(typeof value==='string')drafts[id]=value.slice(0,8000)}catch(_){}
function persistDrafts(){try{localStorage.setItem('tenka-chat-drafts',JSON.stringify(drafts))}catch(_){}}
let draftReady=false;
function saveChatDraft(){if(!draftReady)return;drafts[agent]=$('question').value;persistDrafts()}
$('question').addEventListener('input',saveChatDraft);
window.addEventListener('pagehide',saveChatDraft);

const activeRuns=new Map();
function readRuns(){try{const raw=JSON.parse(localStorage.getItem('tenka-pending')||'[]');for(const p of (Array.isArray(raw)?raw:[raw]).slice(0,2))if(p&&typeof p.id==='string'&&typeof p.agent==='string'&&typeof p.question==='string')activeRuns.set(p.id,p)}catch(_){}}
function saveRuns(){try{if(activeRuns.size)localStorage.setItem('tenka-pending',JSON.stringify([...activeRuns.values()]));else localStorage.removeItem('tenka-pending')}catch(_){}}
function canSend(isCourt=agent==='empress'&&$('courtmode').checked){return activeRuns.size===0||(isCourt&&activeRuns.size<2&&[...activeRuns.values()].every(p=>p.isCourt&&!p.uncertain))}
function updateRunUI(){const runs=[...activeRuns.values()];$('prepare').disabled=!canSend();const btn=$('active-council');btn.hidden=agent!=='empress'||!runs.some(p=>p.isCourt);btn.textContent='Совет · '+runs.filter(p=>p.isCourt).length;if(runs.length)$('status').textContent=runs.some(p=>p.uncertain)?'Есть неподтверждённый запрос. Обнови страницу.':runs.every(p=>p.isCourt)?'Совет · '+runs.length+' в работе':'Придворный готовит ответ…'}
$('courtmode').addEventListener('change',updateRunUI);
const symbols={empress:'天',maid:'狐',guard:'盾',librarian:'書',scout:'星',advisor:'理',chronicler:'史',writer:'筆',mentor:'学',tester:'検',chancellor:'政',engineer:'工'};
async function api(name,body={}){
 const res=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-Tenka':token},body:JSON.stringify(body)});
 const data=await res.json();if(!res.ok)throw Error(data.error||'Ошибка');return data;
}
const el=(tag,cls,txt)=>{const a=document.createElement(tag);if(cls)a.className=cls;if(txt!==undefined)a.textContent=txt;return a};
const current=()=>state.agents.find(a=>a.id===agent);
function drawState(){
 $('connection').textContent=state.connected?'◇ Cloud.ru подключён':'◇ Локальный режим';
 $('model').replaceChildren(new Option('Не выбрана',''));
 const freePreview='GigaChat/GigaChat-4-708B-A41';
 for(const m of [...state.models].sort((a,b)=>Number(b===freePreview)-Number(a===freePreview)||a.localeCompare(b)))$('model').append(new Option(m===freePreview?m+' · Preview, проверь тариф':m,m));
 $('model').value=state.model;
 $('modelhint').textContent=state.model?'Выбрано: '+state.model:'Выберите модель вручную. Бесплатность сверяется в каталоге Cloud.ru.';
 $('agents').replaceChildren();
 for(const a of state.agents){const b=el('button','agent'+(a.id===agent?' active':''));b.type='button';b.dataset.agent=a.id;b.setAttribute('aria-label',a.name+' · '+a.role);b.setAttribute('aria-pressed',String(a.id===agent));b.append(el('span','seal',symbols[a.id]||'◇'));const t=el('span');t.append(el('strong','',a.name),el('small','',a.role));b.append(t);b.onclick=()=>switchAgent(a.id);$('agents').append(b)}
}
function drawHistory(rows){
 const h=$('history');const oldTop=h.scrollTop,nearEnd=h.scrollHeight-h.clientHeight-h.scrollTop<80;h.replaceChildren();
 if(!rows.length){const w=el('div','welcome');w.append(el('span','',agent==='empress'?'♛':'◇'),el('div','','Начни разговор с '+current().name));h.append(w)}
 for(const r of rows){const a=el('div','message '+r.role);a.append(el('b','',r.role==='user'?'Ты':current().name));if(r.role==='assistant'&&r.mode==='scene'){a.classList.add('persona-scene');a.append(el('div','persona-scene-label','Художественная сцена · в образе'),el('div','persona-scene-body',r.text))}else a.append(el('div','',r.text));if(r.role==='assistant'&&r.request_id&&r.mode&&window.attachPersonaLesson)window.attachPersonaLesson(a,r,agent);h.append(a)}h.scrollTop=nearEnd?h.scrollHeight:oldTop;
}
function drawMemory(rows){
 const m=$('memlist');m.replaceChildren();if(!rows.length)m.append(el('p','empty','Память пока пуста.'));
 for(const r of rows){const c=el('div','memorycard',r.text),tools=el('span','tools'),e=el('button','','Изменить'),d=el('button','','Удалить');e.type=d.type='button';e.onclick=()=>{editId=r.id;$('memtext').value=r.text;$('memsave').textContent='Сохранить изменения';$('cancelmem').hidden=false;$('memtext').focus()};d.onclick=async()=>{if(!confirm('Удалить эту запись из личной памяти?'))return;const a=agent;try{const out=await api('delete-memory',{agent:a,id:r.id});if(agent===a)drawMemory(out);window.dispatchEvent(new Event('atlas-update'))}catch(x){$('status').textContent=x.message}};tools.append(e,d);c.append(tools);m.append(c)}
}
function clearEdit(){editId=null;$('memtext').value='';$('memsave').textContent='+ Сохранить';$('cancelmem').hidden=true;}
async function switchAgent(id){
 if(!state)return;const seq=++generation;++historyEpoch;
 saveChatDraft();agent=id;draftReady=true;$('open-novel-chat').hidden=id!=='writer';$('courtmodewrap').hidden=id!=='empress';if(id!=='empress')$('courtmode').checked=false;$('question').value=drafts[id]||'';clearEdit();drawState();$('name').textContent=current().name;$('hallrole').textContent=current().title;$('desc').textContent=current().description;$('memdesc').textContent='Личная память · '+current().name;$('question').placeholder='Напиши: '+current().name+'…';$('status').textContent='Локальный чат';$('history').replaceChildren();$('memlist').replaceChildren();
 updateRunUI();if(window.refreshPersonaChat)window.refreshPersonaChat(id,seq);try{const [h,m]=await Promise.all([api('history',{agent:id}),api('memory',{agent:id})]);if(seq!==generation)return;drawHistory(h);drawMemory(m)}catch(e){if(seq===generation)$('status').textContent=e.message}
}
$('cancelmem').onclick=clearEdit;
$('memform').onsubmit=async e=>{e.preventDefault();const a=agent;try{const out=await api('save-memory',{agent:a,text:$('memtext').value,id:editId});if(a===agent){clearEdit();drawMemory(out);window.dispatchEvent(new Event("atlas-update"))}}catch(e){$('status').textContent=e.message}};
$('settings').onclick=()=>$('settingsdialog').showModal();
document.querySelectorAll('[data-close]').forEach(x=>x.onclick=()=>$(x.dataset.close).close());
$('connect').onclick=async()=>{const b=$('connect');b.disabled=true;$('settingsstatus').textContent='Загружаю каталог…';try{state=await api('connect',{key:$('key').value});$('key').value='';drawState();$('settingsstatus').textContent='Каталог получен: '+state.models.length+' моделей'}catch(e){$('settingsstatus').textContent=e.message}finally{b.disabled=false}};
$('disconnect').onclick=async()=>{try{state=await api('disconnect');drawState();$('settingsstatus').textContent='Ключ удалён из памяти'}catch(e){$('settingsstatus').textContent=e.message}};
$('model').onchange=async()=>{try{if(!$('model').value){drawState();return}state=await api('select',{model:$('model').value});drawState()}catch(e){$('settingsstatus').textContent=e.message}};
async function prepare(options={}){
 if(!canSend()||!$('question').value.trim())return;
 // Explicit character corrections are local and source-linked, never an implicit model call.
 if(!options.forceModel&&/^\s*урок\s+(характера|сцены)\s*:/iu.test($('question').value)){try{
   const a=agent,txt=$('question').value,r=await api('persona-lesson-candidate',{agent:a,text:txt});
   if(!r)throw Error('Напиши поправку после двоеточия к завершённому ответу.');
   if(confirm('Сохранить урок только для '+toolName(a)+'?\n'+r.text)){
     await api('persona-lesson-save',{agent:a,request_id:r.request_id,kind:r.kind,text:r.text});
     if(agent===a&&$('question').value===txt){$('question').value='';saveChatDraft();$('status').textContent='Урок характера сохранён локально'}
     window.dispatchEvent(new Event('atlas-update'))
   }
 }catch(e){$('status').textContent=e.message}return}
 // Explicit preference becomes a scoped owner record only after confirmation.
 if(!options.forceModel&&/^\s*(предпочитаю|запомни\s+предпочтение|мне\s+нравится)\s*:/iu.test($('question').value)){try{
   const a=agent,txt=$('question').value,r=await api('user-preference-candidate',{agent:a,text:txt});
   if(!r)throw Error('После двоеточия напиши предпочтение.');
   if(confirm('Сохранить локальное предпочтение для '+toolName(a)+'?\n'+r.text)){
      await api('save-user-preference',r);
      if(agent===a&&$('question').value===txt){$('question').value='';saveChatDraft();$('status').textContent='Предпочтение сохранено локально'}
      window.dispatchEvent(new Event('atlas-update'))
   }
 }catch(e){$('status').textContent=e.message}return}
 // Explicit feedback can become a local lesson rather than consuming another model call.
 if(!options.forceModel&&/^\s*(не помогло|помогло)\s*:/iu.test($('question').value)){try{
   const a=agent,txt=$('question').value,r=await api('feedback-candidate',{agent:a,text:txt});
   if(!r)throw Error('После двоеточия напиши конкретный урок.');
   if(confirm('Сохранить локальный урок по запросу «'+r.question.slice(0,180)+'»?\n'+r.text)){
      await api('save-lesson',{agent:a,request_id:r.request_id,outcome:r.outcome,text:r.text});
      if(agent===a&&$('question').value===txt){$('question').value='';saveChatDraft();$('status').textContent='Урок сохранён локально, без вызова модели';}
      window.dispatchEvent(new Event('atlas-update'))
   }
 }catch(e){$('status').textContent=e.message}return}
 if(!state.connected||!state.model){$('settingsdialog').showModal();$('settingsstatus').textContent='Сначала подключи ключ и выбери модель.';return}
 $('previewdialog').showModal();await refreshPreview();
}
async function refreshPreview(){
 const epoch=++previewEpoch;prepared=null;$('confirm').disabled=true;$('previewstatus').textContent='Готовлю точный контекст…';$('previewtext').textContent='';
 try{const isCourt=agent==='empress'&&$('courtmode').checked;for(const id of ['includehistory','includememory','includelessons'])$(id).closest('label').hidden=isCourt;
 $('court-suggestion').hidden=true;$('court-suggestion-result').textContent='';if(!isCourt&&agent==='empress'&&window.refreshCourtSuggestion)window.refreshCourtSuggestion($('question').value,epoch);$('persona-preview-settings').hidden=isCourt;$('persona-mode-note').textContent='';$('owncheck').hidden=!isCourt;$('profilecheck').hidden=!isCourt;$('parallel-check').hidden=!isCourt;$('verify-check').hidden=!isCourt;$('court-preview-plan').hidden=true;
 $('knowledgecheck').lastChild.textContent=isCourt?' Включить только общий подтверждённый опыт':' Найти подходящие локальные знания';
 const p=isCourt?await api('court-preview',{question:$('question').value,include_shared:$('includeknowledge').checked,include_own:$('includeown').checked,include_profile:$('includeprofile').checked,execution:$('court-dispatch-mode').value,verify:$('court-verify').checked}):await api('preview',{agent,question:$('question').value,include_history:$('includehistory').checked,include_memory:$('includememory').checked,include_lessons:$('includelessons').checked,include_knowledge:$('includeknowledge').checked,mode:$('persona-mode').value,include_persona:$('include-persona').checked});if(epoch!==previewEpoch)return;prepared={...p,isCourt};$('previewmodel').textContent=isCourt?'Совет двора · '+p.model+' · вызовов: '+p.call_count:current().name+' · '+p.model;
 if(isCourt&&window.renderCourtPreview)window.renderCourtPreview(p);else $('persona-mode-note').textContent=(p.mode==='scene'?'Художественная сцена · вымышленное действие.':'Обычный разговор.')+(p.mode_reason?' '+p.mode_reason:'');
 $('previewtext').textContent=isCourt?p.calls.map(c=>c.name+'\n'+c.messages.map(m=>m.role.toUpperCase()+':\n'+m.content).join('\n\n')).join('\n\n──────────\n\n')+'\n\n'+(p.synthesis_note||''):p.messages.map(m=>m.role.toUpperCase()+':\n'+m.content).join('\n\n');$('confirm').disabled=false;$('previewstatus').textContent=''}catch(e){if(epoch===previewEpoch)$('previewstatus').textContent=e.message}
}
$('prepare').onclick=prepare;$('includehistory').onchange=$('includememory').onchange=$('includelessons').onchange=$('includeknowledge').onchange=$('includeown').onchange=$('includeprofile').onchange=refreshPreview;
$('court-verify').onchange=$('court-dispatch-mode').onchange=$('persona-mode').onchange=$('include-persona').onchange=refreshPreview;
$('question').onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter'){e.preventDefault();prepare()}};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function monitor(p){
 try{
 let r;for(let i=0;i<(p.isCourt?600:200);i++){r=p.isCourt?await api('court-status',{id:p.id}):await api('request',{agent:p.agent,id:p.id});if(p.isCourt){if(window.updateCouncilDialogue)window.updateCouncilDialogue(r);p.progress=(r.steps||[]).filter(s=>s.status==='complete').length+'/'+(r.steps||[]).length;window.dispatchEvent(new Event('atlas-update'));}if(r.status!=='pending')break;await wait(600)}
 if(r.status==='pending'){throw Error('Запрос всё ещё выполняется. Обнови страницу для проверки.')}
 activeRuns.delete(p.id);saveRuns();
 if(r.status==='complete'){
  const same=agent===p.agent;const sent=p.question;
  if(same&&$('question').value.trim()===sent)$('question').value='';
  if((drafts[p.agent]||'').trim()===sent)drafts[p.agent]='';persistDrafts();
  if(same){const seq=generation,hseq=++historyEpoch,h=await api('history',{agent:p.agent});if(seq===generation&&hseq===historyEpoch)drawHistory(h)}
  $('status').textContent='Ответ сохранён';
 }else $('status').textContent=r.error||'Результат не подтверждён';
 }catch(e){if(e.message==='Запрос не найден'||e.message==='Поручение не найдено')activeRuns.delete(p.id);else p.uncertain=true;saveRuns();$('status').textContent=e.message+' Автоповтора нет.'}finally{updateRunUI();window.dispatchEvent(new Event('atlas-update'))}
}
$('confirm').onclick=async()=>{if(!prepared||!canSend(prepared.isCourt))return;const p={id:prepared.id,agent:prepared.agent,question:prepared.isCourt?prepared.question:prepared.messages.at(-1).content,isCourt:prepared.isCourt};prepared=null;activeRuns.set(p.id,p);saveRuns();$('confirm').disabled=true;updateRunUI();$('previewdialog').close();
 try{if(p.isCourt)await api('court-send',{id:p.id});else await api('send',{agent:p.agent,id:p.id});if(agent===p.agent&&$('question').value.trim()===p.question){$('question').value='';saveChatDraft()}window.dispatchEvent(new Event('atlas-update'))}catch(e){$('status').textContent=e.message+' Запрос не повторён.'}await monitor(p)};
$('active-council').onclick=()=>{const p=[...activeRuns.values()].filter(r=>r.isCourt);if(!p.length)return;const d=$('active-council-dialog'),body=$('active-council-list');body.replaceChildren();for(const r of p){const row=el('article','toolentry');row.append(el('strong','',r.question),el('p','muted',r.progress||'Ожидает результата'));const b=el('button','outline','Остановить неотправленные этапы');b.onclick=async()=>{if(!confirm('Уже отправленные вызовы не отменяются. Остановить остальные этапы?'))return;b.disabled=true;try{await api('court-cancel',{id:r.id});b.textContent='Запрошена остановка'}catch(e){b.disabled=false;row.append(el('p','muted',e.message))}};row.append(b);if(window.appendCouncilDialogue)window.appendCouncilDialogue(row,r.id);body.append(row)}d.showModal()};
async function init(){try{readRuns();state=await api('state');await switchAgent('empress');for(const p of activeRuns.values()){p.uncertain=false;monitor(p)}}catch(e){$('status').textContent=e.message}}
init();

// Work tools are on demand, with no permanent panels on the map.
let toolsAgent='empress',toolsTab='knowledge',toolEpoch=0;
function toolText(text,cls='muted'){return el('p',cls,text)}
function toolButton(text,fn){const b=el('button','outline',text);b.type='button';b.onclick=fn;return b}
function toolField(placeholder,max=300,multi=false){const input=el(multi?'textarea':'input');input.placeholder=placeholder;input.maxLength=max;input.setAttribute('aria-label',placeholder);return input}
function toolEntry(title,description){const card=el('article','toolentry');card.append(el('strong','',title),toolText(description||'','tooltext'));return card}
function reportError(e){$('toolstatus').textContent=e.message||String(e)}
function renderToolRows(container,rows,empty,make){container.replaceChildren();if(!rows.length)container.append(toolText(empty));else for(const row of rows)container.append(make(row))}
function toolName(id){return state?.agents.find(a=>a.id===id)?.name||id}
window.openCourtTools=(id=agent)=>{
 toolsAgent=id;document.querySelector('[data-tool=operations]').hidden=!['maid','chancellor','tester','engineer'].includes(id);document.querySelector('[data-tool=role]').hidden=!['chronicler','writer','mentor','tester','chancellor','engineer'].includes(id);toolsTab=({maid:'operations',guard:'guard',scout:'research',librarian:'documents',writer:'role',chronicler:'role',mentor:'role',tester:'role',chancellor:'role',engineer:'role'})[id]||'knowledge';
 if(!$('toolsdialog').open)$('toolsdialog').showModal();showTool(toolsTab)
};
$('courttools').onclick=()=>window.openCourtTools(agent);
document.querySelectorAll('[data-tool]').forEach(b=>b.onclick=()=>showTool(b.dataset.tool));
async function showTool(tab){
 const epoch=++toolEpoch,a=toolsAgent;toolsTab=tab;const c=$('toolcontent');c.replaceChildren();$('tooltitle').textContent=({profile:'Личность',archives:'Знания двора',operations:'Рабочие задачи',role:'Рабочее ядро',knowledge:'Поиск памяти',documents:'Документы',shared:'Библиотека опыта',growth:'Развитие',research:'Публичный поиск',guard:'Проверка безопасности'})[tab];$('toolagent').textContent=toolName(a)+' · отдельное ядро';$('toolstatus').textContent='';document.querySelectorAll('[data-tool]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tool===tab)));
 const valid=()=>epoch===toolEpoch&&$('toolsdialog').open;
 try{
  if(['profile','archives','operations'].includes(tab)&&window.renderCourtTool){await window.renderCourtTool(tab,a,c,valid);return}
  if(tab==='role'){
   const report=await api('role-tools',{agent:a});if(!valid())return;
   $('tooltitle').textContent=report.title;c.append(toolText(report.description));
   const summary=el('div','toolmetrics');for(const m of report.summary||[]){const tile=el('div','toolmetric');tile.append(el('b','',String(m.value)),el('span','',m.label));summary.append(tile)}if(summary.children.length)c.append(summary);
   const items=el('div','toolresults');for(const x of report.items||[])if(a!=='engineer')items.append(toolEntry(x.title,x.detail||''));if(items.children.length)c.append(items);
   if(a==='writer'){
      const input=toolField('Вставь отрывок рукописи',24000,true),out=el('div','toolmetrics');
      c.append(toolButton('Открыть литературный движок ✦',()=>{if(typeof window.openNovelStudio==='function'){ $('toolsdialog').close();window.openNovelStudio()}}),input,toolButton('Разобрать объём текста',async()=>{try{const stats=await api('writing-stats',{agent:a,text:input.value});if(!valid())return;out.replaceChildren();const labels={characters:'Символы',words:'Слова',unique_words:'Разные слова',sentences:'Предложения',paragraphs:'Абзацы',reading_minutes:'Минут чтения'};for(const [k,v] of Object.entries(stats)){if(!labels[k])continue;const tile=el('div','toolmetric');tile.append(el('b','',String(v)),el('span','',labels[k]));out.append(tile)}}catch(e){if(valid())reportError(e)}}),out,toolButton('Открыть рукописи',()=>showTool('documents')));
   }else if(a==='mentor'){
      c.append(toolButton('Библиотека навыков →',()=>showTool('shared')),toolButton('Мои результаты →',()=>showTool('growth')));
   }else if(a==='engineer'){
      const title=toolField('Название сценария',100),box=el('div','toolrecipe'),selected=[];
      for(const row of report.recipe_steps||[]){const label=el('label','check'),check=el('input');check.type='checkbox';check.value=row.id;label.append(check,document.createTextNode(' '+row.label));check.onchange=()=>{if(check.checked)selected.push(check.value);else selected.splice(selected.indexOf(check.value),1)};box.append(label)}
      c.append(toolText('Создавай локальные сценарии из разрешённых инструментов. Порядок соответствует выбору; нет команд ОС, сети или автоматического запуска Cloud.ru.'),title,box,toolButton('Сохранить сценарий',async()=>{try{await api('save-recipe',{agent:a,title:title.value,steps:selected});if(valid())showTool('role')}catch(e){if(valid())reportError(e)}}));
      const stepLabels=Object.fromEntries((report.recipe_steps||[]).map(r=>[r.id,r.label]));
      const recipes=el('div','toolresults');c.append(recipes);renderToolRows(recipes,report.recipes||[],'Сценариев ещё нет.',x=>{const b=toolEntry(x.title,(x.steps||[]).map(k=>stepLabels[k]||k).join(' → '));const detail=el('div','recipe-result');detail.hidden=true;b.append(toolButton('Выполнить локально',async()=>{try{const result=await api('run-recipe',{agent:a,id:x.id});if(valid()){detail.replaceChildren();for(const step of result.results){const v=step.result,card=el('section','recipe-step');card.append(el('strong','',step.label));let summary='';
            if(step.step==='database_check')summary=(v.verdict||v.status)+' · проверок: '+(v.checks||[]).length;
            else if(step.step==='court_status')summary='Выполняются: '+v.counts.pending+' · завершены: '+v.counts.complete+' · прерваны: '+v.counts.unknown;
            else if(step.step==='chronicle')summary='Запросы: '+v.counts.requests+' · уроки: '+v.counts.confirmed_lessons+' · поручения: '+v.counts.court_runs;
            else if(step.step==='growth')summary='Подтверждено: '+v.totals.confirmed+' · помогло: '+v.totals.helped+' · навыки: '+v.totals.received;
            else if(step.step==='shared_library')summary='Опубликовано: '+v.count;
            else if(step.step==='own_documents')summary='Документов: '+(Array.isArray(v)?v.length:0);
            card.append(toolText(summary,'tooltext'));const more=el('details','recipe-more');more.append(el('summary','','Детали проверки'),el('pre','',JSON.stringify(v,null,2)));card.append(more);detail.append(card)}detail.hidden=false;$('toolstatus').textContent='Локальный сценарий выполнен · '+result.results.length+' шагов'}}catch(e){if(valid())reportError(e)}}),toolButton('Удалить',async()=>{if(!confirm('Удалить сохранённый сценарий?'))return;try{await api('delete-recipe',{agent:a,id:x.id});if(valid())showTool('role')}catch(e){if(valid())reportError(e)}}),detail);return b});
   }
   c.append(toolButton('Обновить рабочее ядро',()=>showTool('role')));
  }else if(tab==='knowledge'){
   const q=toolField('Что найти в памяти?',800),list=el('div','toolresults');
   c.append(toolText('Поиск выполняется локально в личной памяти, документах и общем подтверждённом опыте.'),q,toolButton('Найти',async()=>{try{const r=await api('retrieve-knowledge',{agent:a,question:q.value});if(valid())renderToolRows(list,r.results,'Совпадений нет.',x=>{const row=toolEntry(({memory:'Личная память',lesson:'Личный урок',lessons:'Личный урок',shared:'Общий опыт',document:'Документ',documents:'Документ'})[x.source]||x.source+' · '+toolName(x.agent),x.text);if(x.match)row.append(toolText((window.courtMatchLabel?window.courtMatchLabel(x.match):'Совпадение')+' · '+(x.source_id||''),'court-meta'));return row})}catch(e){if(valid())reportError(e)}}),list);if(window.renderKnowledgeGap)window.renderKnowledgeGap(a,c,q,valid)
  }else if(tab==='documents'){
   const title=toolField('Название документа',200),body=toolField('Текст документа',24000,true),file=el('input');file.type='file';file.accept='.txt,.md,text/plain,text/markdown';file.setAttribute('aria-label','Выбрать локальный текстовый файл');
   file.onchange=async()=>{try{const f=file.files[0];if(!f)return;if(f.size>150000)throw Error('Файл слишком большой');const txt=await f.text();if(txt.length>24000)throw Error('Не более 24 000 символов');title.value=f.name;body.value=txt}catch(e){reportError(e)}};
   c.append(toolText('TXT/Markdown или вставленный текст. Файлы остаются в локальной базе; для отправки в модель потребуется отдельное подтверждение.'),file,title,body,toolButton('Сохранить документ',async()=>{try{await api('import-document',{agent:a,title:title.value,text:body.value});if(valid()){window.dispatchEvent(new Event('atlas-update'));showTool(tab)}}catch(e){if(valid())reportError(e)}}));
   const rows=await api('list-documents',{agent:a});if(!valid())return;const list=el('div','toolresults');c.append(list);renderToolRows(list,rows,'Документов пока нет.',x=>{const b=toolEntry(x.title,'Локальный документ');b.append(toolButton('Удалить',async()=>{if(!confirm('Удалить этот документ?'))return;try{await api('delete-document',{agent:a,id:x.id});if(valid()){window.dispatchEvent(new Event('atlas-update'));showTool(tab)}}catch(e){reportError(e)}}));return b});
  }else if(tab==='shared'){
   c.append(toolText('Только опыт, которым ты явно разрешил поделиться. Исправление или отмена исходного урока отзывает его из общей библиотеки.'));
   const rows=await api('shared-library',{agent:a});if(!valid())return;const list=el('div','toolresults');c.append(list);renderToolRows(list,rows,'Общих уроков пока нет. Открой ветвь развития и поделись подтверждённым уроком.',x=>{const b=toolEntry(toolName(x.agent)+' · '+(x.outcome==='helped'?'Помогло':'Не помогло'),x.text);if(x.agents)b.append(toolText('Доступ: '+x.agents.map(toolName).join(', '),'court-meta'));if(x.agent!==a){b.append(toolButton('Принять в навыки',async()=>{try{await api('adopt-shared',{agent:a,id:x.id});if(valid()){$('toolstatus').textContent='Навык принят';window.dispatchEvent(new Event('atlas-update'))}}catch(e){reportError(e)}}),toolButton('Отменить навык',async()=>{try{await api('unadopt-shared',{agent:a,id:x.id});if(valid()){$('toolstatus').textContent='Навык отменён';window.dispatchEvent(new Event('atlas-update'))}}catch(e){reportError(e)}}))}b.append(toolButton('Отозвать',async()=>{if(!confirm('Убрать урок из общей библиотеки?'))return;try{await api('revoke-shared',{id:x.id});if(valid()){window.dispatchEvent(new Event('atlas-update'));showTool(tab)}}catch(e){reportError(e)}}));return b});
  }else if(tab==='growth'){
   const x=await api('growth-summary',{agent:a});if(!valid())return;
   c.append(toolText('Только подтверждённые результаты, без вымышленных уровней и накопления опыта за сообщения.'));
   const labels={completed:'Завершено запросов',confirmed:'Оценено результатов',helped:'Помогло',failed:'Не помогло',shared:'Передано опыта',received:'Принято навыков',available:'Доступно общего опыта',documents:'Документы'};
   const grid=el('div','toolmetrics');for(const [k,l] of Object.entries(labels)){const b=el('div','toolmetric');b.append(el('b','',String(x[k]??0)),el('span','',l));grid.append(b)}c.append(grid);
   if(window.renderGrowthHistory)await window.renderGrowthHistory(a,c,valid);
   if(x.confirmed){const meter=el('progress');meter.max=x.confirmed;meter.value=x.helped;meter.setAttribute('aria-label','Доля подтверждённых удачных результатов');c.append(meter,toolText(Math.round(x.helped*100/x.confirmed)+'% успешных среди оценённых; это не оценка интеллекта.'))}
  }else if(tab==='research'){
   const q=toolField('Публичный поисковый запрос',300),source=el('select');source.setAttribute('aria-label','Источник');for(const [k,v] of [['wiki_ru','Википедия · RU'],['wiki_en','Wikipedia · EN'],['crossref','Crossref · научные работы'],['github','GitHub · репозитории']])source.append(new Option(v,k));
   const results=el('div','toolresults');c.append(toolText('Только введённый запрос уйдёт выбранному публичному источнику, без памяти и ключа Cloud.ru. Поисковые выдержки не заменяют полный источник.'),q,source,toolButton('Искать в интернете',async()=>{if(!q.value.trim())return;if(!confirm('Отправить только этот поисковый запрос выбранному источнику?'))return;try{$('toolstatus').textContent='Поиск…';const r=await api('research',{query:q.value,source:source.value});if(!valid())return;$('toolstatus').textContent=r.note;renderToolRows(results,r.results,'Результатов нет.',x=>{const b=toolEntry(x.title,[x.date,x.snippet].filter(Boolean).join(' · '));const link=el('a','sourcelink','Открыть источник ↗');link.href=x.url;link.target='_blank';link.rel='noopener noreferrer';b.append(link);const save=toolButton('Сохранить выдержку в личные документы',async()=>{try{await api('import-document',{agent:a,title:x.title.slice(0,200),text:[x.url,x.date,x.snippet].join('\n')});if(valid()){$('toolstatus').textContent='Сохранено локально';window.dispatchEvent(new Event('atlas-update'))}}catch(e){reportError(e)}});b.append(save);return b})}catch(e){if(valid())reportError(e)}}),results)
  }else if(tab==='guard'){
   const r=await api('guard-report');if(!valid())return;
   c.append(toolText(r.note),toolEntry('Cloud.ru',r.connected?'Подключён · '+(r.model||'модель не выбрана'):'Отключён'),toolEntry('Запросы',r.pending+' выполняются · '+r.unknown+' с неизвестным результатом'));
   for(const rule of r.rules)c.append(toolEntry('✓ Правило защиты',rule));if(window.renderPermissionControls)await window.renderPermissionControls(c,valid)
  }
 }catch(e){if(valid())reportError(e)}
}
