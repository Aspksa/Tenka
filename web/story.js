'use strict';
// Literary world. Every record and graph edge is read from the local novel store.
// This view never calls an AI provider and never changes the manuscript itself.
(()=>{
 const TABS=[['character','Герои','characters'],['relation','Связи','relations'],['arc','Арки','arcs'],['event','Хронология','events'],['knowledge','Знания','knowledge']];
 const TITLES={character:'героя',relation:'связь',arc:'сюжетную арку',event:'событие',knowledge:'знание героя'};
 const EMPTY={character:'Добавь героя: его характер, голос, цель и внутренний конфликт.',relation:'Запиши отношение между двумя героями. На карте появится настоящая связь.',arc:'Запланируй цель, препятствие и развязку. Арки остаются авторским планом.',event:'После принятия части здесь можно отметить, кто, где и что сделал.',knowledge:'Укажи, что знает или не знает герой в выбранный момент истории.'};
 const ARC_STATUS={planned:'Замысел',active:'В развитии',resolved:'Завершена'};
 const SOURCE_REASONS={missing_source:'Источник потерян',source_reopened:'Часть возвращена в черновик',source_changed:'Источник изменён',not_before_scene:'Позднее выбранной сцены',character_inactive:'Герой не активен в этот момент'};
 const KIND_PROPS={character:'characters',relation:'relations',arc:'arcs',event:'events',knowledge:'knowledge'};
 let world=null,context=null,serial=0,mode='character',editing=null,focus=null,overview=false,notice='';
 const root=()=>$('novel-world');
 const arrays=k=>Array.isArray(world?.[KIND_PROPS[k]])?world[KIND_PROPS[k]]:[];
 const charName=id=>arrays('character').find(x=>x.id===id)?.name||('Герой №'+id);
 const button=(label,fn,cls='quiet')=>{const b=el('button',cls,label);b.type='button';b.onclick=fn;return b};
 const safeText=v=>v==null?'':String(v);
 function sourceBadge(record){
  if(record.record_type==='arc'||record.status&&ARC_STATUS[record.status])return el('span','world-pill plan','Авторский план');
  if(!record.source)return el('span','world-pill plan','Авторская основа');
  if(record.active===false||record.source.active===false)return el('span','world-pill inactive',SOURCE_REASONS[record.reason||record.source.reason]||'Не действует в этот момент');
  if(record.effective===false)return el('span','world-pill inactive','Предыдущее состояние');
  return el('span','world-pill canon','Принятая часть');
 }
 function appendSource(container,record){
  const row=el('div','world-source');row.append(sourceBadge(record));
  if(record.source?.label)row.append(el('span','',record.source.label));
  container.append(row)
 }
 function details(container,rows){
  const data=rows.filter(([,v])=>v!==undefined&&v!==null&&String(v).trim());if(!data.length)return;
  const list=el('dl','world-details');for(const [k,v] of data){list.append(el('dt','',k),el('dd','',safeText(v)))}container.append(list)
 }
 function card(record,title,body){
  const box=el('article','world-card'),top=el('div','world-card-head');top.append(el('h3','',title),button('Изменить',()=>startEdit(record)));
  box.append(top);appendSource(box,record);body(box);return box
 }
 function recordCard(record){
  if(mode==='character')return card(record,record.name,b=>{
   if(record.goal)b.append(el('p','world-lead','Цель: '+record.goal));
   const more=el('details','world-disclosure');more.append(el('summary','','Характер и голос'));
   details(more,[['Внешность',record.appearance],['Характер',record.personality],['Манера речи',record.voice],['Цель',record.goal],['Внутренний конфликт',record.conflict]]);
   if(!more.querySelector('dl'))more.append(el('p','muted','Досье ещё не заполнено.'));b.append(more)
  });
  if(mode==='relation')return card(record,charName(record.from_id)+' → '+charName(record.to_id),b=>{
   b.append(el('strong','world-key',record.kind));if(record.detail)b.append(el('p','world-copy',record.detail))
  });
  if(mode==='arc')return card(record,record.title,b=>{
   b.append(el('span','world-pill arc-'+record.status,ARC_STATUS[record.status]||record.status));
   details(b,[['Цель',record.goal],['Препятствие',record.obstacle],['Развязка',record.payoff],['Главы',[record.from_chapter,record.to_chapter].filter(x=>x!=null).join(' → ')]])
  });
  if(mode==='event')return card(record,record.location||'Событие',b=>{
   const names=(record.characters||[]).map(charName);if(names.length)b.append(el('p','muted',names.join(' · ')));if(record.detail)b.append(el('p','world-copy',record.detail))
  });
  return card(record,charName(record.character_id)+' · '+record.topic,b=>{
   b.append(el('span','world-pill '+(record.known?'knows':'unknown-detail'),record.known?'Знает':'Не знает'));
   if(record.detail)b.append(el('p','world-copy',record.detail))
  })
 }
 function confirmDiscard(){return !editing?.busy&&(!editing?.dirty||confirm('Закрыть несохранённую запись мира?'))}
 function startEdit(record=null){if(!confirmDiscard())return;editing={record,dirty:false};render();root().querySelector('form.world-form input, form.world-form select, form.world-form textarea')?.focus()}
 function fieldRow(label,control,hint){const wrap=el('label','world-field');wrap.append(el('span','',label),control);if(hint)wrap.append(el('small','',hint));return wrap}
 function input(label,key,value,{long=false,max=200,required=false,placeholder='',hint=''}={}){
  const field=el(long?'textarea':'input');field.name=key;field.maxLength=max;field.required=required;field.value=safeText(value);field.placeholder=placeholder;field.setAttribute('aria-label',label);if(long)field.rows=3;return fieldRow(label,field,hint)
 }
 function select(label,key,value,options,{required=false,hint=''}={}){
  const field=el('select');field.name=key;field.required=required;field.setAttribute('aria-label',label);
  for(const [v,t] of options){const opt=el('option','',t);opt.value=safeText(v);field.append(opt)}
  if(options.some(([v])=>safeText(v)===safeText(value)))field.value=safeText(value);
  return fieldRow(label,field,hint)
 }
 function characterOpts(){return [['','Выбери героя'],...arrays('character').map(x=>[x.id,x.name])];}
 function sourceField(record,required=false){
  const available=Array.isArray(world?.parts)?world.parts:[],sourceId=Object.hasOwn(record,'part_id')?record.part_id:(record.source?.part_id??null);
  const opts=[[null,required?'Выбери принятую часть':'Без источника · авторская основа'],...available.map(p=>[p.id,p.label||('Глава '+p.chapter+', часть '+p.part+' · '+p.title)])];
  const stale=sourceId!=null&&!available.some(p=>String(p.id)===String(sourceId));
  const hint=stale?'Прежняя часть больше не принята. Выбери источник заново.':record.source?.reason==='source_changed'?'Часть изменилась. Сохранение записи подтвердит новую версию источника.':required?'В хронологии сохраняются только принятые части.':'Источник закрепляет запись за принятой частью; без него это авторская основа, а не событие рукописи.';
  return select('Источник', 'part_id',sourceId,opts,{required,hint})
 }
 function numeric(label,key,value,required=false){
  const field=el('input');field.type='number';field.name=key;field.min='1';field.max='2000';field.step='1';field.required=required;field.value=safeText(value);field.setAttribute('aria-label',label);return fieldRow(label,field)
 }
 function formFor(){
  const snap=editing,record={...(snap.record||{}),...(snap.draft||{})},f=el('form','world-form');f.setAttribute('aria-label',snap.record?'Редактирование записи мира':'Новая запись мира');
  const head=el('div','world-form-head');head.append(el('h3','',snap.record?'Редактировать '+TITLES[mode]:'Добавить '+TITLES[mode]),button('Отмена',()=>{if(confirmDiscard()){editing=null;render()}}));f.append(head);
  const fields=el('div','world-form-fields');f.append(fields);
  if(mode==='character')fields.append(input('Имя','name',record.name,{required:true,max:120}),sourceField(record),input('Внешность','appearance',record.appearance,{long:true,max:500}),input('Характер','personality',record.personality,{long:true,max:500}),input('Манера речи','voice',record.voice,{long:true,max:500}),input('Цель','goal',record.goal,{long:true,max:500}),input('Внутренний конфликт','conflict',record.conflict,{long:true,max:500}));
  if(mode==='relation')fields.append(select('От кого','from_id',record.from_id,characterOpts(),{required:true}),select('К кому','to_id',record.to_id,characterOpts(),{required:true}),input('Характер связи','kind',record.kind,{required:true,max:100,placeholder:'Родство, доверие, соперничество…'}),sourceField(record),input('Как проявляется','detail',record.detail,{long:true,max:700}));
  if(mode==='arc')fields.append(input('Название арки','title',record.title,{required:true,max:150}),select('Состояние замысла','status',record.status||'planned',Object.entries(ARC_STATUS),{required:true}),input('Цель','goal',record.goal,{long:true,max:500}),input('Препятствие','obstacle',record.obstacle,{long:true,max:500}),input('Развязка','payoff',record.payoff,{long:true,max:500}),numeric('С главы','from_chapter',record.from_chapter??1,true),numeric('До главы','to_chapter',record.to_chapter??1,true));
  if(mode==='event'){
   fields.append(sourceField(record,true),input('Место','location',record.location,{max:200}),input('Что произошло','detail',record.detail,{required:true,long:true,max:1000}));
   const box=el('fieldset','world-checklist');box.append(el('legend','','Участники'));for(const c of arrays('character')){const label=el('label','world-check'),check=el('input');check.type='checkbox';check.name='characters';check.value=c.id;check.checked=(record.characters||[]).includes(c.id);label.append(check,el('span','',c.name));box.append(label)}if(!arrays('character').length)box.append(el('p','muted','Герои пока не добавлены.'));fields.append(box)
  }
  if(mode==='knowledge')fields.append(select('Герой','character_id',record.character_id,characterOpts(),{required:true}),select('Состояние знания','known',record.known===false?'false':'true',[['true','Знает'],['false','Не знает']],{required:true}),input('О чём','topic',record.topic,{required:true,max:200}),sourceField(record),input('Детали и обстоятельства','detail',record.detail,{long:true,max:700}));
  const footer=el('div','world-form-footer'),save=el('button','gold','Сохранить запись');save.type='submit';const message=el('p','world-form-message');message.setAttribute('role','status');footer.append(message,save);
  if(snap.record)footer.append(button('Удалить',async()=>{
   if(!confirm('Удалить эту запись из мира романа?'))return;
   await mutate('world-delete',{novel_id:context.novel_id,kind:mode,id:record.id},save,message)
  },'world-delete quiet'));
  f.append(footer);
  function readFields(){const fd=new FormData(f),data={};for(const [k,v] of fd){if(k==='characters')continue;data[k]=['part_id','from_id','to_id','character_id','from_chapter','to_chapter'].includes(k)?(v===''?null:Number(v)):k==='known'?v==='true':v}if(mode==='event')data.characters=fd.getAll('characters').map(Number);return data}
  const changed=()=>{snap.dirty=true;snap.draft=readFields()};f.addEventListener('input',changed);f.addEventListener('change',changed);
  f.onsubmit=async e=>{
   e.preventDefault();const data=readFields();
   if(mode==='event'){if(data.characters.length>20){message.textContent='Выбери не более двадцати участников.';return}}
   if(mode==='relation'&&data.from_id===data.to_id){message.textContent='Выбери двух разных героев.';return}
   if(mode==='arc'&&data.from_chapter!=null&&data.to_chapter!=null&&data.from_chapter>data.to_chapter){message.textContent='Последняя глава не может быть раньше первой.';return}
   const args={novel_id:context.novel_id,kind:mode,record:data};if(snap.record)args.id=record.id;
   await mutate('world-save',args,save,message)
  };return f
 }
 async function mutate(route,args,button,message){
  const target=context,savedEdit=editing;if(savedEdit?.busy)return;savedEdit.busy=true;const form=button.closest('form');for(const b of form.querySelectorAll('button'))b.disabled=true;message.textContent='Сохраняю…';
  try{await api(route,args);window.dispatchEvent(new Event('story-world-updated'));if(context!==target||editing!==savedEdit)return;editing=null;notice=route==='world-delete'?'Запись удалена.':'Запись сохранена локально.';await readWorld();if(context===target){const workspace=document.querySelector('.novelworkspace');if(workspace)workspace.scrollTop=0}}
  catch(e){if(context===target&&editing===savedEdit){savedEdit.busy=false;message.textContent=e.message||String(e);for(const b of form.querySelectorAll('button'))b.disabled=false}}
 }
 const svgNS='http://www.w3.org/2000/svg';
 function svg(tag,attrs={},parent){const n=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(parent)parent.append(n);return n}
 function relationshipGraph(){
  const characters=arrays('character'),relations=arrays('relation'),wrap=el('div','world-graph');
  if(!characters.length)return wrap;
  const controls=el('div','world-graph-head');controls.append(el('span','eyebrow','КАРТА ОТНОШЕНИЙ'));
  const chooser=el('select');chooser.setAttribute('aria-label','Показать отношения героя');for(const [v,t] of [['','Все герои'],...characters.map(c=>[c.id,c.name])]){const opt=el('option','',t);opt.value=v;chooser.append(opt)}chooser.value=focus==null?'':String(focus);chooser.onchange=()=>{focus=chooser.value?Number(chooser.value):null;render()};controls.append(chooser);wrap.append(controls);
  const links=relations.filter(r=>focus==null||r.from_id===focus||r.to_id===focus),relevant=focus==null?characters:characters.filter(c=>c.id===focus||links.some(r=>r.from_id===c.id||r.to_id===c.id));
  const shown=relevant.slice(0,20),shownIds=new Set(shown.map(x=>x.id)),w=760,h=shown.length>12?370:shown.length<=2?175:shown.length<=4?230:300;
  const diagram=svg('svg',{viewBox:`0 0 ${w} ${h}`,role:'group','aria-label':'Связи героев романа'},wrap);
  const defs=svg('defs',{},diagram);for(const [id,color] of [['confirmed','#bca070'],['planned','#a89165'],['inactive','#77717c']]){const marker=svg('marker',{id:'story-arrow-'+id,viewBox:'0 0 8 8',refX:6,refY:4,markerWidth:6,markerHeight:6,orient:'auto-start-reverse'},defs);svg('path',{d:'M 0 0 L 8 4 L 0 8 Z',fill:color},marker)}
  const coords=new Map();const n=shown.length,center={x:w/2,y:h/2};
  // Large rosters use two ellipses; labels never occupy the same radial slot.
  for(let i=0;i<n;i++){
   const c=shown[i],inner=n>12&&i<6,denom=inner?6:n>12?n-6:n,idx=inner?i:n>12?i-6:i,angle=(n===2?0:-Math.PI/2)+idx*2*Math.PI/Math.max(1,denom);
   const rx=inner?125:n===1?0:Math.min(295,83+n*19),ry=inner?62:n===1?0:h/2-50;
   coords.set(c.id,{x:center.x+Math.cos(angle)*rx,y:center.y+Math.sin(angle)*ry})
  }
  // A line exists only for a saved relation. Confirmed and draft sources differ visually.
  const layer=svg('g',{},diagram),drawn=new Map();
  for(const r of links){if(!shownIds.has(r.from_id)||!shownIds.has(r.to_id))continue;
   const a=coords.get(r.from_id),b=coords.get(r.to_id),key=[r.from_id,r.to_id].sort((a,b)=>a-b).join(':'),count=drawn.get(key)||0;drawn.set(key,count+1);
   const dx=b.x-a.x,dy=b.y-a.y,d=Math.max(1,Math.hypot(dx,dy)),mx=(a.x+b.x)/2,my=(a.y+b.y)/2,bend=(count===0?0:count%2?1:-1)*Math.ceil(count/2)*15;
   const status=r.source&&r.active&&r.source.active!==false&&r.effective!==false?'confirmed':r.source?'inactive':'planned';
   const g=svg('g',{'data-world-relation':r.id,class:'world-edge '+status},layer),path=svg('path',{d:`M ${a.x+dx/d*18} ${a.y+dy/d*18} Q ${mx-dy/d*bend} ${my+dx/d*bend} ${b.x-dx/d*21} ${b.y-dy/d*21}`,fill:'none','marker-end':'url(#story-arrow-'+status+')'},g);
   svg('title',{},path).textContent=charName(r.from_id)+' → '+charName(r.to_id)+' · '+r.kind+' · '+(status==='confirmed'?'принятая часть':status==='planned'?'авторская основа':'не действует');
   if(n<9&&count===0){const t=svg('text',{x:mx,y:my-5,'text-anchor':'middle',class:'world-edge-label'},g);t.textContent=r.kind.length>24?r.kind.slice(0,23)+'…':r.kind}
  }
  for(const c of shown){const pos=coords.get(c.id),g=svg('g',{class:'world-person'+(focus===c.id?' selected':''),'data-world-character':c.id,role:'button',tabindex:'0','aria-label':'Связи героя '+c.name},diagram);svg('title',{},g).textContent=c.name;
   svg('circle',{cx:pos.x,cy:pos.y,r:18},g);const mark=svg('text',{x:pos.x,y:pos.y+4,'text-anchor':'middle',class:'world-person-mark'},g);mark.textContent=Array.from(c.name)[0]||'◇';
   const label=svg('text',{x:pos.x,y:pos.y+32,'text-anchor':'middle',class:'world-person-label'},g);label.textContent=c.name.length>18?c.name.slice(0,17)+'…':c.name;
   const choose=()=>{if(editing&&!confirmDiscard())return;editing=null;focus=focus===c.id?null:c.id;render()};g.addEventListener('click',choose);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose()}})
  }
  const actualCount=links.filter(r=>shownIds.has(r.from_id)&&shownIds.has(r.to_id)).length;
  const legend=el('div','world-graph-legend');legend.append(el('span','world-line confirmed','Принятые'),el('span','world-line planned','Авторская основа'),el('span','world-line inactive','Не действует'),el('span','muted',`Героев: ${shown.length}/${relevant.length} · связей: ${actualCount}/${links.length}`));wrap.append(legend);
  if(shown.length<relevant.length)wrap.append(el('p','muted','На карте до 20 героев. Выбери конкретного героя, чтобы увидеть его окружение.'));
  return wrap
 }
 function render(){
  const host=root();if(!host||!world)return;host.replaceChildren();
  const intro=el('div','world-intro');const heading=el('div');heading.append(el('div','eyebrow','МАТЕРИАЛЫ РОМАНА'),el('h3','','Мир истории'),el('p','muted','Досье и отношения, движение сюжета и знания героев. Авторская основа и сюжетные планы отличаются от принятых частей.'));intro.append(heading);
  const view=el('select');view.setAttribute('aria-label','Момент истории');for(const [v,t] of [['part','До выбранной части'],['all','Весь роман']]){const o=el('option','',t);o.value=v;view.append(o)}view.value=overview?'all':'part';view.onchange=()=>{if(!confirmDiscard()){view.value=overview?'all':'part';return}editing=null;overview=view.value==='all';readWorld()};intro.append(view);host.append(intro);
  const tabs=el('nav','world-tabs');tabs.setAttribute('aria-label','Разделы мира');for(const [id,label] of TABS){const b=button(label,()=>{if(mode===id)return;if(!confirmDiscard())return;mode=id;editing=null;notice='';render()},'world-tab'+(mode===id?' active':''));b.append(el('small','',String(arrays(id).length)));b.setAttribute('aria-pressed',String(mode===id));tabs.append(b)}host.append(tabs);
  const top=el('div','world-tools'),status=el('p','muted',notice);status.setAttribute('role','status');top.append(status);
  const add=button('+ Добавить '+TITLES[mode],()=>startEdit(),'outline');
  if(mode==='relation'&&arrays('character').length<2){add.disabled=true;status.textContent='Для связи нужны два героя.'}
  if(mode==='knowledge'&&!arrays('character').length){add.disabled=true;status.textContent='Сначала добавь героя.'}
  if(mode==='event'&&!world.parts?.length){add.disabled=true;status.textContent='Сначала прими хотя бы одну часть романа.'}
  if(!editing)top.append(add);host.append(top);
  if(editing)host.append(formFor());
  if(mode==='relation'&&arrays('character').length)host.append(relationshipGraph());
  let records=arrays(mode);if(mode==='relation'&&focus!=null)records=records.filter(r=>r.from_id===focus||r.to_id===focus);
  if(mode==='event')records=[...records].sort((a,b)=>(a.source?.chapter||0)-(b.source?.chapter||0)||(a.source?.part||0)-(b.source?.part||0)||a.id-b.id);
  const list=el('div','world-list '+(mode==='character'?'world-character-list':''));if(!records.length)list.append(el('div','world-empty',EMPTY[mode]));else for(const r of records)list.append(recordCard(r));host.append(list)
 }
 async function readWorld(){
  if(!context||!root())return;const ctx=context,id=++serial,host=root();host.setAttribute('aria-busy','true');if(!world)host.replaceChildren(el('p','muted','Загружаю мир романа…'));
  try{const data=await api('world-state',{novel_id:ctx.novel_id,part_id:overview?null:ctx.part_id});if(id!==serial||context!==ctx)return;world=data;if(focus!=null&&!arrays('character').some(c=>c.id===focus))focus=null;render()}
  catch(e){if(id===serial&&context===ctx){host.replaceChildren(el('p','world-error',e.message||String(e)),button('Повторить',readWorld,'outline'))}}
  finally{if(id===serial)host.removeAttribute('aria-busy')}
 }
 window.renderStoryWorld=(novel_id,part_id)=>{
  if(!root())return Promise.resolve();
  if(!context||context.novel_id!==novel_id){world=null;mode='character';editing=null;focus=null;overview=false;notice=''}
  if(!context||context.novel_id!==novel_id||context.part_id!==part_id){context={novel_id,part_id};if(editing?.busy)editing=null;world=null;notice=''}
  return readWorld()
 };
})();
