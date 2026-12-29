'use strict';
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=tenka-token]').content;
let state,agent='empress',generation=0,editId=null,prepared=null,pending=false,previewEpoch=0;
const drafts={};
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
 for(const a of state.agents){const b=el('button','agent'+(a.id===agent?' active':''));b.type='button';b.dataset.agent=a.id;b.setAttribute('aria-pressed',String(a.id===agent));b.append(el('span','seal',a.id==='empress'?'天':'狐'));const t=el('span');t.append(el('strong','',a.name),el('small','',a.role));b.append(t);b.onclick=()=>switchAgent(a.id);$('agents').append(b)}
}
function drawHistory(rows){
 const h=$('history');h.replaceChildren();
 if(!rows.length){const w=el('div','welcome');w.append(el('span','',agent==='empress'?'♛':'◇'),el('div','',current().description),el('small','','Начни разговор или сохрани личную запись.'));h.append(w)}
 for(const r of rows){const a=el('div','message '+r.role);a.append(el('b','',r.role==='user'?'Ты':current().name),el('div','',r.text));h.append(a)}h.scrollTop=h.scrollHeight;
}
function drawMemory(rows){
 const m=$('memlist');m.replaceChildren();if(!rows.length)m.append(el('p','empty','Память пока пуста.'));
 for(const r of rows){const c=el('div','memorycard',r.text),tools=el('span','tools'),e=el('button','','Изменить'),d=el('button','','Удалить');e.type=d.type='button';e.onclick=()=>{editId=r.id;$('memtext').value=r.text;$('memsave').textContent='Сохранить изменения';$('cancelmem').hidden=false;$('memtext').focus()};d.onclick=async()=>{if(!confirm('Удалить эту запись из личной памяти?'))return;const a=agent;try{const out=await api('delete-memory',{agent:a,id:r.id});if(agent===a)drawMemory(out);window.dispatchEvent(new Event('atlas-update'))}catch(x){$('status').textContent=x.message}};tools.append(e,d);c.append(tools);m.append(c)}
}
function clearEdit(){editId=null;$('memtext').value='';$('memsave').textContent='+ Сохранить';$('cancelmem').hidden=true;}
async function switchAgent(id){
 if(!state)return;const seq=++generation;
 drafts[agent]=$('question').value;agent=id;$('question').value=drafts[id]||'';clearEdit();drawState();$('name').textContent=current().name;$('hallrole').textContent=current().title;$('desc').textContent=current().description;$('memdesc').textContent='Личная память · '+current().name;$('question').placeholder='Напиши: '+current().name+'…';$('status').textContent='Локальный чат';$('history').replaceChildren();$('memlist').replaceChildren();
 try{const [h,m]=await Promise.all([api('history',{agent:id}),api('memory',{agent:id})]);if(seq!==generation)return;drawHistory(h);drawMemory(m)}catch(e){if(seq===generation)$('status').textContent=e.message}
}
$('cancelmem').onclick=clearEdit;
$('memform').onsubmit=async e=>{e.preventDefault();const a=agent;try{const out=await api('save-memory',{agent:a,text:$('memtext').value,id:editId});if(a===agent){clearEdit();drawMemory(out);window.dispatchEvent(new Event("atlas-update"))}}catch(e){$('status').textContent=e.message}};
$('settings').onclick=()=>$('settingsdialog').showModal();
document.querySelectorAll('[data-close]').forEach(x=>x.onclick=()=>$(x.dataset.close).close());
$('connect').onclick=async()=>{const b=$('connect');b.disabled=true;$('settingsstatus').textContent='Загружаю каталог…';try{state=await api('connect',{key:$('key').value});$('key').value='';drawState();$('settingsstatus').textContent='Каталог получен: '+state.models.length+' моделей'}catch(e){$('settingsstatus').textContent=e.message}finally{b.disabled=false}};
$('disconnect').onclick=async()=>{try{state=await api('disconnect');drawState();$('settingsstatus').textContent='Ключ удалён из памяти'}catch(e){$('settingsstatus').textContent=e.message}};
$('model').onchange=async()=>{try{if(!$('model').value){drawState();return}state=await api('select',{model:$('model').value});drawState()}catch(e){$('settingsstatus').textContent=e.message}};
async function prepare(){
 if(pending||!$('question').value.trim())return;
 if(!state.connected||!state.model){$('settingsdialog').showModal();$('settingsstatus').textContent='Сначала подключи ключ и выбери модель.';return}
 $('previewdialog').showModal();await refreshPreview();
}
async function refreshPreview(){
 const epoch=++previewEpoch;prepared=null;$('confirm').disabled=true;$('previewstatus').textContent='Готовлю точный контекст…';$('previewtext').textContent='';
 try{const p=await api('preview',{agent,question:$('question').value,include_history:$('includehistory').checked,include_memory:$('includememory').checked,include_lessons:$('includelessons').checked});if(epoch!==previewEpoch)return;prepared=p;$('previewmodel').textContent=current().name+' · '+p.model;$('previewtext').textContent=p.messages.map(m=>m.role.toUpperCase()+':\n'+m.content).join('\n\n');$('confirm').disabled=false;$('previewstatus').textContent=''}catch(e){if(epoch===previewEpoch)$('previewstatus').textContent=e.message}
}
$('prepare').onclick=prepare;$('includehistory').onchange=$('includememory').onchange=$('includelessons').onchange=refreshPreview;
$('question').onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter'){e.preventDefault();prepare()}};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function monitor(p){
 pending=true;$('prepare').disabled=true;$('status').textContent='Придворный готовит ответ…';
 try{
 let r;for(let i=0;i<200;i++){r=await api('request',{agent:p.agent,id:p.id});if(r.status!=='pending')break;await wait(600)}
 if(r.status==='pending'){throw Error('Запрос всё ещё выполняется. Обнови страницу для проверки.')}
 localStorage.removeItem('tenka-pending');
 if(r.status==='complete'){
  const same=agent===p.agent;const sent=p.question;
  if(same&&$('question').value.trim()===sent)$('question').value='';
  if((drafts[p.agent]||'').trim()===sent)drafts[p.agent]='';
  if(same){drawHistory(await api('history',{agent:p.agent}));$('status').textContent='Ответ сохранён'}
 }else $('status').textContent=r.error||'Результат не подтверждён';
 }catch(e){if(e.message==='Запрос не найден')localStorage.removeItem('tenka-pending');$('status').textContent=e.message+' Автоповтора нет.'}finally{pending=false;$('prepare').disabled=false;window.dispatchEvent(new Event('atlas-update'))}
}
$('confirm').onclick=async()=>{if(!prepared||pending)return;const p={id:prepared.id,agent:prepared.agent,question:prepared.messages.at(-1).content};pending=true;$('confirm').disabled=true;$('prepare').disabled=true;try{localStorage.setItem('tenka-pending',JSON.stringify(p));$('previewdialog').close();await api('send',{agent:p.agent,id:p.id});window.dispatchEvent(new Event('atlas-update'));await monitor(p)}catch(e){$('status').textContent=e.message+' Запрос не повторён.';try{await monitor(p)}catch(_){}finally{pending=false;$('prepare').disabled=false}}};
async function init(){try{state=await api('state');await switchAgent('empress');let raw=localStorage.getItem('tenka-pending');if(raw){try{let p=JSON.parse(raw);await monitor(p)}catch(_){localStorage.removeItem('tenka-pending')}}}catch(e){$('status').textContent=e.message}}
init();
