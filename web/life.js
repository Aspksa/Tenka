'use strict';
// A local, source-bound timeline of character changes and narrative obligations.
(()=>{
 const TABS=[['state','Состояния','states'],['relation','Отношения','relations'],['hook','Нити','hooks'],['development','Развитие','developments']];
 const PROPS={state:'states',relation:'relations',hook:'hooks',development:'developments'};
 const NO_ROWS={state:'Отслеживай состояние, внешний вид, настроение и место героя после сцены.',relation:'История отношений появится здесь из сохранённых связей мира.',hook:'Обещания, тайны, зацепки и сюжетные нити можно записать с главой предполагаемой развязки.',development:'Зафиксируй, как изменилось качество героя, и привяжи перемену к принятой части.'};
 const LABEL={state:'состояние',hook:'нить',development:'перемену'};
 const HOOK_KIND={promise:'Обещание',secret:'Тайна',clue:'Зацепка',thread:'Сюжетная нить'};
 const HOOK_STATUS={planned:'Замысел',open:'Открыта',resolved:'Разрешена',inactive:'Не действует'};
 const REASON={missing_source:'Источник потерян',source_reopened:'Часть возвращена в черновик',source_changed:'Источник изменён',not_before_scene:'Позднее выбранной сцены',character_inactive:'Герой недоступен в этот момент'};
 let ctx=null,data=null,epoch=0,mode='state',overview=false,editing=null,notice='',filter=null;
 const root=()=>$('novel-life');
 const safe=v=>v==null?'':String(v);
 const button=(label,fn,cls='quiet')=>{const b=el('button',cls,label);b.type='button';b.onclick=fn;return b};
 const all=k=>Array.isArray(data?.[PROPS[k]])?data[PROPS[k]]:[];
 const characters=()=>Array.isArray(data?.characters)?data.characters:[];
 const name=id=>characters().find(c=>c.id===id)?.name||'Герой';
 // The server masks future hook resolution. The view additionally excludes
 // future-dated records from temporal mode instead of offering editable spoilers.
 const future=r=>['not_before_scene','character_inactive'].includes(r.reason)||r.source?.reason==='not_before_scene'||r.opening_source?.reason==='not_before_scene';
 const rows=k=>all(k).filter(r=>overview||!future(r));
 const canDiscard=()=>!editing?.busy&&(!editing?.dirty||confirm('Закрыть несохранённую запись развития?'));
 function chronological(items){return [...items].sort((a,b)=>{const x=a.source||a.opening_source||{},y=b.source||b.opening_source||{};return (x.chapter||0)-(y.chapter||0)||(x.part||0)-(y.part||0)||a.id-b.id})}
 function paired(label,value){const d=el('div','life-pair');d.append(el('span','',label),el('strong','',safe(value)));return d}
 function pill(t,cls=''){return el('span','world-pill '+cls,t)}
 function sourceLine(src,caption,reason){
  const row=el('div','world-source life-source');if(caption)row.append(el('span','life-source-prefix',caption));
  if(!src)row.append(pill(reason?(REASON[reason]||'Не действует'):'Авторская основа',reason?'inactive':'plan'));
  else{const invalid=reason||src.reason||src.active===false;row.append(pill(invalid?(REASON[reason||src.reason]||'Источник не действует'):'Принятая часть',invalid?'inactive':'canon'));if(src.label)row.append(el('span','',src.label))}
  return row
 }
 function header(title,record,kind){const card=el('article','world-card life-card'),top=el('div','world-card-head');top.append(el('h3','',title));if(overview&&kind!=='relation')top.append(button('Изменить',()=>startEdit(record)));card.append(top);return card}
 function stateCard(r){
  const b=header(r.character_name||name(r.character_id),r,'state');b.append(sourceLine(r.source,'',r.reason));
  if(r.active!==false)b.append(pill(r.effective===false?'Предыдущее состояние':'Актуальное состояние',r.effective===false?'inactive':'knows'));
  const values=el('div','life-state-grid');for(const [k,l] of [['health','Здоровье'],['clothes','Одежда'],['mood','Настроение'],['location','Место']])if(r[k])values.append(paired(l,r[k]));if(values.childElementCount)b.append(values);if(r.detail)b.append(el('p','world-copy',r.detail));return b
 }
 function relationCard(r){
  const b=header((r.from_name||name(r.from_id))+' → '+(r.to_name||name(r.to_id)),r,'relation');b.append(sourceLine(r.source,'',r.reason));
  const line=el('div','life-relation-status');line.append(el('strong','world-key',r.kind));if(r.active!==false)line.append(pill(r.effective===false?'Предыдущее отношение':'Актуальное отношение',r.effective===false?'inactive':'knows'));b.append(line);
  if(r.detail)b.append(el('p','world-copy',r.detail));return b
 }
 function hookCard(r){
  const b=header(r.title,r,'hook'),line=el('div','life-hook-status');line.append(pill(HOOK_KIND[r.kind]||r.kind,'plan'),pill(HOOK_STATUS[r.status]||r.status,r.status==='resolved'?'canon':r.status==='inactive'?'inactive':r.status==='open'?'arc-active':'plan'));if(r.overdue)line.append(pill('Срок прошёл','life-warning'));
  b.append(line);if(r.detail)b.append(el('p','world-copy',r.detail));b.append(sourceLine(r.opening_source,'Открытие',r.opening_source?.reason));if(r.target_chapter!=null)b.append(el('p','life-target','Целевая глава '+r.target_chapter));
  // In temporal mode a resolved source is shown only when the server says
  // the resolution was valid before that scene; never infer a future payoff.
  if(r.resolution_source&&(overview||(r.status==='resolved'&&r.resolution_source.active===true)))b.append(sourceLine(r.resolution_source,'Развязка'));
  return b
 }
 function developmentCard(r){
  const b=header((r.character_name||name(r.character_id))+' · '+r.trait,r,'development');b.append(sourceLine(r.source,'',r.reason));const changes=el('div','life-change');const before=el('div','life-before');before.append(el('span','eyebrow','РАНЬШЕ'),el('p','',r.before));const after=el('div','life-after');after.append(el('span','eyebrow','ТЕПЕРЬ'),el('p','',r.after));changes.append(before,el('span','life-change-arrow','→'),after);b.append(changes);if(r.detail)b.append(el('p','world-copy',r.detail));return b
 }
 const cardFor=r=>({state:stateCard,relation:relationCard,hook:hookCard,development:developmentCard}[mode])(r);
 function field(label,control,hint){const d=el('label','world-field');d.append(el('span','',label),control);if(hint)d.append(el('small','',hint));return d}
 function input(label,key,v,{max=500,long=false,required=false,placeholder=''}={}){const c=el(long?'textarea':'input');c.name=key;c.value=safe(v);c.required=required;c.maxLength=max;c.placeholder=placeholder;c.setAttribute('aria-label',label);if(long)c.rows=3;return field(label,c)}
 function select(label,key,v,opts,required=false,hint=''){const c=el('select');c.name=key;c.required=required;c.setAttribute('aria-label',label);for(const [x,t] of opts){const o=el('option','',t);o.value=safe(x);c.append(o)}if(opts.some(([x])=>safe(x)===safe(v)))c.value=safe(v);return field(label,c,hint)}
 function chapter(label,key,v){const c=el('input');c.type='number';c.name=key;c.min='1';c.max='2000';c.step='1';c.value=safe(v);c.setAttribute('aria-label',label);return field(label,c,'При желании укажи главу, к которой следует вернуться к нити.')}
 function chooseCharacter(v){return select('Герой','character_id',v,[[null,'Выбери героя'],...characters().map(c=>[c.id,c.name])],true)}
 function choosePart(label,key,v,required=false,src=null){const parts=Array.isArray(data?.parts)?data.parts:[],missing=v!=null&&!parts.some(p=>String(p.id)===String(v));const hint=missing?'Прежняя часть не принята; выбери источник заново.':src?.reason==='source_changed'?'Сохранение подтвердит связь с новой версией принятой части.':required?'Только принятая часть.':key==='resolved_part_id'?'Оставь пустым, пока развязка не подтверждена принятой частью.':mode==='hook'?'Без источника — авторский замысел. Нить не считается открытой в рукописи.':'Без источника — авторская основа, а не событие рукописи.';return select(label,key,v,[[null,required?'Выбери принятую часть':key==='resolved_part_id'?'Нить пока открыта':'Без источника'],...parts.map(p=>[p.id,p.label||('Глава '+p.chapter+', часть '+p.part+' · '+p.title)])],required,hint)}
 function startEdit(r=null){if(!canDiscard())return;editing={record:r,draft:null,dirty:false,busy:false};render();root().querySelector('form.life-form input, form.life-form select, form.life-form textarea')?.focus()}
 function formFor(){
  const saved=editing,record={...(saved.record||{}),...(saved.draft||{})},f=el('form','world-form life-form');f.setAttribute('aria-label',saved.record?'Редактирование развития':'Новая запись развития');
  const heading=el('div','world-form-head');heading.append(el('h3','',saved.record?'Изменить '+LABEL[mode]:'Добавить '+LABEL[mode]),button('Отмена',()=>{if(canDiscard()){editing=null;render()}}));f.append(heading);const fields=el('div','world-form-fields');f.append(fields);
  if(mode==='state')fields.append(chooseCharacter(record.character_id),choosePart('Источник','part_id',record.part_id,false,record.source),input('Здоровье','health',record.health,{long:true}),input('Одежда','clothes',record.clothes,{long:true}),input('Настроение','mood',record.mood,{long:true}),input('Место','location',record.location),input('Дополнительно','detail',record.detail,{long:true}));
  if(mode==='hook')fields.append(input('Название','title',record.title,{max:150,required:true}),select('Тип нити','kind',record.kind||'thread',Object.entries(HOOK_KIND),true),choosePart('Открылась в части','opened_part_id',record.opened_part_id,false,record.opening_source),chapter('Целевая глава','target_chapter',record.target_chapter),input('Замысел или обещание','detail',record.detail,{long:true,max:1000,placeholder:'Что именно должно получить развитие?'}),choosePart('Развязка подтверждена частью','resolved_part_id',record.resolved_part_id,false,record.resolution_source));
  if(mode==='development')fields.append(chooseCharacter(record.character_id),input('Черта характера','trait',record.trait,{max:150,required:true}),input('Раньше','before',record.before,{long:true,required:true}),input('Теперь','after',record.after,{long:true,required:true}),choosePart('Источник перемены','part_id',record.part_id,true,record.source),input('Причина перемены','detail',record.detail,{long:true,max:700}));
  const footer=el('div','world-form-footer'),save=el('button','gold','Сохранить запись');save.type='submit';const msg=el('p','world-form-message');msg.setAttribute('role','status');footer.append(msg,save);
  if(saved.record)footer.append(button('Удалить',async()=>{if(!confirm('Удалить эту запись из развития романа?'))return;await mutate('life-delete',{novel_id:ctx.novel_id,kind:mode,id:saved.record.id},f,msg)},'world-delete quiet'));
  f.append(footer);
  function readFields(){const result={};for(const [k,v] of new FormData(f))result[k]=['character_id','part_id','opened_part_id','resolved_part_id','target_chapter'].includes(k)?v===''?null:Number(v):v;return result}
  const changed=()=>{saved.dirty=true;saved.draft=readFields()};f.addEventListener('input',changed);f.addEventListener('change',changed);
  f.onsubmit=async e=>{e.preventDefault();const record=readFields();
   if(mode==='state'&&!['health','clothes','mood','location','detail'].some(k=>record[k]?.trim())){msg.textContent='Укажи хотя бы одно изменение состояния.';return}
   if(mode==='hook'){
    if(record.resolved_part_id!=null&&record.opened_part_id==null){msg.textContent='Развязка требует принятой части открытия.';return}
    const opening=data.parts?.find(p=>p.id===record.opened_part_id),resolution=data.parts?.find(p=>p.id===record.resolved_part_id);
    if(opening&&record.target_chapter!=null&&record.target_chapter<opening.chapter){msg.textContent='Целевая глава не может быть раньше открытия нити.';return}
    if(opening&&resolution&&(resolution.chapter<opening.chapter||resolution.chapter===opening.chapter&&resolution.part<opening.part)){msg.textContent='Развязка не может предшествовать открытию нити.';return}
    if(saved.record&&record.resolved_part_id!==saved.record.resolved_part_id&&['title','detail','kind','opened_part_id'].some(k=>safe(record[k]).trim()!==safe(saved.record[k]).trim())){msg.textContent='Сначала сохрани изменение открытия нити, затем отдельно отметь развязку.';return}
   }
   if(mode==='development'&&record.before.trim()===record.after.trim()){msg.textContent='Опиши, что действительно изменилось.';return}
   const args={novel_id:ctx.novel_id,kind:mode,record};if(saved.record)args.id=saved.record.id;await mutate('life-save',args,f,msg)
  };return f
 }
 async function mutate(route,args,form,msg){const saved=editing,target=ctx;if(!saved||saved.busy)return;saved.busy=true;for(const b of form.querySelectorAll('button'))b.disabled=true;msg.textContent='Сохраняю…';
  try{await api(route,args);window.dispatchEvent(new Event('story-world-updated'));if(ctx!==target||editing!==saved)return;editing=null;notice=route==='life-delete'?'Запись удалена.':'Запись сохранена локально.';await readLife();if(ctx===target){const workspace=document.querySelector('.novelworkspace');if(workspace)workspace.scrollTop=0}}
  catch(e){if(ctx===target&&editing===saved){saved.busy=false;msg.textContent=e.message||String(e);for(const b of form.querySelectorAll('button'))b.disabled=false}}
 }
 function setOverview(v,openForm=false){if(!canDiscard())return;const target=ctx,tab=mode;overview=v;editing=null;filter=null;notice='';data=null;readLife().then(()=>{if(ctx===target&&mode===tab&&openForm&&overview&&mode!=='relation'&&data)startEdit()})}
 function alertBox(){const alerts=Array.isArray(data?.alerts)?data.alerts:[];if(!alerts.length)return null;const box=el('details','life-alerts');box.open=alerts.length<4;box.append(el('summary','','Требуют внимания · '+(data.alerts_total??alerts.length)));if((data.alerts_total??alerts.length)>alerts.length)box.append(el('p','muted','Показано '+alerts.length+' из '+data.alerts_total));const list=el('div','life-alert-list');for(const a of alerts){const line=el('div','life-alert');line.append(el('span','world-pill life-warning',(a.anchor_kind==='opening'?'Открыта: гл. ':'Глава ')+a.target_chapter),el('strong','',a.title),el('p','',a.message||'Запланированный срок уже прошёл. Проверь нить истории.'));list.append(line)}box.append(list);return box}
 function render(){const host=root();if(!host||!data)return;host.replaceChildren();const intro=el('div','world-intro');const title=el('div');title.append(el('div','eyebrow','ХРОНИКА ИСТОРИИ'),el('h3','','Развитие романа'),el('p','muted','Состояния, отношения, обещания и перемены героев с точным источником. Сроки показывают только сохранённые планы автора.'));intro.append(title);const scope=el('select');scope.setAttribute('aria-label','Период развития');for(const [v,t] of [['part','До выбранной части'],['all','Весь роман · правки']]){const opt=el('option','',t);opt.value=v;scope.append(opt)}scope.value=overview?'all':'part';scope.onchange=()=>{if(!canDiscard()){scope.value=overview?'all':'part';return}setOverview(scope.value==='all')};intro.append(scope);host.append(intro);
  const alerts=alertBox();if(alerts)host.append(alerts);
  const tabs=el('nav','world-tabs');tabs.setAttribute('aria-label','Разделы развития');for(const [id,title] of TABS){const b=button(title,()=>{if(mode===id)return;if(!canDiscard())return;editing=null;mode=id;filter=null;notice='';render()},'world-tab'+(mode===id?' active':''));b.append(el('small','',String(rows(id).length)));b.setAttribute('aria-pressed',String(mode===id));tabs.append(b)}host.append(tabs);
  const tools=el('div','world-tools'),status=el('p','muted',notice||(!overview?'До выбранной части · глава '+(data.chapter??'—')+' · без будущих развязок.':''));status.setAttribute('role','status');tools.append(status);
  if(mode==='relation')tools.append(button('Мир романа ↗',()=>{$('novel-world-tab').click()},'outline'));
  else if(!editing){const add=button(overview?'+ Добавить '+LABEL[mode]:'Весь роман · добавить '+LABEL[mode],()=>overview?startEdit():setOverview(true,true),'outline');if(mode!=='hook'&&!characters().some(c=>overview||c.active!==false)){add.disabled=true;status.textContent='Сначала добавь героя в разделе «Мир».'}if(mode==='development'&&!data.parts?.length){add.disabled=true;status.textContent='Перемену можно привязать к принятой части.'}tools.append(add)}
  host.append(tools);if(editing&&overview)host.append(formFor());
  let records=chronological(rows(mode));if(['state','relation','development'].includes(mode)&&characters().length>1){
   const select=el('select');select.setAttribute('aria-label','Показать развитие героя');const opts=[[null,'Все герои'],...characters().filter(c=>overview||c.active!==false).map(c=>[c.id,c.name])];for(const [id,t] of opts){const o=el('option','',t);o.value=safe(id);select.append(o)}select.value=safe(filter);select.onchange=()=>{filter=select.value?Number(select.value):null;render()};const toolbar=el('div','life-filter');toolbar.append(el('span','muted','Герой'),select);host.append(toolbar);if(filter!=null)records=records.filter(r=>mode==='relation'?r.from_id===filter||r.to_id===filter:r.character_id===filter)
  }
  const list=el('div','world-list life-list '+(mode==='state'?'life-states':''));if(!records.length)list.append(el('div','world-empty',NO_ROWS[mode]));else for(const r of records)list.append(cardFor(r));host.append(list)
 }
 async function readLife(){if(!ctx||!root())return;const target=ctx,id=++epoch,host=root();host.setAttribute('aria-busy','true');if(!data)host.replaceChildren(el('p','muted','Загружаю хронику…'));
  try{const result=await api('life-state',{novel_id:target.novel_id,part_id:overview?null:target.part_id});if(id!==epoch||ctx!==target)return;data=result;render()}
  catch(e){if(id===epoch&&ctx===target){host.replaceChildren(el('p','world-error',e.message||String(e)),button('Повторить',readLife,'outline'))}}
  finally{if(id===epoch)host.removeAttribute('aria-busy')}
 }
 window.renderStoryLife=(novel_id,part_id)=>{if(!root())return Promise.resolve();if(!ctx||ctx.novel_id!==novel_id){data=null;mode='state';overview=false;editing=null;filter=null;notice=''}if(!ctx||ctx.novel_id!==novel_id||ctx.part_id!==part_id){ctx={novel_id,part_id};data=null;notice='';if(editing?.busy)editing=null}return readLife()};
})();
