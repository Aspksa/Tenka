'use strict';
(()=>{
 const studio=$('novelstudio'), fields={title:$('part-title'),intent:$('part-intent'),body:$('part-body'),summary:$('part-summary'),facts:$('part-facts')};
 let book=null,part=null,list=[],tab='write',dirty=false,timer=null,saving=null,prepared=null,pendingId=null,pollSeq=0;
 const status=t=>$('studio-status').textContent=t||'';
 const setSaved=t=>$('part-save-state').textContent=t||'';
 const msg=e=>status(e.message||String(e));
 const values=()=>Object.fromEntries(Object.entries(fields).map(([k,f])=>[k,f.value]));
 const currentDraft=()=>part&&part.status==='draft';
 const sleep=ms=>new Promise(r=>setTimeout(r,ms));
 const wordCount=s=>(s.match(/[\p{L}\p{N}]+(?:[-’'][\p{L}\p{N}]+)*/gu)||[]).length;
 function storeDraft(){try{if(currentDraft())localStorage.setItem('tenka-novel-unsaved',JSON.stringify({novel_id:part.novel_id,id:part.id,revision:part.revision,fields:values()}))}catch(_){}}
 function clearDraft(){try{const p=JSON.parse(localStorage.getItem('tenka-novel-unsaved')||'null');if(p?.id===part?.id)localStorage.removeItem('tenka-novel-unsaved')}catch(_){}}
 function renderCount(){$('part-words').textContent=wordCount(fields.body.value)+' слов · '+fields.body.value.length+' символов'}
 function changed(){if(!currentDraft())return;dirty=true;storeDraft();setSaved('Черновик изменён');renderCount();clearTimeout(timer);timer=setTimeout(()=>save().catch(msg),800)}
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
    else{clearDraft();setSaved('Сохранено локально')}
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
 async function refreshBook(){if(!book)return;book=await api('novel-state',{id:book.novel.id});renderToc();renderCanon();await loadList()}
 function renderToc(){
  $('novel-toc-wrap').hidden=!book;const root=$('novel-toc');root.replaceChildren();
  if(!book)return;let chapter=null;
  for(const p of book.parts){if(chapter!==p.chapter){chapter=p.chapter;root.append(el('div','chapter-label','Глава '+chapter))}
   const b=el('button','novel-part'+(part?.id===p.id?' active':''));b.type='button';b.append(el('span','part-index',String(p.part).padStart(2,'0')),el('span','',p.title),el('span','part-dot',p.status==='accepted'?'✓':'·'));b.onclick=()=>openPart(p.id).catch(msg);root.append(b)}
 }
 function renderCanon(){
  const root=$('novel-canon');root.replaceChildren();if(!book)return;
  root.append(el('h3','','Подтверждённый канон · '+book.canon.length));
  if(!book.canon.length)root.append(el('p','muted','Канон пока пуст. Начальные факты можно задать в замысле.'));
  for(const x of book.canon){const box=el('div','canon-entry');box.append(el('strong','',x.key+': '+x.value),el('small','',x.source));root.append(box)}
  if(book.changes.length){const d=el('details','canon-changes');d.append(el('summary','','История изменений канона'));for(const x of book.changes)d.append(el('p','',x.key+': '+x.before+' → '+x.after+' · '+x.source));root.append(d)}
 }
 function setTab(t){tab=t;$('novel-footer-actions').hidden=t!=='write'||!book;document.querySelector(".novelworkspace").scrollTop=0;for(const id of ['write','read','memory']){$('novel-'+id).hidden=id!==t;$('novel-'+id+'-tab').classList.toggle('active',id===t)}if(t==='read')renderReader()}
 function renderReader(){const root=$('reader-page');root.replaceChildren();if(!part)return;root.append(el('div','eyebrow','ГЛАВА '+part.chapter+' · ЧАСТЬ '+part.part),el('h2','',part.title));const text=part.status==='draft'?fields.body.value:part.body;if(!text)root.append(el('p','muted','Часть пока пуста.'));else for(const paragraph of text.split(/\n\s*\n/))root.append(el('p','',paragraph))}
 function renderPart(p){
  const changedPart=part?.id!==p.id;part=p;dirty=false;if(changedPart){$("part-facts-settings").open=false;document.querySelector(".novelworkspace").scrollTop=0;}for(const [k,f] of Object.entries(fields)){f.value=p[k]||'';f.readOnly=p.status!=='draft'}
  if(p.status==='draft'){try{const buf=JSON.parse(localStorage.getItem('tenka-novel-unsaved')||'null');if(buf?.novel_id===p.novel_id&&buf.id===p.id&&buf.revision===p.revision&&JSON.stringify(buf.fields)!==JSON.stringify(values())){for(const k of Object.keys(fields))if(typeof buf.fields[k]==='string')fields[k].value=buf.fields[k];dirty=true;setSaved('Восстановлен несохранённый черновик')}}catch(_){}}
  $('novel-kicker').textContent='ГЛАВА '+p.chapter+' / ЧАСТЬ '+p.part;
  $('part-state').textContent=p.status==='accepted'?'Принято':'Черновик';
  $('part-state').classList.toggle('accepted',p.status==='accepted');
  $('allowcanon').checked=false;$('allowcanon-wrap').hidden=p.status==='accepted';
  $('accepted-actions').hidden=p.status!=='accepted';$('draft-actions').hidden=p.status==='accepted';
  const latest=book.parts.at(-1)?.id===p.id;
  for(const id of ['novel-next-part','novel-next-chapter','novel-reopen'])$(id).hidden=!latest;
  for(const id of ['novel-save','novel-review','novel-rewrite','novel-generate','novel-accept'])$(id).hidden=p.status==='accepted';
  if(!dirty)setSaved(p.status==='accepted'?'Зафиксировано':'Сохранено локально');
  renderCount();renderToc();renderResults();if(tab==='read')renderReader()
 }
 async function openPart(id){await flush();const p=await api('novel-part',{novel_id:book.novel.id,id});renderPart(p);status('');if(p.generations.some(x=>x.status==='pending'))monitor(p.generations.find(x=>x.status==='pending').id).catch(msg)}
 async function openBook(id){await flush();book=await api('novel-state',{id});part=null;$('novel-empty').hidden=true;$('novel-editor').hidden=false;$('novel-name').textContent=book.novel.title;$('novel-export').disabled=false;$('novel-create').hidden=true;renderShelf();renderCanon();renderToc();setTab('write');try{localStorage.setItem('tenka-novel-last',String(id))}catch(_){}if(book.parts.length)await openPart(book.parts.at(-1).id)}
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
 async function closeStudio(){try{await flush();studio.close()}catch(e){msg(e)}}
 $('novel-close').onclick=closeStudio;studio.addEventListener('cancel',e=>{e.preventDefault();closeStudio()});
 $('novel-write-tab').onclick=()=>setTab('write');$('novel-read-tab').onclick=()=>setTab('read');$('novel-memory-tab').onclick=()=>{setTab('memory');renderCanon()};
 $('reader-size').onchange=()=>{$('reader-page').dataset.size=$('reader-size').value};$('reader-theme').onchange=()=>{$('reader-page').dataset.theme=$('reader-theme').value};
 $('novel-settings').onclick=async()=>{try{await flush();await refreshBook();const n=book.novel;$('settings-novel-title').value=n.title;$('settings-novel-premise').value=n.premise;$('settings-novel-canon').value=n.base_canon;$('settings-novel-canon').readOnly=book.parts.some(x=>x.status==='accepted');$('novel-settings-status').textContent='';$('novel-settings-dialog').showModal()}catch(e){msg(e)}};
 $('save-novel-settings').onclick=async()=>{try{book=await api('save-novel',{id:book.novel.id,revision:book.novel.revision,title:$('settings-novel-title').value,premise:$('settings-novel-premise').value,base_canon:$('settings-novel-canon').value});$('novel-name').textContent=book.novel.title;$('novel-settings-dialog').close();await refreshBook()}catch(e){$('novel-settings-status').textContent=e.message}};
 $('novel-save').onclick=()=>flush().then(refreshBook).catch(msg);
 async function nextPart(next_chapter){try{await flush();const p=await api('new-novel-part',{novel_id:book.novel.id,next_chapter});await refreshBook();renderPart(p);setTab('write')}catch(e){msg(e)}}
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
  await openPart(part.id);await refreshBook();status('Часть принята. Память и канон обновлены.')
 }catch(e){$('part-facts-settings').open=true;msg(e)}};
 $('novel-find-memory').onclick=async()=>{try{await flush();const r=await api('novel-context',{novel_id:book.novel.id,id:part.id,question:fields.intent.value});const root=$('novel-memory-results');root.replaceChildren();root.append(el('p','muted','Подобрано частей: '+r.memory.length+' из '+r.accepted_before+' · фактов: '+r.canon.length+' из '+r.canon_total));for(const x of r.memory){const b=el('div','canon-entry');b.append(el('strong','','Глава '+x.chapter+', часть '+x.part+' · '+x.title),el('p','',x.summary));root.append(b)}}catch(e){msg(e)}};
 async function prepare(mode){try{
  if(pendingId)throw Error('Дождись завершения текущей генерации');await flush();prepared=null;$('novel-confirm').disabled=true;$('novel-preview-text').textContent='';$('novel-preview-status').textContent='';$('novel-preview-dialog').showModal();
  const p=await api('novel-preview',{novel_id:book.novel.id,id:part.id,mode,question:fields.intent.value});prepared=p;$('novel-preview-model').textContent='Модель: '+p.model;
  const k=p.context;$('novel-preview-note').textContent='Канон: '+k.canon_selected+'/'+k.canon_total+' · память: '+k.memory_selected+'/'+k.accepted_before+(k.draft_truncated?' · показан фрагмент рукописи, не весь текст':'');
  $('novel-preview-text').textContent=p.messages.map(m=>m.role.toUpperCase()+':\n'+m.content).join('\n\n');$('novel-confirm').disabled=false
 }catch(e){if($('novel-preview-dialog').open)$('novel-preview-status').textContent=e.message;else msg(e)}}
 $('novel-generate').onclick=()=>prepare('continue');$('novel-review').onclick=()=>prepare('review');$('novel-rewrite').onclick=()=>prepare('rewrite');
 $('novel-confirm').onclick=async()=>{if(!prepared||pendingId)return;const id=prepared.id;prepared=null;$('novel-confirm').disabled=true;$('novel-preview-dialog').close();pendingId=id;status('Аямэ пишет…');try{await api('novel-send',{id});window.dispatchEvent(new Event('atlas-update'));await monitor(id)}catch(e){pendingId=null;msg(e);try{const r=await api('novel-generation',{id});if(r.status==='pending')await monitor(id)}catch(_){} }};
 async function monitor(id){
  const seq=++pollSeq;pendingId=id;status('Аямэ работает над частью…');
  try{let r;for(let i=0;i<200;i++){r=await api('novel-generation',{id});if(seq!==pollSeq)return;if(r.status!=='pending')break;await sleep(600)}
   if(r.status==='pending'){status('Работа продолжается. При повторном открытии части результат будет проверен.');return}
   if(part?.id===r.part_id&&book?.novel.id===r.novel_id){await flush();const fresh=await api('novel-part',{novel_id:r.novel_id,id:r.part_id});renderPart(fresh)}
   status(r.status==='complete'?'Аямэ завершила. Результат сохранён отдельно; рукопись не изменена.':r.error||'Результат не подтверждён');
  }catch(e){msg(e)}finally{if(seq===pollSeq)pendingId=null;window.dispatchEvent(new Event('atlas-update'))}
 }
 function renderResults(){
  const root=$('result-list');root.replaceChildren();const records=part?.generations||[];$('novel-result').hidden=!records.length;
  for(const g of records){const box=el('details','generation-card');if(g===records[0])box.open=true;
   const mode={continue:'Продолжение',rewrite:'Редакция',review:'Разбор'}[g.mode]||g.mode;
   box.append(el('summary','',mode+' · '+({complete:'готово',pending:'в работе',unknown:'не подтверждено'}[g.status]||g.status)+(g.applied?' · внесено':'')));
   if(g.answer){box.append(el('div','generation-text',g.answer));const actions=el('div','writer-actions');const copy=el('button','quiet','Копировать');copy.onclick=async()=>{try{await navigator.clipboard.writeText(g.answer);status('Скопировано')}catch(e){msg(e)}};actions.append(copy);
    if(currentDraft()&&g.mode!=='review'&&!g.applied){const b=el('button','gold',g.mode==='continue'?'Добавить к рукописи':'Заменить черновик');b.onclick=async()=>{if(g.mode==='rewrite'&&!confirm('Заменить текущий черновик этой редакцией?'))return;try{await flush();const next=await api('apply-novel-generation',{id:g.id,revision:part.revision});renderPart(next);await refreshBook();document.querySelector(".novelworkspace").scrollTop=0;status('Рукопись обновлена')}catch(e){msg(e)}};actions.append(b)}box.append(actions);
   }else if(g.error)box.append(el('p','muted',g.error));root.append(box)}
 }
 $('novel-export').onclick=async()=>{try{await flush();const out=await api('export-novel',{id:book.novel.id});const url=URL.createObjectURL(new Blob([out.text],{type:'text/markdown;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=(out.title.replace(/[<>:"/\\|?*\x00-\x1f]/g,'_').slice(0,100)||'Роман')+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);status('Экспорт принятых частей готов')}catch(e){msg(e)}};
})();
