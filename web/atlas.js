'use strict';
// The graph is a projection of real local records; decorative stars are not nodes.
const NS='http://www.w3.org/2000/svg',map=$('map');
const compact=matchMedia('(max-width: 650px)');
const base=()=>compact.matches?{x:0,y:0,w:640,h:960}:{x:0,y:0,w:1200,h:780};
const colors={court:'#fff4d6',empress:'#f3c778',maid:'#ef8d96',memory:'#67d5b5',lessons:'#b59aff',work:'#70bce8',canon:'#d3aa72'};
let atlas=null,selected='court',view='atlas',box=base(),nodes=new Map(),edges=[],refreshSeq=0,drag=null,dragged=false,signature='',previousNodeIds=new Set(),inspectorOpen=false;
const svg=(tag,attrs={},parent)=>{const a=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))a.setAttribute(k,String(v));if(parent)parent.append(a);return a};
const addNode=(id,x,y,r,color,label,kind,agentId=null,record=null)=>{const n={id,x,y,r,color,label,kind,agentId,record};nodes.set(id,n);return n};
const link=(a,b,color,active=false)=>edges.push({a,b,color,active});
const short=(s,n=28)=>s.length>n?s.slice(0,n-1)+'…':s;
const pad=n=>String(n).padStart(2,'0');
function applyBox(){map.setAttribute('viewBox',Object.values(box).join(' '))}
function zoom(f){const b=base(),w=Math.min(b.w*1.5,Math.max(b.w*.35,box.w*f)),h=w*b.h/b.w;box={x:box.x+(box.w-w)/2,y:box.y+(box.h-h)/2,w,h};applyBox()}
$('zoomin').onclick=()=>zoom(.8);$('zoomout').onclick=()=>zoom(1.25);$('resetmap').onclick=()=>{box=base();applyBox()};
map.addEventListener('pointerdown',e=>{if(e.target.closest('[data-node]'))return;drag={x:e.clientX,y:e.clientY,bx:box.x,by:box.y};dragged=false;map.setPointerCapture(e.pointerId)});
map.addEventListener('pointermove',e=>{if(!drag)return;const rect=map.getBoundingClientRect();const scale=Math.max(box.w/rect.width,box.h/rect.height);const dx=e.clientX-drag.x,dy=e.clientY-drag.y;dragged=dragged||Math.abs(dx)+Math.abs(dy)>4;box.x=drag.bx-dx*scale;box.y=drag.by-dy*scale;applyBox()});
for(const evt of ['pointerup','pointercancel'])map.addEventListener(evt,()=>{drag=null});
map.addEventListener('wheel',e=>{if(e.ctrlKey||e.metaKey){e.preventDefault();zoom(e.deltaY>0?1.12:.89)}},{passive:false});
function setInspector(open){inspectorOpen=open;$('inspector').hidden=!open;$('atlasview').classList.toggle('has-inspector',open)}
$('closeinspector').onclick=()=>setInspector(false);
function showView(which,id){
 view=which;$('atlasview').hidden=which!=='atlas';$('chatview').hidden=which!=='chat';$('atlasnav').classList.toggle('active',which==='atlas');$('chatnav').classList.toggle('active',which==='chat');
 if(which==='chat'&&id&&state)switchAgent(id);
 if(which==='atlas')refreshAtlas();
}
$('atlasnav').onclick=()=>showView('atlas');$('chatnav').onclick=()=>showView('chat');
function buildNodes(){
 nodes=new Map();edges=[];
 const mobile=compact.matches;addNode('court',mobile?320:600,mobile?480:390,mobile?28:24,colors.court,'ДВОР','court');
 for(const a of atlas.agents){
  const left=a.id==='empress',x=mobile?320:(left?330:870),y=mobile?(left?232:730):(left?315:465),c=colors[a.id];
  const root=addNode(a.id,x,y,23,c,a.name,'agent',a.id);
  link('court',a.id,c,a.counts.pending>0);
  // Four distinct functional branches stay in the same position as experience accumulates.
  const layout=mobile?(left?{canon:[126,110],memory:[111,322],lessons:[510,322],work:[512,110]}:{canon:[126,610],memory:[111,841],lessons:[510,841],work:[512,610]}):(left?{canon:[210,165],memory:[124,340],lessons:[295,540],work:[476,130]}:{canon:[992,605],memory:[1076,440],lessons:[905,240],work:[724,650]});
  const defs=[['canon','Канон',[],1],['memory','Память',a.memory,a.counts.memory],['lessons','Развитие',a.lessons,a.counts.lessons],['work','Работа',a.requests,a.counts.requests]];
  for(const [kind,label,records,count] of defs){
   const [bx,by]=layout[kind],id=a.id+':'+kind;
   addNode(id,bx,by,13,colors[kind],label+' · '+count,kind,a.id);
   link(root.id,id,colors[kind],kind==='work'&&a.counts.pending>0);
   // Up to 12 actual records form the outer constellation. Counts remain exact.
   records.forEach((r,i)=>{
    const angle=Math.PI+(i%4+.5)*Math.PI/4,dist=39+Math.floor(i/4)*20;
    let px=bx+Math.cos(angle)*dist,py=by+Math.sin(angle)*dist;
    const b=base();px=Math.max(20,Math.min(b.w-20,px));py=Math.max(20,Math.min(b.h-20,py));
    const recKind=kind==='memory'?'memory-record':kind==='lessons'?'lesson-record':'request-record';
    const color=kind==='work'&&r.status==='unknown'?'#dca367':colors[kind];
    const recId=id+':'+r.id;
    addNode(recId,px,py,kind==='work'&&r.status==='pending'?8:5,color,short(r.text||r.question||'',24),recKind,a.id,r);
    link(id,recId,color,kind==='work'&&r.status==='pending')
   })
  }
 }
}
function drawGraph(){
 buildNodes();const oldIds=previousNodeIds;previousNodeIds=new Set(nodes.keys());map.replaceChildren();
 const defs=svg('defs',{},map);
 const filter=svg('filter',{id:'halo',x:'-150%',y:'-150%',width:'400%',height:'400%'},defs);
 svg('feGaussianBlur',{stdDeviation:4},filter);
 const bg=svg('g',{'aria-hidden':'true',class:'starfield'},map);
 let seed=488;const random=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296};
 for(let i=0;i<190;i++){const b=base(),x=random()*b.w,y=random()*b.h,r=.3+random()*.8;svg('circle',{cx:x,cy:y,r,fill:'#c8b9a2',opacity:.1+random()*.25},bg)}
 const guides=svg('g',{'aria-hidden':'true'},map),b=base();svg('circle',{cx:b.w/2,cy:b.h/2,r:Math.min(b.w,b.h)*.35,fill:'none',stroke:'#c2a570',opacity:.07,'stroke-dasharray':'3 12'},guides);svg('circle',{cx:b.w/2,cy:b.h/2,r:Math.min(b.w,b.h)*.55,fill:'none',stroke:'#c2a570',opacity:.05},guides);
 const links=svg('g',{'aria-hidden':'true'},map);
 for(const e of edges){const a=nodes.get(e.a),b=nodes.get(e.b);const mx=(a.x+b.x)/2,my=(a.y+b.y)/2;const d='M '+a.x+' '+a.y+' Q '+(mx+(b.y-a.y)*.07)+' '+(my-(b.x-a.x)*.07)+' '+b.x+' '+b.y;
  svg('path',{d,stroke:e.color,class:'graph-link',fill:'none'},links);
  if(e.active)svg('path',{d,stroke:e.color,class:'graph-flow',fill:'none'},links)
 }
 for(const n of nodes.values()){
  const big=n.kind==='court'||n.kind==='agent',branch=['canon','memory','lessons','work'].includes(n.kind);
  const g=svg('g',{'data-node':n.id,tabindex:'0',role:'button','aria-label':n.label,class:'graph-node'+(selected===n.id?' selected':'')+(!oldIds.has(n.id)?' newborn':'')},map);
  svg('title',{},g).textContent=n.label;
  svg('circle',{cx:n.x,cy:n.y,r:Math.max(n.r*1.6,20),fill:'transparent'},g);
  if(big||branch){svg('circle',{cx:n.x,cy:n.y,r:n.r+10,stroke:n.color,'stroke-width':'.7',opacity:'.45',fill:'none'},g);svg('circle',{cx:n.x,cy:n.y,r:n.r+20,stroke:n.color,'stroke-width':'.5',opacity:'.16',fill:'none','stroke-dasharray':'3 7'},g)}
  svg('circle',{cx:n.x,cy:n.y,r:n.r*1.6,fill:n.color,opacity:big?.58:.40,filter:'url(#halo)'},g);
  if(big){for(let i=0;i<8;i++){const t=i*Math.PI/4;svg('line',{x1:n.x+Math.cos(t)*(n.r+4),y1:n.y+Math.sin(t)*(n.r+4),x2:n.x+Math.cos(t)*(n.r+25),y2:n.y+Math.sin(t)*(n.r+25),stroke:n.color,opacity:i%2?.2:.48,'stroke-width':i%2?.6:1},g)}}
  svg('circle',{cx:n.x,cy:n.y,r:n.r,fill:'#18131b',stroke:n.color,'stroke-width':big?1.7:1.1,class:'node-outline'},g);
  svg('circle',{cx:n.x,cy:n.y,r:big?n.r*.55:n.r*.62,fill:n.color,opacity:'.9'},g);
  if(big){const sig=svg('text',{x:n.x,y:n.y+5,'text-anchor':'middle',class:'core-symbol',fill:'#22171a'},g);sig.textContent=n.kind==='court'?'天':n.agentId==='empress'?'♛':'狐'}
  if(big||branch){const t=svg('text',{x:n.x,y:n.y+n.r+24,'text-anchor':'middle',fill:n.color,class:big?'core-label':'branch-label'},g);t.textContent=n.label}
  const choose=()=>{selected=n.id;setInspector(true);map.querySelectorAll('[data-node]').forEach(x=>x.classList.toggle('selected',x.dataset.node===selected));document.querySelectorAll('[data-branch]').forEach(x=>x.classList.toggle('active',x.dataset.branch===selected));inspect();};
  g.addEventListener('click',choose);if(n.kind==='agent')g.addEventListener('dblclick',()=>showView('chat',n.agentId));g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose()}});
 }
 const counts=atlas.agents.reduce((acc,a)=>({memory:acc.memory+a.counts.memory,lessons:acc.lessons+a.counts.lessons,requests:acc.requests+a.counts.requests,pending:acc.pending+a.counts.pending}),{memory:0,lessons:0,requests:0,pending:0});
 $('graphstats').textContent=nodes.size+' узлов · '+edges.length+' связей · '+counts.pending+' в работе';
 $('atlasagents').replaceChildren();for(const a of atlas.agents){
  const block=el('section','railgroup'),b=el('button','atlas-agent');b.type='button';b.dataset.atlasAgent=a.id;
  const sphere=el('span','dot '+(a.id==='empress'?'amber':'rose'));const words=el('span');words.append(el('strong','',a.name),el('small','',a.role));b.append(sphere,words,el('span','rail-arrow','→'));b.onclick=()=>showView('chat',a.id);block.append(b);
  for(const [kind,label,count,color] of [['canon','Канон',1,'amber'],['memory','Память',a.counts.memory,'jade'],['lessons','Развитие',a.counts.lessons,'violet'],['work','Работа',a.counts.requests,'blue']]){
    const id=a.id+':'+kind,btn=el('button','railbranch'+(selected===id?' active':''));btn.type='button';btn.dataset.branch=id;btn.append(el('i','swatch '+color),el('span','',label),el('small','railcount',pad(count)));
    btn.onclick=()=>{selected=id;setInspector(true);drawGraph();inspect()};block.append(btn)
  }
  $('atlasagents').append(block)
 }
}
const button=(caption,fn,cls='outline')=>{let b=el('button',cls,caption);b.type='button';b.onclick=fn;return b};
function inspect(){
 if(!atlas||!inspectorOpen)return;const n=nodes.get(selected)||nodes.get('court'),body=$('inspectbody');body.replaceChildren();
 const a=atlas.agents.find(x=>x.id===n.agentId);
 $('inspecttitle').textContent=n.kind==='court'?'Императорский двор':n.kind==='agent'?a.name:n.label;
 $('inspectdesc').textContent=n.kind==='court'?'Два изолированных ядра. Связи показывают структуру, а движение — выполняющийся запрос.':a.role+' · '+a.name;
 function entry(title,desc,action){const d=el('div','inspectentry');d.append(el('strong','',title),el('p','',desc));if(action)d.append(action);body.append(d)}
 const openChat=()=>showView('chat',a.id);
 if(n.kind==='court'){
  for(const a of atlas.agents)entry(a.name,a.description,button('Открыть ядро',()=>{selected=a.id;drawGraph();inspect()}));
 }else if(n.kind==='agent'){
  entry('Личная память',a.counts.memory+' подтверждённых записей');entry('Развитие',a.counts.lessons+' уроков из реальных результатов');entry('Работа',a.counts.complete+' завершено · '+a.counts.pending+' выполняется · '+a.counts.unknown+' не подтверждено');
  body.append(button('Открыть личный чат ↗',openChat,'gold'));
 }else if(n.kind==='canon'){entry('Защищённый характер',a.description);entry('Развитие без подмены личности','Уроки не переписывают канон.');body.append(button('Личный чат',openChat))}
 else if(n.kind==='memory'){
  if(!a.memory.length)entry('Пока пусто','Добавь запись в личном чате — она сразу появится на карте.');
  for(const r of a.memory)entry(short(r.text,46),'Личная запись',button('Показать',()=>{selected=a.id+':memory:'+r.id;drawGraph();inspect()}));
  body.append(button('Открыть память',openChat,'gold'))
 }else if(n.kind==='memory-record'){entry('Личная запись',n.record.text);body.append(button('Редактировать в чате',openChat))}
 else if(n.kind==='lessons'){
  if(!a.lessons.length)entry('Пока нет подтверждённых уроков','Открой завершённый запрос в ветви «Работа», оцени результат и сохрани урок.');
  for(const r of a.lessons)entry(r.outcome==='helped'?'Удачный подход':'Неудачный подход',short(r.text,90),button('Показать',()=>{selected=a.id+':lessons:'+r.id;drawGraph();inspect()}));
 }else if(n.kind==='lesson-record'){
  entry(n.record.outcome==='helped'?'Помогло':'Не помогло',n.record.text);
  body.append(button('Отменить урок',async()=>{if(!confirm('Отменить сохранённый урок?'))return;try{atlas=await api('delete-lesson',{agent:a.id,id:n.record.id});signature='';selected=a.id+':lessons';renderAtlas()}catch(e){entry('Ошибка',e.message)}}))
 }else if(n.kind==='work'){
  if(!a.requests.length)entry('Пока нет поручений','Запросы к модели появятся здесь после отправки.');
  for(const r of a.requests)entry(short(r.question,48),statusText(r.status),button('Подробности',()=>{selected=a.id+':work:'+r.id;drawGraph();inspect()}));
 }else if(n.kind==='request-record'){
  const r=n.record;entry(statusText(r.status),r.question);if(r.error)entry('Причина',r.error);
  if(r.status==='complete'){
   const existing=a.lessons.find(x=>x.request_id===r.id);
   const form=el('form','lessonform'),label=el('label','','Результат'),select=el('select');select.append(new Option('Помогло','helped'),new Option('Не помогло','failed'));select.value=existing?.outcome||'helped';label.append(select);const t=el('textarea');t.placeholder='Какой урок стоит сохранить?';t.maxLength=2000;t.rows=4;t.required=true;t.value=existing?.text||'';const submit=el('button','gold','Сохранить урок');submit.type='submit';const msg=el('p','muted');form.append(label,t,submit,msg);form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{atlas=await api('save-lesson',{agent:a.id,request_id:r.id,outcome:select.value,text:t.value});signature='';selected=a.id+':lessons';renderAtlas()}catch(e){msg.textContent=e.message;submit.disabled=false}};body.append(form)
  }
 }
}
function statusText(s){return {complete:'Завершено',pending:'В работе',unknown:'Результат неизвестен'}[s]||s}
function renderAtlas(){const sig=JSON.stringify(atlas);if(sig===signature)return;signature=sig;drawGraph();if(!nodes.has(selected))selected='court';inspect()}
async function refreshAtlas(){const seq=++refreshSeq;try{const data=await api('atlas');if(seq!==refreshSeq)return;atlas=data;renderAtlas()}catch(e){$('graphstats').textContent=e.message}}
window.addEventListener('atlas-update',refreshAtlas);
compact.addEventListener('change',()=>{box=base();applyBox();if(atlas){drawGraph();inspect()}});
setInterval(()=>{if(view==='atlas'&&!document.hidden)refreshAtlas()},1800);
applyBox();refreshAtlas();
