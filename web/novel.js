'use strict';
(()=>{
 const studio=$('novelstudio'), fields={title:$('part-title'),intent:$('part-intent'),body:$('part-body'),summary:$('part-summary'),facts:$('part-facts')};
 let book=null,part=null,list=[],tab='write',dirty=false,timer=null,saving=null,prepared=null,pendingId=null,pollSeq=0,editVolume=null;
 let chapterActionBusy=false;
 let realismTimer=null,realismEpoch=0,realismCache=null,realismFlight=null;
 const realismBadge=$('realism-auto-summary');
 function invalidateRealism(){clearTimeout(realismTimer);realismEpoch++;realismCache=null;realismFlight=null;realismBadge.hidden=true;realismBadge.textContent='';}
 function reviewKey(n,id,revision){return [n,id,revision,realismEpoch].join(':')}
 function showRealismNotice(result){const warnings=(result.findings||[]).filter(f=>f.severity==='warning'||f.kind==='auto-memory-first-contact').length;realismBadge.hidden=!warnings;realismBadge.textContent=warnings?'Правдоподобие · проверить: '+warnings:'';}
 window.requestStoryRealismReview=async(n,id,revision)=>{
  if(!studio.open||part?.novel_id!==n||part?.id!==id||part?.revision!==revision||dirty)throw Error('Сначала сохрани текущий черновик.');
  clearTimeout(realismTimer);const epoch=realismEpoch,key=reviewKey(n,id,revision);
  if(realismCache?.key===key)return realismCache.result;
  if(realismFlight?.key===key)return realismFlight.promise;
  const job=(async()=>{const result=await api('realism-review',{novel_id:n,part_id:id});if(!studio.open||epoch!==realismEpoch||part?.novel_id!==n||part?.id!==id||part?.revision!==revision||result.revision!==revision||dirty)throw Error('Рукопись изменилась. Проверю сохранённую версию.');realismCache={key,result};showRealismNotice(result);window.dispatchEvent(new CustomEvent('realism-auto-result',{detail:result}));return result})();
  realismFlight={key,promise:job};try{return await job}finally{if(realismFlight?.key===key)realismFlight=null}
 };
 function scheduleRealism(){clearTimeout(realismTimer);if(!studio.open||dirty||!part||part.status!=='draft'||!fields.body.value.trim())return;const p=part,epoch=realismEpoch;if(realismCache?.key===reviewKey(p.novel_id,p.id,p.revision))return;
  realismTimer=setTimeout(()=>{if(epoch!==realismEpoch||dirty||saving||part?.id!==p.id)return;window.requestStoryRealismReview(p.novel_id,p.id,p.revision).catch(()=>{})},700);
 }
 realismBadge.onclick=()=>{setTab('realism');if(window.openStoryRealismReview)window.openStoryRealismReview()};
 const status=t=>$('studio-status').textContent=t||'';
 const setSaved=t=>$('part-save-state').textContent=t||'';
 const msg=e=>status(e.message||String(e));
 const values=()=>Object.fromEntries(Object.entries(fields).map(([k,f])=>[k,f.value]));
 const currentDraft=()=>part&&part.status==='draft';
 const sleep=ms=>new Promise(r=>setTimeout(r,ms));
 const wordCount=s=>(s.match(/[\p{L}\p{N}]+(?:[-’'][\p{L}\p{N}]+)*/gu)||[]).length;
 function storeDraft(){try{if(currentDraft())localStorage.setItem('tenka-novel-unsaved',JSON.stringify({novel_id:part.novel_id,id:part.id,revision:part.revision,fields:values()}))}catch(_){}}
 function clearDraft(){try{const p=JSON.parse(localStorage.getItem('tenka-novel-unsaved')||'null');if(p?.id===part?.id)localStorage.removeItem('tenka-novel-unsaved')}catch(_){}}
 function renderCount(){$('part-words').textContent=wordCount(fields.body.value)+' слов · '+fields.body.value.length+' символов';renderSceneIndex();if(part&&window.updateLongChapterDraftWords)window.updateLongChapterDraftWords(part.novel_id,part.id,wordCount(fields.body.value))}
 function localScenes(){
  const lines=fields.body.value.split('\n');let start=0,items=[];
  for(let i=0;i<=lines.length;i++){if(i===lines.length||/^[ \t]*(?:\*\*\*|---)[ \t]*$/.test(lines[i])){const chunk=lines.slice(start,i).join('\n').trim();if(chunk)items.push({line:start,title:chunk.split('\n')[0].slice(0,90),words:wordCount(chunk)});start=i+1}}
  return items
 }
 function renderSceneIndex(){const root=$('scene-index'),scenes=localScenes();root.replaceChildren();$('scene-index-heading').textContent='Сцены части · '+scenes.length;for(const [i,s] of scenes.entries()){const b=el('button','novel-scene','Сцена '+(i+1)+' · '+s.title+' · '+s.words+' слов');b.type='button';b.onclick=()=>{setTab('write');const prefix=fields.body.value.split('\n').slice(0,s.line).join('\n');const offset=prefix.length+(s.line?1:0);fields.body.focus();fields.body.setSelectionRange(offset,offset);fields.body.scrollTop=Math.max(0,s.line*28)};root.append(b)}}
 $('scene-separator').onclick=()=>{if(!currentDraft())return;const start=fields.body.selectionStart,end=fields.body.selectionEnd;textInsert: {const divider=fields.body.value?'\n\n***\n\n':'';if(!divider)break textInsert;fields.body.setRangeText(divider,start,end,'end');changed();fields.body.focus()}};
 function changed(){if(!currentDraft())return;invalidateRealism();dirty=true;storeDraft();setSaved('Черновик изменён');renderCount();clearTimeout(timer);timer=setTimeout(()=>save().catch(msg),800)}
 Object.values(fields).forEach(f=>f.addEventListener('input',changed));
 async function save(){
  clearTimeout(timer);
  if(saving){await saving;if(dirty)return save();return}
  if(!dirty||!currentDraft())return;
  const p=part,snapshot=values();dirty=false;setSaved('Сохраняю…');
  saving=(async()=>{try{
    const next=await api('save-novel-part',{novel_id:p.novel_id,id:p.id,revision:p.revision,...snapshot});
    if(part?.id!==p.id)return;part=next;
    if(JSON.stringify(snapshot)!==JSON.stringify(values())){dirty=true;storeDraft();setSaved('Есть изменения')}
    else{clearDraft();setSaved('Сохранено локально');scheduleRealism()}
   }catch(e){dirty=true;storeDraft();setSaved('Не сохранено');throw e}finally{saving=null}})();
  return saving
 }
 async function flush(){clearTimeout(timer);if(saving)await saving;if(dirty)await save();if(dirty)await save();if(dirty)throw Error('Черновик ещё не сохранён')}
 function renderShelf(){
  const root=$('novel-list');root.replaceChildren();
  if(!list.length)root.append(el('p','muted','Полка пока пуста'));
  for(const n of list){const b=el('button','novel-book'+(book?.novel?.id===n.id?' active':''));b.type='button';b.append(el('strong','',n.title),el('small','',n.accepted+' принятых частей'));b.onclick=()=>openBook(n.id).catch(msg);root.append(b)}
 }
 async function loadList(){list=await api('list-novels');renderShelf()}
 async function refreshBook(){if(!book)return;book=await api('novel-state',{id:book.novel.id});renderToc();renderVolumes();renderCanon();await loadList()}
 function renderToc(){
  $('novel-toc-wrap').hidden=!book;const root=$('novel-toc');root.replaceChildren();
  if(!book)return;let chapter=null,volume=null;const volumes=book.volumes||[];
  for(const p of book.parts){if(chapter!==p.chapter){chapter=p.chapter;
   if(volumes.length){const v=volumes.find(x=>x.start_chapter<=chapter&&x.end_chapter>=chapter),key=v?.id||0;if(volume!==key){volume=key;root.append(el('div','volume-label',v?'Том · '+v.title:'Без тома'))}}
   root.append(el('div','chapter-label','Глава '+chapter))}
   const b=el('button','novel-part'+(part?.id===p.id?' active':''));b.type='button';b.append(el('span','part-index',String(p.part).padStart(2,'0')),el('span','',p.title),el('span','part-dot',p.status==='accepted'?'✓':'·'));b.onclick=()=>openPart(p.id).catch(msg);root.append(b)}
 }
 const roleNames={writer:'Аямэ',chronicler:'Юкина',advisor:'Рэйна',tester:'Каори',mentor:'Хикари'};
 const stepNames={writer:'Автор',chronicler:'Канон',advisor:'Сюжет',tester:'Ошибки',mentor:'Стиль'};
 const stepStatus={queued:'Ожидает',pending:'Работает',complete:'Готово',unknown:'Не подтверждено',cancelled:'Не отправлено'};
 function stepTrack(steps){
  const strip=el('div','literary-steps literary-track');
  steps.forEach((x,i)=>{if(i){const line=el('span','literary-connector'+(x.status==='pending'?' flowing':x.status==='complete'?' completed':''));line.setAttribute('aria-hidden','true');strip.append(line)}
   const chip=el('span','literary-chip '+x.status);chip.dataset.role=x.agent;chip.append(el('i','literary-orb',''),el('b','',roleNames[x.agent]||x.agent),el('small','',stepStatus[x.status]||x.status));strip.append(chip)});
  return strip
 }
 function renderLive(steps=[]){
  const root=$('literary-live');root.replaceChildren();root.hidden=!steps.some(x=>x.agent!=='writer');
  if(root.hidden)return;root.append(el('span','eyebrow','ЛИТЕРАТУРНЫЙ СОВЕТ'));
  root.append(stepTrack(steps))
 }
 $('literary-council').onchange=()=>{$('literary-reviewer').hidden=!$('literary-council').checked||!currentDraft()};
 function renderVolumes(){
  $('novel-volumes-wrap').hidden=!book;const root=$('novel-volumes-list');root.replaceChildren();if(!book)return;
  for(const v of book.volumes||[]){const row=el('div','volume-card');row.append(el('strong','',v.title),el('small','','Главы '+v.start_chapter+'–'+v.end_chapter));const e=el('button','quiet','Изменить');e.onclick=()=>editVolumeForm(v);const d=el('button','quiet','Убрать');d.onclick=async()=>{if(!confirm('Убрать только группировку тома? Все главы останутся.'))return;try{await flush();book=await api('delete-volume',{novel_id:book.novel.id,id:v.id});renderVolumes();renderToc();status('Группировка убрана; главы сохранены')}catch(e){msg(e)}};row.append(e,d);root.append(row)}
  if(!book.volumes?.length)root.append(el('p','muted','Тома пока не заданы. Главы остаются доступны.'))
 }
 function editVolumeForm(v=null){editVolume=v?.id||null;$('volume-title').value=v?.title||'';$('volume-start').value=v?.start_chapter||((book.volumes||[]).at(-1)?.end_chapter||0)+1;$('volume-end').value=v?.end_chapter||Number($('volume-start').value)+19;$('novel-volume-form').hidden=false;$('volume-title').focus()}
 $('novel-volume-new').onclick=()=>editVolumeForm();$('volume-cancel').onclick=()=>$('novel-volume-form').hidden=true;
 $('novel-volume-form').onsubmit=async e=>{e.preventDefault();try{await flush();book=await api('save-volume',{novel_id:book.novel.id,title:$('volume-title').value,start_chapter:Number($('volume-start').value),end_chapter:Number($('volume-end').value),id:editVolume});$('novel-volume-form').hidden=true;renderVolumes();renderToc();status('Том сохранён')}catch(e){msg(e)}};
 function renderCanon(){
  const root=$('novel-canon');root.replaceChildren();if(!book)return;
  root.append(el('h3','','Подтверждённый канон · '+book.canon.length));
  if(!book.canon.length)root.append(el('p','muted','Канон пока пуст. Начальные факты можно задать в замысле.'));
  for(const x of book.canon){const box=el('div','canon-entry');box.append(el('strong','',x.key+': '+x.value),el('small','',x.source));root.append(box)}
  const lessons=$('literary-lessons');lessons.replaceChildren(el('h3','','Подтверждённый литературный опыт'));
  if(!book.literary_lessons?.length)lessons.append(el('p','muted','Оцени конкретный результат Аямэ или совета, чтобы здесь появился урок этого романа.'));
  for(const x of book.literary_lessons||[]){const d=el('div','canon-entry');d.append(el('strong','',x.outcome==='helped'?'Помогло':'Не помогло'),el('p','',x.text));const b=el('button','quiet','Отозвать урок');b.onclick=async()=>{if(!confirm('Отозвать этот урок из будущих сцен?'))return;try{await flush();book=await api('delete-literary-lesson',{id:x.id});renderCanon();if(part)renderPart(await api('novel-part',{novel_id:part.novel_id,id:part.id}));status('Урок отозван')}catch(e){msg(e)}};d.append(b);lessons.append(d)}
  if(book.changes.length){const d=el('details','canon-changes');d.append(el('summary','','История изменений канона'));for(const x of book.changes)d.append(el('p','',x.key+': '+x.before+' → '+x.after+' · '+x.source));root.append(d)}
 }
 function setTab(t){tab=t;$('novel-footer-actions').hidden=t!=='write'||!book;document.querySelector(".novelworkspace").scrollTop=0;for(const id of ['write','read','memory','world','life','realism']){$('novel-'+id).hidden=id!==t;$('novel-'+id+'-tab').classList.toggle('active',id===t)}if(t==='read')renderReader();if(t==='memory'&&book&&part&&window.renderAutoMemory)window.renderAutoMemory(book.novel.id,part.id,fields.intent.value,part.status,book.parts.at(-1)?.id===part.id);if(t==='write'&&book&&part&&window.renderLongChapter)window.renderLongChapter(book.novel.id,part.id,part.status,part.revision,book.parts.at(-1)?.id===part.id,fields.intent.value);if(t==='world'&&book&&part&&window.renderStoryWorld)window.renderStoryWorld(book.novel.id,part.id);if(t==='life'&&book&&part&&window.renderStoryLife)window.renderStoryLife(book.novel.id,part.id);if(t==='realism'&&book&&part&&window.renderStoryRealism)window.renderStoryRealism(book.novel.id,part.id,part.status,part.revision)}
 function renderReader(){const root=$('reader-page');root.replaceChildren();if(!part)return;root.append(el('div','eyebrow','ГЛАВА '+part.chapter+' · ЧАСТЬ '+part.part),el('h2','',part.title));const text=part.status==='draft'?fields.body.value:part.body;if(!text)root.append(el('p','muted','Часть пока пуста.'));else for(const paragraph of text.split(/\n\s*\n/))root.append(el('p','',paragraph))}
 function renderPart(p){
  const changedPart=part?.id!==p.id;if(changedPart||part?.revision!==p.revision||part?.status!==p.status)invalidateRealism();part=p;dirty=false;if(changedPart){$('scene-tools').open=false;$('chapter-plan-tools').open=false;$('chapter-plan-result').replaceChildren();$('candidate-list').replaceChildren();$('scene-analysis').replaceChildren();$("part-facts-settings").open=false;document.querySelector(".novelworkspace").scrollTop=0;}for(const [k,f] of Object.entries(fields)){f.value=p[k]||'';f.readOnly=p.status!=='draft'}
  if(p.status==='draft'){try{const buf=JSON.parse(localStorage.getItem('tenka-novel-unsaved')||'null');if(buf?.novel_id===p.novel_id&&buf.id===p.id&&buf.revision===p.revision&&JSON.stringify(buf.fields)!==JSON.stringify(values())){for(const k of Object.keys(fields))if(typeof buf.fields[k]==='string')fields[k].value=buf.fields[k];dirty=true;setSaved('Восстановлен несохранённый черновик')}}catch(_){}}
  $('novel-kicker').textContent='ГЛАВА '+p.chapter+' / ЧАСТЬ '+p.part;
  $('part-state').textContent=p.status==='accepted'?'Принято':'Черновик';
  $('part-state').classList.toggle('accepted',p.status==='accepted');
  $('allowcanon').checked=false;$('allowcanon-wrap').hidden=p.status==='accepted';
  $('accepted-actions').hidden=p.status!=='accepted';$('candidate-tools').hidden=p.status==='accepted';$('scene-separator').hidden=p.status==='accepted';$('draft-actions').hidden=p.status==='accepted';$('literary-toggle').hidden=p.status==='accepted';$('literary-reviewer').hidden=p.status==='accepted'||!$('literary-council').checked;
  const latest=book.parts.at(-1)?.id===p.id;
  $('novel-next-part').textContent='Следующая часть';$('novel-next-part').classList.remove('gold');$('novel-next-part').classList.add('outline');$('novel-next-chapter').textContent='Новая глава →';
  for(const id of ['novel-next-part','novel-next-chapter','novel-reopen'])$(id).hidden=!latest;
  for(const id of ['novel-save','novel-review','novel-rewrite','novel-generate','novel-accept'])$(id).hidden=p.status==='accepted';
  if(!dirty)setSaved(p.status==='accepted'?'Зафиксировано':'Сохранено локально');
  renderCount();renderToc();renderResults();renderLive((p.generations||[]).find(x=>x.status==='pending')?.steps||[]);if(tab==='read')renderReader();if(tab==='world'&&window.renderStoryWorld)window.renderStoryWorld(book.novel.id,p.id);if(tab==='life'&&window.renderStoryLife)window.renderStoryLife(book.novel.id,p.id);if(tab==='realism'&&window.renderStoryRealism)window.renderStoryRealism(book.novel.id,p.id,p.status,p.revision);if(window.renderLongChapter)window.renderLongChapter(book.novel.id,p.id,p.status,p.revision,latest,fields.intent.value);if(window.renderAutoMemory)window.renderAutoMemory(book.novel.id,p.id,fields.intent.value,p.status,latest);scheduleRealism()
 }
 async function openPart(id){await flush();const p=await api('novel-part',{novel_id:book.novel.id,id});renderPart(p);status('');if(p.generations.some(x=>x.status==='pending'))monitor(p.generations.find(x=>x.status==='pending').id).catch(msg)}
 async function openBook(id){await flush();invalidateRealism();book=await api('novel-state',{id});part=null;$('novel-empty').hidden=true;$('novel-editor').hidden=false;$('novel-name').textContent=book.novel.title;$('novel-export').disabled=false;$('novel-create').hidden=true;renderShelf();renderVolumes();renderCanon();renderToc();setTab('write');try{localStorage.setItem('tenka-novel-last',String(id))}catch(_){}if(book.parts.length)await openPart(book.parts.at(-1).id)}
 async function openStudio(){
  if(!studio.open)studio.showModal();
  status('');await loadList();
  if(!book&&list.length){let id;try{id=Number(localStorage.getItem('tenka-novel-last'))}catch(_){}await openBook(list.find(x=>x.id===id)?.id||list[0].id)}
  if(!list.length){$('novel-empty').hidden=false;$('novel-editor').hidden=true;$('novel-export').disabled=true;$('novel-footer-actions').hidden=true}
  else if(book&&part){await flush();await refreshBook();renderPart(await api('novel-part',{novel_id:book.novel.id,id:part.id}));}
 }
 window.openNovelStudio=()=>openStudio().catch(msg);
 $('novel-cloud').onclick=()=>$("settingsdialog").showModal();
 $('open-novel-chat').onclick=window.openNovelStudio;
 function showCreate(){$('novel-create').hidden=false;$('novel-premise').focus()}
 $('novel-new').onclick=$('novel-first').onclick=showCreate;$('novel-new-cancel').onclick=()=>$('novel-create').hidden=true;
 $('novel-create').onsubmit=async e=>{e.preventDefault();try{await flush();const result=await api('create-novel',{title:$('novel-title').value,premise:$('novel-premise').value});$('novel-title').value='';$('novel-premise').value='';await loadList();await openBook(result.novel.id)}catch(e){msg(e)}};
 $('novel-library-toggle').onclick=()=>{const hide=studio.classList.toggle('focusmode');$('novel-library-toggle').setAttribute('aria-pressed',String(hide));$('novel-library-toggle').textContent=hide?'Показать полку':'Полка'};
 async function closeStudio(){try{await flush();invalidateRealism();studio.close()}catch(e){msg(e)}}
 $('novel-close').onclick=closeStudio;studio.addEventListener('cancel',e=>{e.preventDefault();closeStudio()});
 $('novel-write-tab').onclick=()=>setTab('write');$('novel-read-tab').onclick=()=>setTab('read');$('novel-memory-tab').onclick=async()=>{try{await flush();setTab('memory');renderCanon()}catch(e){msg(e)}};$('novel-world-tab').onclick=async()=>{try{await flush();setTab('world')}catch(e){msg(e)}};$('novel-life-tab').onclick=async()=>{try{await flush();setTab('life')}catch(e){msg(e)}};$('novel-realism-tab').onclick=async()=>{try{await flush();setTab('realism')}catch(e){msg(e)}};
 window.addEventListener('story-world-updated',()=>{invalidateRealism();refreshBook().then(scheduleRealism).catch(msg)});
 function renderCandidateQueue(r){
  const root=$('candidate-list');root.replaceChildren();root.append(el('p','muted',r.note||'Кандидаты из текста, не канон.'));
  if(!r.candidates?.length){root.append(el('p','muted','Подходящие фрагменты не найдены. Можно добавить факты вручную.'));return}
  for(const x of r.candidates){const card=el('div','candidate-card');card.append(el('strong','',x.label),el('p','',x.excerpt),el('small','',({pending:'Кандидат',transferred:'В черновике канона',dismissed:'Отклонено',stale:'Источник изменён'})[x.status]||x.status));
   if(x.status==='pending'&&x.source_current){const apply=el('button','outline','В черновик канона');apply.onclick=async()=>{if(!confirm('Перенести цитату из рукописи в факты текущего черновика? Она станет каноном только после принятия части.'))return;try{await flush();const result=await api('story-candidate-apply',{novel_id:book.novel.id,part_id:part.id,id:x.id,revision:part.revision});renderPart(result.part);renderCandidateQueue(result);await refreshBook();status('Цитата добавлена в черновик фактов')}catch(e){msg(e)}};const no=el('button','quiet','Отклонить');no.onclick=async()=>{try{await flush();renderCandidateQueue(await api('story-candidate-dismiss',{novel_id:book.novel.id,part_id:part.id,id:x.id}))}catch(e){msg(e)}};card.append(apply,no)}root.append(card)}
 }
 $('extract-candidates').onclick=async()=>{try{await flush();renderCandidateQueue(await api('story-extract',{novel_id:book.novel.id,part_id:part.id}))}catch(e){msg(e)}};
 $('part-facts-settings').addEventListener('toggle',async()=>{if(!$('part-facts-settings').open||!currentDraft())return;try{const id=part.id;await flush();const r=await api('story-candidates',{novel_id:book.novel.id,part_id:id});if(part.id===id)renderCandidateQueue(r)}catch(e){msg(e)}});
 $('chapter-plan-button').onclick=async()=>{try{await flush();const r=await api('chapter-plan',{novel_id:book.novel.id,question:fields.intent.value});const root=$('chapter-plan-result');root.replaceChildren(el('h3','','Глава '+r.chapter+' · '+r.title),el('p','muted',r.note));for(const b of r.beats||[]){const card=el('div','canon-entry');card.append(el('strong','',b.title),el('p','',b.detail));root.append(card)}if((r.sources||[]).length){const d=el('details','scene-check-details');d.append(el('summary','','Источники плана'));for(const x of r.sources)d.append(el('p','',x.title+' · '+(x.excerpt||'')));root.append(d)}
  const use=el('button','gold','Внести план в черновик');use.onclick=async()=>{try{await flush();await refreshBook();if(book.novel.revision!==r.novel_revision)throw Error('Роман изменился. Обнови план.');if(part.status==='accepted'){if(book.parts.at(-1)?.id!==part.id)throw Error('Открой последнюю часть');const created=await api('new-novel-part',{novel_id:book.novel.id,next_chapter:true});await refreshBook();renderPart(created)}if(part.chapter!==r.chapter)throw Error('Сначала завершите текущую главу, план относится к следующей.');fields.intent.value=r.intent.slice(0,4000);if(!fields.title.value.trim()||fields.title.value==='Новая часть'||fields.title.value==='Начало истории')fields.title.value=r.title.slice(0,150);changed();await flush();status('План внесён в задание черновика, канон не изменён')}catch(e){msg(e)}};root.append(use)}catch(e){msg(e)}};

 function renderScenePlan(r){const root=$('scene-analysis');root.replaceChildren();root.append(el('h3','',r.label),el('p','muted',r.reason));const list=el('ol','scene-list');for(const b of r.beats||[])list.append(el('li','',b));root.append(list);const extra=el('details','scene-check-details');extra.append(el('summary','','Контроль качества'));for(const x of r.checks||[])extra.append(el('p','',x));root.append(extra);}
 $('scene-plan-button').onclick=async()=>{try{await flush();renderScenePlan(await api('scene-plan',{novel_id:book.novel.id,part_id:part.id,question:fields.intent.value,approach:$('scene-approach').value}))}catch(e){msg(e)}};
 $('scene-check-button').onclick=async()=>{try{await flush();const r=await api('scene-check',{novel_id:book.novel.id,part_id:part.id,text:fields.body.value});const root=$('scene-analysis');root.replaceChildren();const metrics=el('div','scene-metrics');for(const [k,l] of [['words','Слов'],['sentences','Предложений'],['paragraphs','Абзацев'],['dialogue_share','Доля диалога'],['avg_sentence_words','Слов в предложении']])if(r.metrics[k]!==undefined){const tile=el('div','scene-metric');tile.append(el('b','',(k==='dialogue_share'?Math.round(r.metrics[k]*100)+'%':String(r.metrics[k]))),el('small','',l));metrics.append(tile)}root.append(metrics,el('p','muted',r.note));if(!r.findings.length)root.append(el('p','muted','Локальные проверки не выявили совпадений; это не гарантия отсутствия ошибок.'));for(const x of r.findings){const card=el('div','scene-finding');card.append(el('strong','',x.reason));if(x.excerpt)card.append(el('p','',x.excerpt));if(x.source)card.append(el('small','',(x.source.label||('Источник: '+(x.source.part_id||'начальный канон')))+(x.source.expected!==undefined?' · было: '+x.source.expected+' · предложено: '+x.source.proposed:'')));root.append(card)}}catch(e){msg(e)}};

 $('reader-size').onchange=()=>{$('reader-page').dataset.size=$('reader-size').value};$('reader-theme').onchange=()=>{$('reader-page').dataset.theme=$('reader-theme').value};
 $('novel-settings').onclick=async()=>{try{await flush();await refreshBook();const n=book.novel;$('settings-novel-title').value=n.title;$('settings-novel-premise').value=n.premise;$('settings-novel-canon').value=n.base_canon;$('settings-novel-canon').readOnly=book.parts.some(x=>x.status==='accepted');$('novel-settings-status').textContent='';$('novel-settings-dialog').showModal()}catch(e){msg(e)}};
 $('save-novel-settings').onclick=async()=>{try{book=await api('save-novel',{id:book.novel.id,revision:book.novel.revision,title:$('settings-novel-title').value,premise:$('settings-novel-premise').value,base_canon:$('settings-novel-canon').value});$('novel-name').textContent=book.novel.title;$('novel-settings-dialog').close();await refreshBook();invalidateRealism();scheduleRealism()}catch(e){$('novel-settings-status').textContent=e.message}};
 $('novel-save').onclick=()=>flush().then(refreshBook).catch(msg);
 window.storyLongChapterAction=async(action,args)=>{
  const n=book?.novel.id,i=part?.id;if(!n||!i||args.novel_id!==n||args.part_id!==i)throw Error('Открой актуальную часть романа.');
  await flush();if(book?.novel.id!==n||part?.id!==i)throw Error('Выбранная часть изменилась.');
  const payload={...args};if(['long-chapter-next','long-chapter-stop','long-chapter-refresh'].includes(action))payload.revision=part.revision;
  const r=await api(action,payload);if(book?.novel.id!==n||part?.id!==i)return r;invalidateRealism();await refreshBook();if(book?.novel.id!==n||part?.id!==i)return r;
  const fresh=await api('novel-part',{novel_id:n,id:r.part?.id||i});if(book?.novel.id===n&&part?.id===i)renderPart(fresh);return r
 };
 async function nextPart(next_chapter){if(chapterActionBusy)return;chapterActionBusy=true;const next=$('novel-next-part'),chapter=$('novel-next-chapter');next.disabled=chapter.disabled=true;try{
  await flush();const n=book.novel.id,i=part.id;if(part.status==='accepted'){
   const plan=await api('long-chapter-state',{novel_id:n,part_id:i});if(book?.novel.id!==n||part?.id!==i)throw Error('Выбранная часть изменилась.');
   if(plan.plan&&plan.next_scene&&plan.plan.status==='active'){
    if(next_chapter)throw Error('Сначала завершите запланированные сцены или остановите план.');
    const result=await window.storyLongChapterAction('long-chapter-next',{novel_id:n,part_id:i,revision:part.revision});if(book?.novel.id===n&&result.part?.id===part?.id&&part.status==='draft'){setTab('write');await prepare('continue')}return
   }
   if(plan.plan?.status==='complete'){if(!next_chapter)throw Error('Запланированная глава завершена. Продолжи новую главу.');if(plan.progress.accepted_words<plan.plan.target_words&&!confirm('Все сцены приняты, но слов меньше ориентира: '+plan.progress.accepted_words+' / '+plan.plan.target_words+'. Можно дописать последнюю часть. Начать новую главу?'))return;const result=await window.storyLongChapterAction('long-chapter-create',{novel_id:n,part_id:i,target_words:plan.plan.target_words,scene_count:plan.plan.scene_count,intent:''});if(book?.novel.id===n&&result.part?.id===part?.id&&part.status==='draft'){setTab('write');await prepare('continue')}return}
  }
  const p=await api('new-novel-part',{novel_id:n,next_chapter});if(book?.novel.id!==n||part?.id!==i)return;await refreshBook();renderPart(p);setTab('write')
 }catch(e){msg(e)}finally{chapterActionBusy=false;next.disabled=chapter.disabled=false}}
 $('novel-next-part').onclick=()=>nextPart(false);$('novel-next-chapter').onclick=()=>nextPart(true);
 $('novel-reopen').onclick=async()=>{if(!confirm('Вернуть последнюю часть в черновик? Её факты перестанут считаться принятым каноном до нового подтверждения.'))return;try{book=await api('reopen-novel-part',{novel_id:book.novel.id,id:part.id,revision:part.revision});await openPart(part.id);await refreshBook()}catch(e){msg(e)}};
 $('novel-accept').onclick=async()=>{try{
  if(!fields.body.value.trim())throw Error('Сначала напиши текст');
  if(!fields.summary.value.trim()){
   const text=fields.body.value.trim(),excerpt=text.length<=780?text:text.slice(0,390)+' … '+text.slice(-390);
   if(!confirm('Краткое содержание пусто. Сохранить выписку из текста как память части?')){$('part-facts-settings').open=true;fields.summary.focus();return}
   fields.summary.value='Выдержка из части: '+excerpt;changed()
  }
  await flush();book=await api('accept-novel-part',{novel_id:book.novel.id,id:part.id,revision:part.revision,allow_changes:$('allowcanon').checked});
  await openPart(part.id);await refreshBook();$('part-facts-settings').open=false;document.querySelector('.novelworkspace').scrollTop=0;status('Часть принята. Память и канон обновлены.')
 }catch(e){$('part-facts-settings').open=true;msg(e)}};
 $('novel-find-memory').onclick=async()=>{try{await flush();const r=await api('novel-context',{novel_id:book.novel.id,id:part.id,question:fields.intent.value});const root=$('novel-memory-results');root.replaceChildren();root.append(el('p','muted','Подобрано частей: '+r.memory.length+' из '+r.accepted_before+' · фактов: '+r.canon.length+' из '+r.canon_total));if(r.focus_terms?.length)root.append(el('p','muted','Автоматический фокус памяти: '+r.focus_terms.join(', ')));for(const x of r.memory){const b=el('div','canon-entry');b.append(el('strong','','Глава '+x.chapter+', часть '+x.part+' · '+x.title),el('p','',x.summary));root.append(b)}if(r.episodes?.length){root.append(el('h3','','Совпадения в рукописи · '+r.episodes.length+' из '+r.episode_matches));for(const x of r.episodes){const b=el('div','canon-entry');b.append(el('strong','','Глава '+x.chapter+', часть '+x.part+' · '+x.title),el('p','',x.excerpt));root.append(b)}}}catch(e){msg(e)}};
 async function prepare(mode,reviewId=null,forceSingle=false,questionOverride=null){try{
  if(pendingId)throw Error('Дождись завершения текущей генерации');await flush();prepared=null;$('novel-confirm').disabled=true;$('novel-preview-text').textContent='';$('novel-preview-status').textContent='';$('novel-preview-dialog').showModal();
  const p=await api('novel-preview',{novel_id:book.novel.id,id:part.id,mode,question:questionOverride??fields.intent.value,approach:$('scene-approach').value,council:!forceSingle&&$('literary-council').checked,reviewer:forceSingle?'auto':$('literary-reviewer').value,review_id:reviewId});prepared=p;$('novel-preview-model').textContent=p.model+' · вызовов: '+p.call_count;
  const k=p.context;$('novel-preview-note').textContent='Канон: '+k.canon_selected+'/'+k.canon_total+' · память: '+k.memory_selected+'/'+k.accepted_before+' · уроков: '+k.lessons_selected+' · отрывков: '+k.episodes_selected+'/'+k.episode_matches+' · подход: '+p.scene_plan.label+' · мир: '+Object.values(k.world_selected||{}).reduce((a,b)=>a+b,0)+' · состояния/нити: '+Object.values(k.life_selected||{}).reduce((a,b)=>a+b,0)+' · опоры: '+(k.realism_selected||0)+' · авто-память: '+(k.auto_memory_selected||0)+(k.long_chapter_scene?' · сцена: '+(typeof k.long_chapter_scene==='string'?k.long_chapter_scene:k.long_chapter_scene.title||'по плану'):'')+(k.draft_truncated?' · показан фрагмент рукописи, не весь текст':'');
  const all=[{name:'Аямэ — автор',messages:p.messages},...(p.review_calls||[]).map(x=>({name:x.name+' — '+x.role,messages:x.messages}))];
  $('novel-preview-text').textContent=all.map(x=>x.name+'\n'+x.messages.map(m=>m.role.toUpperCase()+':\n'+m.content).join('\n\n')).join('\n\n──────────\n\n');
  $('literary-cost-note').textContent=p.call_count===1?'Один запрос. Только показанный контекст. Автоповтора нет.':'До '+p.call_count+' последовательных запросов. Проверяющие получат только показанные выдержки и до 4500 символов фактического результата Аямэ. Тариф зависит от выбранной модели; без автоповтора.';
  $('novel-confirm').disabled=false
 }catch(e){if($('novel-preview-dialog').open)$('novel-preview-status').textContent=e.message;else msg(e)}}
 window.prepareRealismReview=(novel_id,part_id)=>{if(book?.novel.id!==novel_id||part?.id!==part_id||!currentDraft())throw Error('Открой черновик выбранной части.');setTab('write');return prepare('review',null,true,'Проверка правдоподобия')};
 $('novel-generate').onclick=()=>prepare('continue');$('novel-review').onclick=()=>prepare('review');$('novel-rewrite').onclick=()=>prepare('rewrite');
 $('novel-confirm').onclick=async()=>{if(!prepared||pendingId)return;const id=prepared.id;prepared=null;$('novel-confirm').disabled=true;$('novel-preview-dialog').close();pendingId=id;status('Аямэ пишет…');try{await api('novel-send',{id});window.dispatchEvent(new Event('atlas-update'));await monitor(id)}catch(e){pendingId=null;msg(e);try{const r=await api('novel-generation',{id});if(r.status==='pending')await monitor(id)}catch(_){} }};
 async function monitor(id){
  const seq=++pollSeq;pendingId=id;status('Аямэ работает над частью…');
  try{let r;for(let i=0;i<200;i++){r=await api('novel-generation',{id});if(seq!==pollSeq)return;if(r.status!=='pending')break;if(part?.id===r.part_id&&book?.novel.id===r.novel_id)renderLive(r.steps||[]);const stage=(r.steps||[]).find(x=>x.status==='pending');status(stage?(roleNames[stage.agent]||stage.agent)+' · '+(stepNames[stage.agent]||'Проверка')+' работает…':'Совет готовит следующий этап…');window.dispatchEvent(new Event('atlas-update'));await sleep(600)}
   if(r.status==='pending'){status('Работа продолжается. При повторном открытии части результат будет проверен.');return}
   if(part?.id===r.part_id&&book?.novel.id===r.novel_id){await flush();const fresh=await api('novel-part',{novel_id:r.novel_id,id:r.part_id});renderPart(fresh)}
   status(r.error||(r.status==='complete'?'Результат и доклады сохранены отдельно; рукопись не изменена.':'Результат не подтверждён'));
  }catch(e){msg(e)}finally{if(seq===pollSeq)pendingId=null;window.dispatchEvent(new Event('atlas-update'))}
 }
 function renderResults(){
  const root=$('result-list');root.replaceChildren();const records=part?.generations||[];$('novel-result').hidden=!records.length;
  for(const g of records){const box=el('details','generation-card');if(g===records[0])box.open=true;
   const mode={continue:'Продолжение',rewrite:'Редакция',review:'Разбор'}[g.mode]||g.mode;
   box.append(el('summary','',mode+' · '+({complete:'готово',pending:'в работе',unknown:'не подтверждено'}[g.status]||g.status)+(g.applied?' · внесено':'')));
   if(g.answer){box.append(el('div','generation-text',g.answer));const actions=el('div','writer-actions');const copy=el('button','quiet','Копировать');copy.onclick=async()=>{try{await navigator.clipboard.writeText(g.answer);status('Скопировано')}catch(e){msg(e)}};actions.append(copy);
    if(currentDraft()&&g.mode!=='review'&&!g.applied){const b=el('button','gold',g.mode==='continue'?'Добавить к рукописи':'Заменить черновик');b.onclick=async()=>{if(g.mode==='rewrite'&&!confirm('Заменить текущий черновик этой редакцией?'))return;try{await flush();const next=await api('apply-novel-generation',{id:g.id,revision:part.revision});renderPart(next);await refreshBook();document.querySelector(".novelworkspace").scrollTop=0;status('Рукопись обновлена')}catch(e){msg(e)}};actions.append(b)}box.append(actions);
   }if(g.error)box.append(el('p','muted',g.error));
   if(g.mode==='review'&&g.status==='complete'){
     const evidence=Array.isArray(g.review_evidence)?g.review_evidence:[],d=el('details','literary-feedback realism-proof');d.append(el('summary','','Источники разбора · '+evidence.filter(e=>e.verified).length+'/'+evidence.length));
     d.append(el('p','muted','Совпадение цитаты с переданным источником подтверждает только цитирование, а не истинность вывода.'));
     if(!evidence.length)d.append(el('p','muted','Нет проверяемых цитат; это мнение модели.'));
     for(const e of evidence){const row=el('div','scene-finding');row.append(el('strong','',e.verified?'✓ Цитата совпала':'Не подтверждено'),el('p','',e.quote||''),el('small','',e.source_label||e.source_id||'Источник не найден'));d.append(row)}box.append(d)
   }
   if((g.steps||[]).some(x=>x.agent!=='writer')){
     const court=el('div','literary-board');court.append(el('h4','','Литературный совет'));
     court.append(stepTrack(g.steps));
     for(const x of g.steps.filter(x=>x.agent!=='writer')){const d=el('details','literary-report');d.append(el('summary','',(roleNames[x.agent]||x.agent)+' · '+(stepNames[x.agent]||'Доклад')+' · '+(stepStatus[x.status]||x.status)));if(x.report)d.append(el('div','generation-text',x.report));else if(x.error)d.append(el('p','muted',x.error));court.append(d)}
     if(currentDraft()&&(g.mode==='review'||g.applied)&&g.steps.some(x=>x.agent!=='writer'&&x.status==='complete')){const b=el('button','outline','Доработать по докладам');b.onclick=()=>prepare('rewrite',g.id,true);court.append(b)}
     const proof=el('div','review-evidence');const show=el('button','outline','Общий редакторский доклад и источники');
     show.onclick=async()=>{try{const summary=await api('editor-summary',{id:g.id});proof.replaceChildren(el('h4','','Доклады: '+summary.completed+'/'+summary.total+' · проверенные цитаты: '+summary.verified_quotes+'/'+summary.citations),el('p','muted',summary.note));
       for(const reviewer of summary.reviewers){const row=el('details','literary-report');row.open=true;row.append(el('summary','',(roleNames[reviewer.agent]||reviewer.agent)+' · '+(stepStatus[reviewer.status]||reviewer.status)));
        if(reviewer.report)row.append(el('p','generation-text',reviewer.report));for(const e of reviewer.evidence||[]){const citation=el('div','scene-finding');citation.append(el('strong','',e.verified?'✓ Цитата совпала':'Не подтверждено'),el('p','',e.quote),el('small','',e.source_label));row.append(citation)}if(!reviewer.evidence?.length)row.append(el('p','muted','Нет проверяемых цитат; это мнение модели.'));proof.append(row)}
     }catch(e){msg(e)}};court.append(show,proof);
     box.append(court)
   }
   if(g.status==='complete'&&g.mode!=='review'){
     const diff=el('details','literary-feedback');diff.append(el('summary','','Сравнение версий'));
     const results=el('div','scene-diff');
     async function compare(against){try{await flush();const r=await api('generation-comparison',{id:g.id,against});results.replaceChildren(el('h4','',r.before_label+' → '+r.after_label),el('p','muted',r.diff.note));const m=r.diff.metrics;results.append(el('p','', 'Слова: '+m.before_words+' → '+m.after_words+' · добавлено '+m.added_words+' · убрано '+m.removed_words));for(const op of r.diff.operations||[]){if(op.type==='equal')continue;const row=el('div','scene-diff-row');row.append(el('div','diff-before',String(op.before||'')),el('div','diff-after',String(op.after||'')));results.append(row)}if(!r.changed)results.append(el('p','muted','Изменений нет.'));if(r.diff.truncated)results.append(el('p','muted','Показана ограниченная часть различий.'))}catch(e){msg(e)}}
     const b=el('button','outline','Исходный → предложенный');b.onclick=()=>compare('candidate');diff.append(b);
     if(g.applied){const b2=el('button','quiet','Предложенный → мои правки');b2.onclick=()=>compare('current');diff.append(b2);const text=el('textarea');text.rows=2;text.maxLength=600;text.placeholder='Что удалось улучшить твоей правкой?';text.setAttribute('aria-label','Урок из правки');const add=el('button','outline','Сохранить урок из правки');add.onclick=async()=>{try{await flush();book=await api('save-edit-lesson',{id:g.id,text:text.value});renderCanon();renderPart(await api('novel-part',{novel_id:part.novel_id,id:part.id}));status('Подтверждённая правка сохранена как урок романа')}catch(e){msg(e)}};diff.append(text,add)}
     diff.append(results);box.append(diff)
   }
   if(g.status==='complete'){
     const lesson=el('details','literary-feedback');lesson.append(el('summary','',g.lesson?'Урок из результата ✓':'Оценить и сохранить урок'));
     const select=el('select');select.setAttribute('aria-label','Оценка результата');select.append(new Option('Помогло','helped'),new Option('Не помогло','failed'));select.value=g.lesson?.outcome||'helped';
     const note=el('textarea');note.rows=2;note.maxLength=1000;note.placeholder='Какой приём сохранить для этого романа?';note.setAttribute('aria-label','Литературный урок');note.value=g.lesson?.text||'';
     const b=el('button','outline','Сохранить урок');b.onclick=async()=>{try{await flush();if(!g.applied&&g.mode!=='review'&&!confirm('Урок изменит контекст романа. Сохранённый кандидат останется доступен, но автоматическое внесение потребует свежей генерации. Продолжить?'))return;book=await api('save-literary-lesson',{id:g.id,outcome:select.value,text:note.value});renderCanon();renderPart(await api('novel-part',{novel_id:part.novel_id,id:part.id}));status('Урок сохранён только в памяти этого романа')}catch(e){msg(e)}};lesson.append(select,note,b);box.append(lesson)
   }
   root.append(box)}
 }
 $('novel-export').onclick=async()=>{try{await flush();const out=await api('export-novel',{id:book.novel.id});const url=URL.createObjectURL(new Blob([out.text],{type:'text/markdown;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=(out.title.replace(/[<>:"/\\|?*\x00-\x1f]/g,'_').slice(0,100)||'Роман')+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);status('Экспорт принятых частей готов')}catch(e){msg(e)}};
})();
