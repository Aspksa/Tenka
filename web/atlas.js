'use strict';
// The graph is a projection of real local records; decorative stars are not nodes.
const NS='http://www.w3.org/2000/svg',map=$('map');
const base=()=>({x:0,y:0,w:1200,h:780});
const PALETTES={
 imperial:{name:'Имперская',bg:'#080b10',empress:'#f3c778',maid:'#ef8d96',memory:'#67d5b5',lessons:'#b59aff',work:'#70bce8',canon:'#d3aa72'},
 ocean:{name:'Океан',bg:'#07131c',empress:'#5ce0d4',maid:'#83b5fa',memory:'#55cfc2',lessons:'#a599f3',work:'#6dbdfc',canon:'#d3b480'},
 jade:{name:'Нефрит',bg:'#081410',empress:'#d4e6a3',maid:'#f0a8a4',memory:'#67e6ab',lessons:'#b7abfb',work:'#8bd7ff',canon:'#dec47b'},
 ruby:{name:'Рубин',bg:'#160a12',empress:'#f6b6a7',maid:'#fc819f',memory:'#8ad8bf',lessons:'#d0a6f1',work:'#9cbbf3',canon:'#f1ca8b'},
 silver:{name:'Серебро',bg:'#0a0c12',empress:'#e4e6ed',maid:'#c9a9d8',memory:'#a5e0d0',lessons:'#b7b2f6',work:'#a7cbe9',canon:'#e5d0ae'}
};
const defaults={palette:'ocean',layout:'sectors',spacing:100,node_size:100,glow:55,links:55,motion:100,labels:true,stars:true,rings:true,highlight:true,slots:true,records:true};
let prefs={...defaults},savedPrefs={...defaults},settingsLoaded=false;
const COURT_COLORS={guard:'#e6ab72',librarian:'#b7a3ef',scout:'#6bcfa4',advisor:'#de94b8',chronicler:'#bfd07a',writer:'#ee8d7e',mentor:'#90d9ef',tester:'#e9d477',chancellor:'#bfa0d5',engineer:'#9bd8aa'};
const knowledgeNodes=()=>Array.isArray(atlas?.knowledge_graph?.nodes)?atlas.knowledge_graph.nodes:[];
const extrasFor=a=>knowledgeNodes().filter(n=>n.agent===a.id&&['document','shared'].includes(n.kind)).map(n=>({id:n.id,text:n.label,knowledgeKind:n.kind}));
const memoryRecords=a=>[...(a.memory||[]),...extrasFor(a)].slice(0,12);
const COURT_SYMBOLS={maid:'狐',guard:'盾',librarian:'書',scout:'望',advisor:'智',chronicler:'史',writer:'筆',mentor:'光',tester:'検',chancellor:'政',engineer:'工'};
let colors={...PALETTES.ocean,...COURT_COLORS};
const expandedBranches=new Set(), collapsedBranches=new Set();
const branchVisible=id=>(prefs.records&&!collapsedBranches.has(id))||expandedBranches.has(id);
const ringdialog=$('ringdialog');
$('ringexpand').onclick=()=>{expandedBranches.clear();collapsedBranches.clear();prefs.records=true;settingsControls();applyPrefs()};
$('ringcollapse').onclick=()=>{expandedBranches.clear();collapsedBranches.clear();prefs.records=false;settingsControls();applyPrefs()};
$('ringcenter').onclick=()=>{box=base();applyBox()};
$('ringexport').onclick=async()=>{
 const b=$('ringexport');b.disabled=true;$('ringstatus').textContent='Готовлю PNG…';
 try{
  const clone=map.cloneNode(true),w=1600,h=Math.round(w*box.h/box.w);
  clone.setAttribute('width',w);clone.setAttribute('height',h);
  const props=['fill','stroke','stroke-width','stroke-dasharray','stroke-linecap','stroke-linejoin','opacity','font-family','font-size','font-weight','letter-spacing','paint-order','visibility'];
  const source=[...map.querySelectorAll('*')],dest=[...clone.querySelectorAll('*')];
  for(let i=0;i<source.length;i++){const computed=getComputedStyle(source[i]);for(const p of props){const value=computed.getPropertyValue(p);if(value)dest[i].style.setProperty(p,value)}}
  const background=svg('rect',{x:box.x,y:box.y,width:box.w,height:box.h,fill:colors.bg});clone.insertBefore(background,clone.firstChild);
  const data='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(clone));
  const img=new Image();await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(Error('Не удалось отрисовать карту'));img.src=data});
  const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0,w,h);
  const link=document.createElement('a');link.download='Tenka-map.png';link.href=canvas.toDataURL('image/png');document.body.append(link);link.click();link.remove();$('ringstatus').textContent='PNG подготовлен';
 }catch(e){$('ringstatus').textContent=e.message}finally{b.disabled=false}
};

$('ringsearch').oninput=()=>{
 const q=$('ringsearch').value.trim().toLocaleLowerCase();const panel=$('ringmatches');panel.replaceChildren();if(!q)return;
 const list=[...nodes.values()].filter(n=>(n.label+' '+(n.record?.text||n.record?.question||'')+' '+n.agentId).toLocaleLowerCase().includes(q)).slice(0,8);
 for(const n of list){const b=el('button','match',n.label);b.type='button';b.onclick=()=>{cancelRingSettings();selected=n.id;if(!nodes.has(n.id))return;setInspector(true);inspect();markLinks(n.id)};panel.append(b)}
 if(!list.length)panel.append(el('span','muted','На видимой карте не найдено'));
};

function applyPrefs(){
 colors={...PALETTES[prefs.palette],...COURT_COLORS};
 document.body.dataset.mapPalette=prefs.palette;
 map.dataset.flowSpeed=String(prefs.motion);
 // CSS variables are fixed by a finite palette and bounded values; no user HTML.
 if(atlas){drawGraph();markLinks(inspectorOpen?selected:null)}
}
function settingsControls(){
 $('palettes').replaceChildren();for(const [id,p] of Object.entries(PALETTES)){
  const b=el('button','palette'+(id===prefs.palette?' active':''));b.type='button';b.dataset.palette=id;b.setAttribute('aria-pressed',String(id===prefs.palette));
  const spl=el('span','palette-swatches');for(const k of ['empress','maid','memory','lessons','work'])spl.append(el('i','sample '+id+'-'+k));b.append(spl,el('span','',p.name));
  b.onclick=()=>{prefs.palette=id;settingsControls();applyPrefs()};$('palettes').append(b)
 }
 document.querySelectorAll('[data-layout]').forEach(b=>{b.classList.toggle('active',b.dataset.layout===prefs.layout);b.setAttribute('aria-pressed',String(b.dataset.layout===prefs.layout));b.onclick=()=>{prefs.layout=b.dataset.layout;settingsControls();applyPrefs()}});
 $('ringsliders').replaceChildren();for(const [key,label,min,max] of [['spacing','Расстояние колец',80,115],['node_size','Размер узлов',65,140],['glow','Свечение',0,100],['links','Яркость связей',0,100],['motion','Скорость движения',0,200]]){
  const row=el('label','ringrange'),caption=el('span','',label),value=el('output','',prefs[key]+'%'),input=el('input');input.type='range';input.min=min;input.max=max;input.value=prefs[key];input.id='ring-'+key;input.setAttribute('aria-label',label);
  input.oninput=()=>{prefs[key]=Number(input.value);value.textContent=prefs[key]+'%';applyPrefs()};
  row.append(caption,value,input);$('ringsliders').append(row)
 }
 $('ringtoggles').replaceChildren();for(const [k,label] of [['labels','Подписи'],['stars','Звёздный фон'],['rings','Кольца и деления'],['highlight','Подсветка связей'],['slots','Пустые позиции'],['records','Реальные записи']]){
  const row=el('label','ringswitch'),input=el('input');input.type='checkbox';input.id='ring-'+k;input.checked=prefs[k];input.onchange=()=>{if(k==='records'){expandedBranches.clear();collapsedBranches.clear()}prefs[k]=input.checked;applyPrefs()};row.append(input,el('span','',label));$('ringtoggles').append(row)
 }
}
async function openRingSettings(){
 if(ringdialog.open)return;
 if(!settingsLoaded){try{savedPrefs=await api('map-settings');settingsLoaded=true}catch(e){$('ringstatus').textContent=e.message}}
 prefs={...savedPrefs};$('ringsearch').value='';$('ringmatches').replaceChildren();settingsControls();applyPrefs();$('ringstatus').textContent='Локально · предварительный просмотр';ringdialog.showModal();document.body.classList.add('ring-settings-open');
}
function cancelRingSettings(){prefs={...savedPrefs};applyPrefs();ringdialog.close();document.body.classList.remove('ring-settings-open')}
$('ringclose').onclick=cancelRingSettings;ringdialog.addEventListener('cancel',e=>{e.preventDefault();cancelRingSettings()});
$('ringreset').onclick=()=>{prefs={...defaults};settingsControls();applyPrefs()};
$('ringsave').onclick=async()=>{const b=$('ringsave');b.disabled=true;try{savedPrefs=await api('save-map-settings',{settings:prefs});settingsLoaded=true;prefs={...savedPrefs};applyPrefs();ringdialog.close();document.body.classList.remove('ring-settings-open')}catch(e){$('ringstatus').textContent=e.message}finally{b.disabled=false}};
$('openringsettings').onclick=()=>{$('settingsdialog').close();showView('atlas');openRingSettings()};
map.addEventListener('contextmenu',e=>{if(!e.target.closest('[data-node],[data-shortcut]')){e.preventDefault();openRingSettings()}});
document.addEventListener('keydown',e=>{if(view==='atlas'&&!document.querySelector('dialog[open]')&&((e.shiftKey&&e.key==='F10')||e.key==='ContextMenu'||e.key.toLowerCase()==='g')){e.preventDefault();openRingSettings()}});
let atlas=null,selected='empress',view='atlas',box=base(),nodes=new Map(),edges=[],refreshSeq=0,drag=null,dragged=false,signature='',previousNodeIds=new Set(),inspectorOpen=false;
const svg=(tag,attrs={},parent)=>{const a=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))a.setAttribute(k,String(v));if(parent)parent.append(a);return a};
const addNode=(id,x,y,r,color,label,kind,agentId=null,record=null)=>{const n={id,x,y,r:r*prefs.node_size/100,color,label,kind,agentId,record};nodes.set(id,n);return n};
const link=(a,b,color,active=false,kind='structure',task=null)=>edges.push({a,b,color,active,kind,task});
const routeColors=['#f2cd84','#86d1d1','#c4a4e7','#f2a4a1','#aacb91','#97b4ee'];
const routeId=t=>String(t.id||'');
const routeLabel=t=>'Поручение № '+routeId(t).slice(0,8);
const atlasDate=value=>{if(!value)return 'Без даты';const d=new Date(typeof value==='number'&&value<1e12?value*1000:value);return Number.isNaN(d.getTime())?'Без даты':d.toLocaleString('ru-RU',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'})};
const short=(s,n=28)=>s.length>n?s.slice(0,n-1)+'…':s;
const pad=n=>String(n).padStart(2,'0');
function applyBox(){map.setAttribute('viewBox',Object.values(box).join(' '))}
function zoom(f){const b=base(),w=Math.min(b.w*1.5,Math.max(b.w*.35,box.w*f)),h=w*b.h/b.w;box={x:box.x+(box.w-w)/2,y:box.y+(box.h-h)/2,w,h};applyBox()}
$('zoomin').onclick=()=>zoom(.8);$('zoomout').onclick=()=>zoom(1.25);$('resetmap').onclick=()=>{box=base();applyBox()};
const pointers=new Map();let pinchDistance=0;
function distance(){const [a,b]=[...pointers.values()];return a&&b?Math.hypot(a.x-b.x,a.y-b.y):0}
map.addEventListener('pointerdown',e=>{
 if(e.target.closest('[data-node],[data-shortcut]'))return;
 pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});map.setPointerCapture(e.pointerId);
 if(pointers.size===2){pinchDistance=distance();drag=null;return}
 drag={x:e.clientX,y:e.clientY,bx:box.x,by:box.y};dragged=false;
});
map.addEventListener('pointermove',e=>{
 if(!pointers.has(e.pointerId))return;
 pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
 if(pointers.size===2){const next=distance();if(pinchDistance>4&&next>4)zoom(pinchDistance/next);pinchDistance=next;return}
 if(!drag)return;const rect=map.getBoundingClientRect();const scale=Math.max(box.w/rect.width,box.h/rect.height);const dx=e.clientX-drag.x,dy=e.clientY-drag.y;dragged=dragged||Math.abs(dx)+Math.abs(dy)>4;box.x=drag.bx-dx*scale;box.y=drag.by-dy*scale;applyBox()
});
for(const evt of ['pointerup','pointercancel','lostpointercapture'])map.addEventListener(evt,e=>{pointers.delete(e.pointerId);pinchDistance=0;drag=null});
map.addEventListener('wheel',e=>{e.preventDefault();zoom(e.deltaY>0?1.12:.89)},{passive:false});
map.addEventListener('dblclick',e=>{if(!e.target.closest('[data-node],[data-shortcut]')){box=base();applyBox()}});
map.addEventListener('keydown',e=>{if(e.key==='+'||e.key==='='||e.key==='-'){e.preventDefault();zoom(e.key==='-'?1.25:.8)}if(e.key==='0'){box=base();applyBox()}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.querySelector('dialog[open]')){if(inspectorOpen)setInspector(false);else if(view==='chat')showView('atlas')}});

function markLinks(id){for(const p of map.querySelectorAll('.graph-link')){const active=prefs.highlight&&id&&(p.dataset.from===id||p.dataset.to===id||p.dataset.from.startsWith(id+':')||p.dataset.to.startsWith(id+':'));p.classList.toggle('linked-focus',!!active)}}
function setInspector(open){inspectorOpen=open;markLinks(open?selected:null);$('inspector').hidden=!open;$('atlasview').classList.toggle('has-inspector',open)}
$('closeinspector').onclick=()=>setInspector(false);
function showView(which,id){
 view=which;document.body.classList.toggle('map-mode',which==='atlas');setInspector(false);$('atlasview').hidden=which!=='atlas';$('chatview').hidden=which!=='chat';$('atlasnav').classList.toggle('active',which==='atlas');$('chatnav').classList.toggle('active',which==='chat');
 if(which==='chat'&&id&&state)switchAgent(id);
 if(which==='atlas')refreshAtlas();
}
$('atlasnav').onclick=()=>showView('atlas');$('chatnav').onclick=()=>showView('chat');
let sectorGuides=[];
function packedCells(kind,theta,width){
 // The number of empty decorative positions depends on sector width. Six kernels
 // share the inner ring; 12 kernels use two-column sectors without fabricated data.
 const compact=width<10,dense=width>=36, spec=compact?{canon:[2,7],memory:[2,10],lessons:[2,8],work:[2,9]}:dense?{canon:[5,6],memory:[8,11],lessons:[6,8],work:[7,9]}:{canon:[3,7],memory:[3,10],lessons:[3,8],work:[3,9]};
 const [cols,rows]=spec[kind],pts=[];
 for(let row=0;row<rows;row++)for(let col=0;col<cols;col++){
  let step=(col-(cols-1)/2)*(compact?3.6:dense?3.1:3.9);
  if(dense&&cols>=6)step+=(col<cols/2?-1.8:1.8);
  pts.push({r:130+row*(dense?7.4:8.6),angle:theta+step})
 }
 return pts
}
const activeCourt=()=>Array.isArray(atlas?.court)?atlas.court.filter(t=>t.status==='pending'):[];
const executing=r=>r.status==='pending'&&!activeCourt().some(t=>t.id===r.id&&!t.steps?.some(step=>step.agent===(t.agent||'empress')&&step.status==='pending'));
function runningCount(counts){const active=activeCourt(),ids=new Set(active.flatMap(t=>[t.id,...(t.steps||[]).map(s=>s.request_id)]));const courtRows=atlas.agents.flatMap(a=>a.requests||[]).filter(r=>r.status==='pending'&&ids.has(r.id)).length;return Math.max(0,counts.pending-courtRows)+active.length}
function buildNodes(){
 nodes=new Map();edges=[];sectorGuides=[];
 const b=base(),cx=b.w/2,cy=b.h/2,scale=prefs.spacing/100,mode=prefs.layout;
 const polar=(r,a,ox=cx,oy=cy)=>[ox+Math.cos(a*Math.PI/180)*r,oy+Math.sin(a*Math.PI/180)*r];
 const queen=atlas.agents.find(a=>a.id==='empress');
 const order=['empress','chronicler','maid','writer','guard','mentor','librarian','tester','scout','chancellor','advisor','engineer'];
 const compact=atlas.agents.length>6;
 // Alternate new advisers between the original six wedges: old owners keep their angles.
 const roster=compact?[...atlas.agents].sort((a,b)=>order.indexOf(a.id)-order.indexOf(b.id)):queen?[queen,...atlas.agents.filter(a=>a.id!==queen.id)]:atlas.agents;
 const radial=mode==='sectors',queenRadius=radial?32:compact?17:28,sectorWidth=360/Math.max(1,roster.length),branchWidth=sectorWidth/4;
 const guides=new Map(),routeEdges=[],knowledgeIds=new Map();
 for(let index=0;index<roster.length;index++){
  const a=roster[index],main=a.id==='empress',theta=radial||main?-90+index*sectorWidth:-90+(index-1)*360/Math.max(1,roster.length-1);
  let x=cx,y=cy;
  if(!main){
   if(radial){[x,y]=polar((compact?268:278)*scale,theta)}
   else if(compact){
    // Compact local clusters fit around an expanded elliptical perimeter. Each
    // layout retains a distinct topology without hiding any agent or branch.
    if(mode==='grid'){
     const grid=[[0,-205],[190,-205],[380,-205],[380,0],[380,205],[190,205],[0,205],[-190,205],[-380,205],[-380,0],[-380,-205],[-190,-205]];
     const pt=grid[(index-1)%grid.length];[x,y]=[cx+pt[0]*scale,cy+pt[1]*scale]
    }else{
     const offset={hex:9,circles:18,network:0,classic:27}[mode]||0, angle=(theta+offset)*Math.PI/180;
     const ex=mode==='classic'?450:420,ey=mode==='network'?276:260;
     x=cx+Math.cos(angle)*ex*scale;y=cy+Math.sin(angle)*ey*scale;
    }
   }
   else if(mode==='grid'){
    const grid=[[285,-175],[285,175],[0,225],[-285,175],[-285,-175]];
    const point=grid[(index-1)%grid.length];[x,y]=[cx+point[0]*scale,cy+point[1]*scale]
   }else if(mode==='hex'){[x,y]=polar(230*scale,theta+18)}
   else if(mode==='circles'){[x,y]=polar(230*scale,theta+36)}
   else if(mode==='network'){const q=(index%2?230:224)*scale;[x,y]=polar(q,theta+((index%2)?3:-3));x=cx+(x-cx)*1.22}
   else{[x,y]=polar(230*scale,theta+9);x=cx+(x-cx)*1.35}
  }
  addNode(a.id,x,y,main?queenRadius:compact?(radial?12:11):radial?15:19,colors[a.id]||colors.maid,a.name,'agent',a.id);
  guides.set(a.id,{theta,index});knowledgeIds.set('agent:'+a.id,a.id)
 }
 // An active, persisted step is the only source of inter-agent animation.
 for(const t of activeCourt()){
  for(const step of (Array.isArray(t.steps)?t.steps:[])){
   if(step.status!=='pending'||!nodes.has(step.agent))continue;
   if(t.kind==='literary'){if(step.agent!=='writer')routeEdges.push({from:'writer',to:step.agent,kind:'literary',color:colors[step.agent]||colors.work,task:t,request:step.request_id});continue}
   if(step.agent==='empress'){
    for(const report of t.steps.filter(r=>r.agent!=='empress'&&r.status==='complete'&&nodes.has(r.agent)))routeEdges.push({from:report.agent,to:'empress',task:t,request:step.request_id})
   }else routeEdges.push({from:'empress',to:step.agent,task:t,request:step.request_id})
  }
 }
 for(const a of roster.filter(a=>a.id!=='empress')){
  const active=routeEdges.some(r=>(r.to===a.id||r.from===a.id)&&(r.to==='empress'||r.from==='empress'));
  if(queen&&!active)link(queen.id,a.id,colors[a.id]||colors.maid)
 }
 const taskIds=[...new Set(routeEdges.map(e=>routeId(e.task)))].sort();
 for(const edge of routeEdges)link(edge.from,edge.to,taskIds.length>1?routeColors[taskIds.indexOf(routeId(edge.task))%routeColors.length]:edge.color||colors[edge.from==='empress'?edge.to:edge.from]||colors.work,true,edge.kind||'court',{id:routeId(edge.task),request:edge.request});
 for(const a of roster){
  const owner=nodes.get(a.id),{theta:heading}=guides.get(a.id);
  const defs=[['canon','Канон',[],1],['memory','Память',memoryRecords(a),a.counts.memory+extrasFor(a).length],['lessons','Развитие',a.lessons||[],a.counts.lessons],['work','Работа',a.requests||[],a.counts.requests]];
  for(let i=0;i<defs.length;i++){
   const [kind,label,raw,count]=defs[i],records=raw.slice(0,12),id=a.id+':'+kind;
   const theta=radial?heading+(i-1.5)*branchWidth:heading+45+i*90;
   let bx,by;
   if(radial){[bx,by]=polar(232*scale,theta)}
   else{[bx,by]=polar((compact?40:61)*scale,theta,owner.x,owner.y)}
   addNode(id,bx,by,radial?(compact?3.3:4):compact?4.5:6,colors[kind],label+' · '+count,kind,a.id);
   link(owner.id,id,colors[kind],kind==='work'&&records.some(executing));
   const visible=branchVisible(id),cells=radial?packedCells(kind,theta,branchWidth):null;
   if(radial)sectorGuides.push({agent:a.id,id,kind,theta,width:branchWidth,color:colors[kind],occupied:visible?records.length:0,count,cells,recordIds:visible?records.map(r=>id+':'+r.id):[]});
   if(!visible)continue;
   records.forEach((r,j)=>{
    let px,py;
    if(radial){const cell=cells[j];[px,py]=polar(cell.r*scale,cell.angle)}
    else{const [dx,dy]=polar(((compact?54:76)+Math.floor(j/4)*(compact?7:9))*scale,theta,owner.x,owner.y),[tx,ty]=polar((j%4-1.5)*(compact?7:9)*scale,theta+90,dx,dy);px=tx;py=ty}
    px=Math.max(9,Math.min(b.w-9,px));py=Math.max(9,Math.min(b.h-9,py));
    const recKind=r.knowledgeKind?'knowledge-record':kind==='memory'?'memory-record':kind==='lessons'?'lesson-record':'request-record';
    const color=kind==='work'&&r.status==='unknown'?'#dca367':colors[kind],recId=id+':'+r.id;
    addNode(recId,px,py,compact&&!radial?(kind==='work'&&executing(r)?2:1.8):compact?(kind==='work'&&executing(r)?2.4:2.1):kind==='work'&&executing(r)?2.6:2.2,color,({memory:'Запись',lessons:'Урок',work:'Запрос'}[kind]||'Запись')+' № '+String(r.id).slice(0,8),recKind,a.id,r);
    link(id,recId,color,kind==='work'&&executing(r));
    knowledgeIds.set(r.knowledgeKind?r.id:({memory:'memory:',lessons:'lesson:',work:'request:'}[kind])+r.id,recId)
   })
  }
 }
 // Source-backed links, not guessed similarities: show only endpoints actually on this view.
 if(Array.isArray(atlas.knowledge_graph?.links))for(const e of atlas.knowledge_graph.links){
  const from=knowledgeIds.get(e.source),to=knowledgeIds.get(e.target);
  if(!from||!to||from===to||!['evidence','published','adopted'].includes(e.kind))continue;
  if(!edges.some(k=>k.a===from&&k.b===to))link(from,to,colors.memory,false,'knowledge')
 }
}
function outerCapacity(s){return s.width<10?4:12}
function outerRecord(s,j){return s.width<10?{r:299+Math.floor(j/2)*12,angle:s.theta+(j%2-.5)*3.6}:{r:299+Math.floor(j/4)*11,angle:s.theta+(j%4-1.5)*Math.min(3.1,s.width/4)}}
function drawGraph(){
 buildNodes();const oldIds=previousNodeIds;previousNodeIds=new Set(nodes.keys());map.replaceChildren();
 const accessibleLabel=n=>n.kind==='agent'?n.label:(nodes.get(n.agentId)?.label||n.agentId)+' · '+n.label;
 const defs=svg('defs',{},map);
 const filter=svg('filter',{id:'halo',x:'-150%',y:'-150%',width:'400%',height:'400%'},defs);
 svg('feGaussianBlur',{stdDeviation:Math.max(.1,prefs.glow/14)},filter);
 const centralGlow=svg('radialGradient',{id:'central-glow'},defs);svg('stop',{offset:'0%', 'stop-color':colors.empress,'stop-opacity':String(prefs.glow/460)},centralGlow);svg('stop',{offset:'60%', 'stop-color':colors.empress,'stop-opacity':String(prefs.glow/290)},centralGlow);svg('stop',{offset:'100%', 'stop-color':colors.empress,'stop-opacity':'0'},centralGlow);
 const bg=svg('g',{'aria-hidden':'true',class:'starfield'},map);
 let seed=488;const random=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296};
 for(let i=0;prefs.stars&&i<190;i++){const b=base(),x=random()*b.w,y=random()*b.h,r=.3+random()*.8;svg('circle',{cx:x,cy:y,r,fill:'#c8b9a2',opacity:.1+random()*.25},bg)}
 const guides=svg('g',{'aria-hidden':'true',class:'orbital-guides',visibility:prefs.rings?'visible':'hidden'},map),b=base(),cx=b.w/2,cy=b.h/2;
 const compact=atlas.agents.length>6,radial=prefs.layout==='sectors',scale=prefs.spacing/100,polar=(r,a)=>[cx+Math.cos(a*Math.PI/180)*r*scale,cy+Math.sin(a*Math.PI/180)*r*scale];
 const arc=(r,from,to)=>{const a=polar(r,from),b=polar(r,to);return 'M '+a[0]+' '+a[1]+' A '+(r*scale)+' '+(r*scale)+' 0 0 1 '+b[0]+' '+b[1]};
 // Empty slots are a faint visual scaffolding, never clickable data or graph counts.
 const ringRadii=radial?[[40,.22,''],[94,.19,''],[compact?268:278,.13,''],[315,.09,''],[333,.17,'']]:[[94,.29,''],[185,.22,''],[260,.14,'3 9'],[325,.11,''],[369,.09,'']];
 for(const [r,opacity,dash] of ringRadii)svg('circle',{cx,cy,r:r*scale,fill:'none',stroke:'#9baeb7','stroke-width':.8,opacity,'stroke-dasharray':dash},guides);
 if(radial){
  for(const s of sectorGuides){
   // Compact inner wedge reference grid. No decorative point can enter graph counts.
   if(prefs.slots){
    for(let i=0;i<s.cells.length;i++){
     if(i<s.occupied)continue;
     const cell=s.cells[i],[x,y]=polar(cell.r,cell.angle);
     svg('circle',{cx:x,cy:y,r:1.55,fill:s.color,opacity:.22,class:'empty-slot'},guides)
    }
    // Three narrow rows of real positions; the central shortcut remains separate.
    for(let i=0;i<outerCapacity(s);i++){
     if(i<s.occupied)continue;
     const pos=outerRecord(s,i),[x,y]=polar(pos.r,pos.angle);
     svg('circle',{cx:x,cy:y,r:3.2,fill:'none',stroke:s.color,'stroke-width':.7,opacity:.25,class:'empty-slot'},guides)
    }
   }
  }
  // The actual outer ring shortcuts are added below the edges; all other circles
  // are unclickable placeholders for future records.
 }else{
  for(const n of nodes.values()){
   if(!['canon','memory','lessons','work'].includes(n.kind))continue;
   const owner=nodes.get(n.agentId),r=Math.hypot(n.x-owner.x,n.y-owner.y),theta=Math.atan2(n.y-owner.y,n.x-owner.x);
   if(prefs.layout==='hex'){
     const points=Array.from({length:6},(_,i)=>(n.x+(compact?17:29)*Math.cos(i*Math.PI/3))+','+(n.y+(compact?17:29)*Math.sin(i*Math.PI/3))).join(' ');
     svg('polygon',{points,stroke:n.color,'stroke-width':.9,fill:n.color,'fill-opacity':.035,opacity:.4},guides)
   }else if(prefs.layout==='circles')svg('circle',{cx:n.x,cy:n.y,r:compact?16:27,stroke:n.color,'stroke-width':.9,fill:'none',opacity:.28},guides);
   else{const a=theta-.135,d=theta+.135;svg('path',{d:'M '+(owner.x+r*Math.cos(a))+' '+(owner.y+r*Math.sin(a))+' A '+r+' '+r+' 0 0 1 '+(owner.x+r*Math.cos(d))+' '+(owner.y+r*Math.sin(d)),stroke:n.color,'stroke-width':2,fill:'none',opacity:.3},guides)}
  }
 }
 const links=svg('g',{'aria-hidden':'true'},map);
 const routePairs=new Map();
 for(const e of edges.filter(e=>e.task)){const k=[e.a,e.b].sort().join('|');if(!routePairs.has(k))routePairs.set(k,[]);routePairs.get(k).push(e)}
 for(const group of routePairs.values())group.sort((x,y)=>x.task.id.localeCompare(y.task.id)||x.a.localeCompare(y.a)||String(x.task.request).localeCompare(String(y.task.request)));
 for(const e of edges){const a=nodes.get(e.a),b=nodes.get(e.b);if(!a||!b)continue;const mx=(a.x+b.x)/2,my=(a.y+b.y)/2;
  const group=e.task?routePairs.get([e.a,e.b].sort().join('|')):null,offset=group?(group.indexOf(e)-(group.length-1)/2)*25:0;
  const magnitude=Math.hypot(b.x-a.x,b.y-a.y)||1,sign=e.a<e.b?1:-1;
  const d='M '+a.x+' '+a.y+' Q '+(mx+(b.y-a.y)*.07+(b.y-a.y)/magnitude*offset*sign)+' '+(my-(b.x-a.x)*.07-(b.x-a.x)/magnitude*offset*sign)+' '+b.x+' '+b.y;
  const attrs={d,stroke:e.color,fill:'none','data-from':e.a,'data-to':e.b,'data-route':e.kind};
  if(e.task){attrs['data-task-id']=e.task.id;attrs['data-request-id']=e.task.request||''}
  const path=svg('path',{...attrs,class:e.task?'graph-link court-route':'graph-link',opacity:(e.task?0.88:prefs.layout==='sectors'?.17:1)*prefs.links/100},links);
  if(e.task)svg('title',{},path).textContent=routeLabel(e.task)+' · '+a.label+' → '+b.label;
  if(e.active&&prefs.motion>0&&prefs.links>0)svg('path',{...attrs,class:'graph-flow'},links).style.animationDuration=(140/prefs.motion)+'s'
 }
 if(radial){
  const shortcuts=svg('g',{class:'outer-shortcuts','aria-label':'Внешние значки разделов'},map);
  for(const s of sectorGuides){
   const positions=[{id:s.id,r:333,angle:s.theta},...s.recordIds.slice(0,outerCapacity(s)).map((id,j)=>({id,...outerRecord(s,j)}))];
   for(const pos of positions){
    const n=nodes.get(pos.id);if(!n)continue;const [x,y]=polar(pos.r,pos.angle);
    const g=svg('g',{'data-shortcut':pos.id,class:'outer-shortcut',role:'button',tabindex:'0','aria-label':accessibleLabel(n)},shortcuts);
    svg('title',{},g).textContent=accessibleLabel(n);
    svg('circle',{cx:x,cy:y,r:pos.id===s.id?8:3.5,fill:colors.bg,stroke:s.color,'stroke-width':1.2},g);
    const t=svg('text',{x,y:y+3.2,'text-anchor':'middle',fill:s.color,class:'outer-symbol'},g);
    t.textContent=pos.id===s.id?({canon:'◇',memory:'▤',lessons:'↑',work:'◉'}[s.kind]):'';
    const open=()=>{selected=pos.id;setInspector(true);inspect();markLinks(pos.id)};
    g.addEventListener('click',open);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open()}});
    g.addEventListener('pointerenter',()=>markLinks(pos.id));g.addEventListener('pointerleave',()=>markLinks(inspectorOpen?selected:null))
   }
  }
 }
 for(const n of nodes.values()){
  const main=n.id==='empress',big=n.kind==='agent',branch=['canon','memory','lessons','work'].includes(n.kind);
  const g=svg('g',{'data-node':n.id,tabindex:'0',role:'button','aria-label':accessibleLabel(n),class:'graph-node'+(selected===n.id?' selected':'')+(!oldIds.has(n.id)?' newborn':'')},map);
  svg('title',{},g).textContent=big?n.label+' · открыть личный чат':accessibleLabel(n);
  svg('circle',{cx:n.x,cy:n.y,r:big?Math.max(n.r*1.15,compact?13:17):branch?Math.max(n.r*1.3,compact?6:9):Math.max(n.r,compact?2.5:3.1),fill:'transparent'},g);
  if((big||branch)&&(!radial||main)&&(!compact||big)){svg('circle',{cx:n.x,cy:n.y,r:n.r+(big?9:5),stroke:n.color,'stroke-width':'.7',opacity:'.45',fill:'none'},g);svg('circle',{cx:n.x,cy:n.y,r:n.r+(big?16:9),stroke:n.color,'stroke-width':'.5',opacity:'.16',fill:'none','stroke-dasharray':'3 7'},g)}
  if(main&&!radial)svg('circle',{cx:n.x,cy:n.y,r:n.r*2.15,fill:'url(#central-glow)'},g);else if(!radial||(!branch&&!main))svg('circle',{cx:n.x,cy:n.y,r:n.r*1.6,fill:n.color,opacity:(big?.35:.32)*prefs.glow/55,filter:'url(#halo)'},g);
  if(big&&!radial&&!compact){for(let i=0;i<8;i++){const t=i*Math.PI/4;svg('line',{x1:n.x+Math.cos(t)*(n.r+4),y1:n.y+Math.sin(t)*(n.r+4),x2:n.x+Math.cos(t)*(n.r+25),y2:n.y+Math.sin(t)*(n.r+25),stroke:n.color,opacity:i%2?.2:.48,'stroke-width':i%2?.6:1},g)}}
  svg('circle',{cx:n.x,cy:n.y,r:n.r,fill:'#18131b',stroke:n.color,'stroke-width':big?1.7:1.1,class:'node-outline'},g);
  svg('circle',{cx:n.x,cy:n.y,r:big?n.r*.63:n.r*.62,fill:main?'#09141a':radial&&branch?'#0c1820':n.color,opacity:'.9'},g);
  if(main){
   const c=svg('g',{transform:'translate('+n.x+' '+n.y+')',class:'crownmark',fill:'none',stroke:n.color,'stroke-width':2,'stroke-linecap':'round','stroke-linejoin':'round'},g);
   const k=n.r/63;
   svg('path',{d:'M -28 19 L -34 -13 L -17 -2 L 0 -29 L 17 -2 L 34 -13 L 28 19 Z M -28 26 H 28',transform:'scale('+k+')'},c);
   svg('path',{d:'M 0 -12 L 7 -3 L 0 7 L -7 -3 Z',transform:'scale('+k+')',fill:n.color},c);
   for(const [x,y] of [[-34,-13],[0,-29],[34,-13]])svg('circle',{cx:x*k,cy:y*k,r:2.5,fill:n.color},c);
  }else if(big){const sig=svg('text',{x:n.x,y:n.y+4,'text-anchor':'middle',class:'core-symbol',fill:colors.bg},g);sig.textContent=COURT_SYMBOLS[n.id]||'◇'}
  if((big||branch&&!compact)&&prefs.labels){const t=svg('text',{x:n.x,y:n.y+n.r+(compact?12:radial?14:24),'text-anchor':'middle',fill:n.color,class:main?'queen-label':'radial-label'},g);t.textContent=branch?({canon:'Канон',memory:'Память',lessons:'Рост',work:'Работа'}[n.kind]+' · '+(Number(n.label.split(' · ').at(-1))>=100?'99+':n.label.split(' · ').at(-1))):n.label}
  const choose=()=>{if(big){showView('chat',n.agentId);return}selected=n.id;setInspector(true);map.querySelectorAll('[data-node]').forEach(x=>x.classList.toggle('selected',x.dataset.node===selected));document.querySelectorAll('[data-branch]').forEach(x=>x.classList.toggle('active',x.dataset.branch===selected));inspect();markLinks(n.id);};
  g.addEventListener('pointerenter',()=>markLinks(n.id));g.addEventListener('pointerleave',()=>markLinks(inspectorOpen?selected:null));g.addEventListener('click',choose);if(big)g.addEventListener('contextmenu',e=>{e.preventDefault();selected=n.id;setInspector(true);inspect()});g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose()}});
 }
 const counts=atlas.agents.reduce((acc,a)=>({memory:acc.memory+a.counts.memory,lessons:acc.lessons+a.counts.lessons,requests:acc.requests+a.counts.requests,pending:acc.pending+a.counts.pending}),{memory:0,lessons:0,requests:0,pending:0});
 $('graphstats').textContent=nodes.size+' узлов · '+edges.length+' связей · '+runningCount(counts)+' в работе';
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
const growthCache=new Map(),growthInflight=new Map();
const evidenceLabels={provenance:'Подтверждённое основание',source:'Источник',evidence:'Доказательство',version:'Версия',published:'Опубликовано',adopted:'Освоено',scope:'Область знания',evaluated_skill_evidence:'Оценённая работа',common_evaluated_source:'Общий оценённый источник',evaluated_skill_of:'Навык агента',lesson_evidence:'Источник урока'};
function addGrowth(body,a){
 const host=el('section','inspectentry atlas-growth');host.dataset.agent=a.id;body.append(host);
 const evidence=el('details','atlas-growth-details');evidence.append(el('summary','','Связи с источниками'));body.append(evidence);
 evidence.addEventListener('toggle',async()=>{if(!evidence.open||evidence.dataset.loaded)return;evidence.dataset.loaded='1';const output=el('div','atlas-evidence-list');evidence.append(output);try{const data=await api('court-knowledge-state',{agent:a.id}),graph=data.graph||{},byId=new Map((graph.nodes||[]).map(n=>[n.id,n]));const links=(graph.links||[]).filter(l=>byId.has(l.source)&&byId.has(l.target));if(!links.length)output.append(el('p','muted','Нет подтверждённых связей.'));for(const link of links.slice(0,20)){const source=byId.get(link.source),target=byId.get(link.target);const line=el('p','',String(source.label||source.kind)+(source.active===false?' (история)':'')+' → '+String(target.label||target.kind)+(target.active===false?' (история)':''));line.dataset.source=source.id;line.dataset.target=target.id;line.title=evidenceLabels[link.kind]||link.kind;output.append(line)}}catch(e){delete evidence.dataset.loaded;output.remove();evidence.append(el('p','muted','Связи пока недоступны.'))}});
 const render=data=>{
  if(!host.isConnected)return;
  host.replaceChildren(el('strong','','Развитие · подтверждённые результаты'));
  const timeline=Array.isArray(data.timeline)?data.timeline:[],history=Array.isArray(data.history)?data.history:[],skills=Array.isArray(data.skills)?data.skills:[];
  const sums=timeline.reduce((acc,r)=>({completed:acc.completed+(Number(r.completed)||0),evaluated:acc.evaluated+(Number(r.evaluated)||0),helped:acc.helped+(Number(r.helped)||0),failed:acc.failed+(Number(r.failed)||0)}),{completed:0,evaluated:0,helped:0,failed:0});
  host.append(el('p','atlas-growth-summary','За дни с датой: '+sums.completed+' завершено · '+sums.evaluated+' оценено'));
  if(!sums.evaluated)host.append(el('p','muted','Нет подтверждённых оценок.'));
  else host.append(el('p','atlas-outcome-summary',sums.helped+' помогло · '+sums.failed+' не помогло'));
  const dated=timeline.filter(r=>typeof r.date==='string').slice().sort((x,y)=>x.date.localeCompare(y.date)).slice(-7);
  const max=Math.max(1,...dated.map(r=>Math.max(Number(r.completed)||0,Number(r.evaluated)||0)));
  if(dated.length){
   const chart=el('div','atlas-growth-chart');chart.setAttribute('aria-label','Последние дни · масштаб '+max+' завершённых или оценённых задач');
   chart.append(el('p','atlas-chart-legend','Работа / оценка · UTC · шкала до '+max));
   for(const date of dated){const row=el('div','atlas-growth-row'),label=el('span','',date.date);row.append(label);
    for(const key of ['completed','evaluated']){const bar=el('progress','atlas-growth-'+key);bar.max=max;bar.value=Math.max(0,Number(date[key])||0);bar.setAttribute('aria-label',(key==='completed'?'Завершено':'Оценено')+' '+date.date+': '+bar.value);row.append(bar)}
    row.append(el('span','',Number(date.completed||0)+' / '+Number(date.evaluated||0)));chart.append(row)
   }host.append(chart)
  }
  if(skills.length){
   const details=el('details','atlas-growth-details');details.append(el('summary','','Навыки · '+skills.length));
   for(const skill of skills.slice(0,12))details.append(el('p','',String(skill.title||skill.id)+' · '+(skill.status==='evaluated'?(Number(skill.evaluated)||0)+' оценок': 'Пока не оценён')));
   host.append(details)
  }
  if(history.length){
   const details=el('details','atlas-growth-details');details.append(el('summary','','История результатов · '+history.length));
   for(const r of history.slice(0,12)){const label=String(r.request_id||'').slice(0,8);details.append(el('p','atlas-history-row',atlasDate(r.created||r.completed_at)+' · '+label+' · '+statusText(r.status)+(r.lesson_outcome==='helped'?' · Помогло':r.lesson_outcome==='failed'?' · Не помогло':'')))}
   host.append(details)
  }
 };
 const cached=growthCache.get(a.id);
 if(cached){render(cached.data);if(Date.now()-cached.time<12000)return}else host.append(el('p','muted','Загружаем подтверждённые результаты…'));
 let pending=growthInflight.get(a.id);
 if(!pending){
  pending=api('court-growth',{agent:a.id}).then(data=>{growthCache.set(a.id,{data,time:Date.now()});return data}).finally(()=>growthInflight.delete(a.id));growthInflight.set(a.id,pending)
 }
 pending.then(render).catch(()=>{if(host.isConnected&&!cached)host.replaceChildren(el('strong','','Развитие'),el('p','muted','Данные пока недоступны.'))})
}
function inspect(){
 if(!atlas||!inspectorOpen)return;const n=nodes.get(selected)||nodes.get('empress'),body=$('inspectbody');body.replaceChildren();
 const a=atlas.agents.find(x=>x.id===n.agentId);
 $('inspecttitle').textContent=n.kind==='court'?'Императорский двор':n.kind==='agent'?a.name:n.label;
 $('inspectdesc').textContent=n.kind==='court'?atlas.agents.length+' независимых ядер. Движение показывает фактические выполняющиеся поручения.':a.role+' · '+a.name;
 function entry(title,desc,action){const d=el('div','inspectentry');d.append(el('strong','',title),el('p','',desc));if(action)d.append(action);body.append(d)}
 const openChat=()=>showView('chat',a.id);
 const openRecord=id=>{const branch=id.split(':').slice(0,2).join(':');expandedBranches.add(branch);collapsedBranches.delete(branch);selected=id;drawGraph();inspect()};
 const branchToggle=()=>{if(!['memory','lessons','work'].includes(n.kind))return;const id=n.id;body.append(button(branchVisible(id)?'Свернуть записи на карте':'Раскрыть записи на карте',()=>{if(branchVisible(id)){expandedBranches.delete(id);collapsedBranches.add(id)}else{expandedBranches.add(id);collapsedBranches.delete(id)}drawGraph();inspect()}))};
 function courtEntries(){for(const task of (Array.isArray(atlas.court)?atlas.court:[]).filter(t=>a.id==='empress'||a.id===t.agent||t.steps?.some(x=>x.agent===a.id)).slice(0,6)){
  const steps=Array.isArray(task.steps)?task.steps:[],scope=(a.id==='empress'||a.id===task.agent)?steps:steps.filter(x=>x.agent===a.id);
  const d=el('details','inspectentry'),summary=el('summary','',statusText(task.status)+' · '+routeLabel(task));d.append(summary);
  for(const step of scope){const role=atlas.agents.find(x=>x.id===step.agent)?.name||step.agent;d.append(el('strong','',role+' · '+statusText(step.status)));if(step.started)d.append(el('p','',atlasDate(step.started)))}

  body.append(d)
 }}
 if(n.kind==='court'){
  for(const a of atlas.agents)entry(a.name,a.description,button('Открыть ядро',()=>{selected=a.id;drawGraph();inspect()}));
 }else if(n.kind==='agent'){
  entry('Личная память',a.counts.memory+' подтверждённых записей');entry('Развитие',a.counts.lessons+' уроков из реальных результатов');entry('Работа',a.counts.complete+' завершено · '+a.counts.pending+' выполняется · '+a.counts.unknown+' не подтверждено');
  addGrowth(body,a);
  if(a.id==='empress')entry('Совет','Императрица собирает результаты поручений и формирует итог.');
  courtEntries();
  body.append(button('Открыть личный чат ↗',openChat,'gold'));
  if(typeof window.openCourtTools==='function')body.append(button('Знания и инструменты',()=>window.openCourtTools(a.id)));
 }else if(n.kind==='canon'){entry('Защищённый характер',a.description);entry('Развитие без подмены личности','Уроки не переписывают канон.');body.append(button('Личный чат',openChat))}
 else if(n.kind==='memory'){
  if(!memoryRecords(a).length)entry('Пока пусто','Добавь запись в личном чате — она сразу появится на карте.');
  for(const r of memoryRecords(a))entry(short(r.text,46),r.knowledgeKind==='document'?'Локальный документ':r.knowledgeKind==='shared'?'Общий опыт':'Личная запись',button('Показать',()=>openRecord(a.id+':memory:'+r.id)));
  branchToggle();body.append(button('Открыть память',openChat,'gold'))
 }else if(n.kind==='knowledge-record'){entry(n.record.knowledgeKind==='document'?'Локальный документ':'Опубликованный опыт',n.record.text);if(typeof window.openCourtTools==='function')body.append(button('Открыть библиотеку',()=>window.openCourtTools(a.id),'gold'))}
 else if(n.kind==='memory-record'){entry('Личная запись',n.record.text);body.append(button('Редактировать в чате',openChat))}
 else if(n.kind==='lessons'){
  if(!a.lessons.length)entry('Пока нет подтверждённых уроков','Открой завершённый запрос в ветви «Работа», оцени результат и сохрани урок.');
  for(const r of a.lessons)entry(r.outcome==='helped'?'Удачный подход':'Неудачный подход',short(r.text,90),button('Показать',()=>openRecord(a.id+':lessons:'+r.id)));branchToggle();
 }else if(n.kind==='lesson-record'){
  entry(n.record.outcome==='helped'?'Помогло':'Не помогло',n.record.text);
  if(['helped','failed'].includes(n.record.outcome))body.append(button('Поделиться с двором',async()=>{try{if(!window.shareScopedLesson)throw Error('Выбор получателей недоступен');if(!await window.shareScopedLesson(a.id,n.record.id))return;entry('Опыт передан','Урок доступен только выбранным придворным.');window.dispatchEvent(new Event('atlas-update'))}catch(e){entry('Ошибка',e.message)}}));
  body.append(button('Отменить урок',async()=>{if(!confirm('Отменить сохранённый урок?'))return;try{atlas=await api('delete-lesson',{agent:a.id,id:n.record.id});signature='';selected=a.id+':lessons';renderAtlas()}catch(e){entry('Ошибка',e.message)}}))
 }else if(n.kind==='work'){
  if(!a.requests.length)entry('Пока нет поручений','Запросы к модели появятся здесь после отправки.');
  for(const r of a.requests)entry(short(r.question,48),statusText(r.status),button('Подробности',()=>openRecord(a.id+':work:'+r.id)));branchToggle();courtEntries();
 }else if(n.kind==='request-record'){
  const r=n.record;entry(statusText(r.status),r.question);if(r.error)entry('Причина',r.error);
  if(r.status==='complete'){
   const existing=a.lessons.find(x=>x.request_id===r.id);
   const form=el('form','lessonform'),label=el('label','','Результат'),select=el('select');select.append(new Option('Помогло','helped'),new Option('Не помогло','failed'));select.value=existing?.outcome||'helped';label.append(select);const t=el('textarea');t.placeholder='Какой урок стоит сохранить?';t.maxLength=2000;t.rows=4;t.required=true;t.value=existing?.text||'';const submit=el('button','gold','Сохранить урок');submit.type='submit';const msg=el('p','muted');form.append(label,t,submit,msg);form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{atlas=await api('save-lesson',{agent:a.id,request_id:r.id,outcome:select.value,text:t.value});signature='';selected=a.id+':lessons';renderAtlas()}catch(e){msg.textContent=e.message;submit.disabled=false}};body.append(form)
  }
 }
}
function statusText(s){return {complete:'Завершено',pending:'В работе',unknown:'Результат неизвестен',queued:'В очереди',cancelled:'Отменено'}[s]||s}
function renderAtlas(){const sig=JSON.stringify(atlas);if(sig===signature)return;signature=sig;growthCache.clear();drawGraph();if(!nodes.has(selected))selected='empress';inspect()}
async function refreshAtlas(){const seq=++refreshSeq;try{const data=await api('atlas');if(seq!==refreshSeq)return;atlas=data;renderAtlas()}catch(e){$('graphstats').textContent=e.message}}
window.addEventListener('atlas-update',()=>{growthCache.clear();refreshAtlas()});
setInterval(()=>{if(view==='atlas'&&!document.hidden)refreshAtlas()},1800);
applyBox();api('map-settings').then(v=>{savedPrefs=v;prefs={...v};settingsLoaded=true;applyPrefs()}).catch(()=>{});refreshAtlas();
