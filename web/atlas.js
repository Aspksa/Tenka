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
let colors={...PALETTES.ocean};
const ringdialog=$('ringdialog');
$('ringexpand').onclick=()=>{prefs.records=true;settingsControls();applyPrefs()};
$('ringcollapse').onclick=()=>{prefs.records=false;settingsControls();applyPrefs()};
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
 colors={...PALETTES[prefs.palette]};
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
  const row=el('label','ringswitch'),input=el('input');input.type='checkbox';input.id='ring-'+k;input.checked=prefs[k];input.onchange=()=>{prefs[k]=input.checked;applyPrefs()};row.append(input,el('span','',label));$('ringtoggles').append(row)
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
const link=(a,b,color,active=false)=>edges.push({a,b,color,active});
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
function packedCells(kind,theta){
 // Two or three narrow radial columns of slots, varied depth by branch.
 // They are empty positions, not invented data. Real records occupy the first positions.
 const spec={canon:[5,6],memory:[8,11],lessons:[6,8],work:[7,9]}[kind], [cols,rows]=spec;
 const pts=[];
 for(let row=0;row<rows;row++){
  for(let col=0;col<cols;col++){
   let step=(col-(cols-1)/2)*3.1;
   if(cols>=6)step+=(col<cols/2?-1.8:1.8); // visual gap between narrow packs
   pts.push({r:130+row*7.4,angle:theta+step})
  }
 }
 return pts
}

function buildNodes(){
 nodes=new Map();edges=[];sectorGuides=[];
 const b=base(),cx=b.w/2,cy=b.h/2,scale=prefs.spacing/100,mode=prefs.layout;
 const polar=(r,a,ox=cx,oy=cy)=>[ox+Math.cos(a*Math.PI/180)*r,oy+Math.sin(a*Math.PI/180)*r];
 const queen=atlas.agents.find(a=>a.id==='empress'),maid=atlas.agents.find(a=>a.id==='maid');
 const radial=mode==='sectors',queenRadius=radial?32:58;
 const root=addNode(queen.id,cx,cy,queenRadius,colors.empress,'Тэнка','agent',queen.id);
 let mpos=radial?polar(310*scale,90):mode==='circles'?[cx,cy+200*scale]:mode==='hex'?[cx+255*scale,cy]:mode==='grid'?[cx+255*scale,cy]:mode==='network'?[cx+225*scale,cy+80*scale]:polar(260*scale,0);
 addNode(maid.id,mpos[0],mpos[1],radial?14:27,colors.maid,maid.name,'agent',maid.id);
 link(root.id,maid.id,colors.maid,false);
 for(const a of atlas.agents){
  const empress=a.id==='empress',owner=nodes.get(a.id);
  const defs=[['canon','Канон',[],1],['memory','Память',a.memory,a.counts.memory],['lessons','Развитие',a.lessons,a.counts.lessons],['work','Работа',a.requests,a.counts.requests]];
  const angles=radial?(empress?[-157.5,-112.5,-67.5,-22.5]:[22.5,67.5,112.5,157.5]):empress?[-135,-45,45,135]:[-62,-23,23,62];
  for(let i=0;i<defs.length;i++){
   const [kind,label,records,count]=defs[i],id=a.id+':'+kind,theta=angles[i];
   let bx,by,dist=(empress?185:142)*scale;
   if(radial){[bx,by]=polar(232*scale,theta)}
   else if(mode==='hex'){[bx,by]=polar((empress?155:118)*scale,empress?[-140,-70,140,70][i]:[-70,-25,25,70][i],owner.x,owner.y)}
   else if(mode==='grid'){bx=owner.x+(i%2===0?-1:1)*105*scale;by=owner.y+(i<2?-1:1)*145*scale}
   else if(mode==='circles'){[bx,by]=polar((empress?135:98)*scale,empress?[-150,-90,-30,180][i]:[30,75,105,150][i],owner.x,owner.y)}
   else if(mode==='network'){[bx,by]=polar(dist,theta+(i%2?7:-7),owner.x,owner.y)}
   else{[bx,by]=polar(dist,theta,owner.x,owner.y)}
   addNode(id,bx,by,radial?4:15,colors[kind],label+' · '+count,kind,a.id);
   link(owner.id,id,colors[kind],kind==='work'&&a.counts.pending>0);
   const cells=radial?packedCells(kind,theta):null;
   if(radial)sectorGuides.push({agent:a.id,id,kind,theta,color:colors[kind],occupied:prefs.records?Math.min(records.length,12):0,count,cells,recordIds:prefs.records?records.map(r=>id+':'+r.id):[]});
   if(!prefs.records)continue;
   records.forEach((r,j)=>{
    let px,py;
    if(radial){const cell=cells[j];[px,py]=polar(cell.r*scale,cell.angle)}
    else{const angle=(Math.PI+(j%4+.5)*Math.PI/4),radius=40+Math.floor(j/4)*20;px=bx+Math.cos(angle)*radius;py=by+Math.sin(angle)*radius}
    px=Math.max(15,Math.min(b.w-15,px));py=Math.max(15,Math.min(b.h-15,py));
    const recKind=kind==='memory'?'memory-record':kind==='lessons'?'lesson-record':'request-record';
    const color=kind==='work'&&r.status==='unknown'?'#dca367':colors[kind],recId=id+':'+r.id;
    addNode(recId,px,py,kind==='work'&&r.status==='pending'?7:radial?3.25:4.7,color,short(r.text||r.question||'',24),recKind,a.id,r);
    link(id,recId,color,kind==='work'&&r.status==='pending')
   })
  }
 }
}
function drawGraph(){
 buildNodes();const oldIds=previousNodeIds;previousNodeIds=new Set(nodes.keys());map.replaceChildren();
 const defs=svg('defs',{},map);
 const filter=svg('filter',{id:'halo',x:'-150%',y:'-150%',width:'400%',height:'400%'},defs);
 svg('feGaussianBlur',{stdDeviation:Math.max(.1,prefs.glow/14)},filter);
 const centralGlow=svg('radialGradient',{id:'central-glow'},defs);svg('stop',{offset:'0%', 'stop-color':colors.empress,'stop-opacity':String(prefs.glow/460)},centralGlow);svg('stop',{offset:'60%', 'stop-color':colors.empress,'stop-opacity':String(prefs.glow/290)},centralGlow);svg('stop',{offset:'100%', 'stop-color':colors.empress,'stop-opacity':'0'},centralGlow);
 const bg=svg('g',{'aria-hidden':'true',class:'starfield'},map);
 let seed=488;const random=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296};
 for(let i=0;prefs.stars&&i<190;i++){const b=base(),x=random()*b.w,y=random()*b.h,r=.3+random()*.8;svg('circle',{cx:x,cy:y,r,fill:'#c8b9a2',opacity:.1+random()*.25},bg)}
 const guides=svg('g',{'aria-hidden':'true',class:'orbital-guides',visibility:prefs.rings?'visible':'hidden'},map),b=base(),cx=b.w/2,cy=b.h/2;
 const radial=prefs.layout==='sectors',scale=prefs.spacing/100,polar=(r,a)=>[cx+Math.cos(a*Math.PI/180)*r*scale,cy+Math.sin(a*Math.PI/180)*r*scale];
 const arc=(r,from,to)=>{const a=polar(r,from),b=polar(r,to);return 'M '+a[0]+' '+a[1]+' A '+(r*scale)+' '+(r*scale)+' 0 0 1 '+b[0]+' '+b[1]};
 // Empty slots are a faint visual scaffolding, never clickable data or graph counts.
 const ringRadii=radial?[[40,.22,''],[94,.19,''],[305,.09,''],[347,.17,''],[375,.13,'']]:[[94,.29,''],[185,.22,''],[260,.14,'3 9'],[325,.11,''],[369,.09,'']];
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
    // Outer clusters of outlined positions, visually separate from real icons.
    for(let row=0;row<3;row++){
     for(let col=0;col<8;col++){
      const index=row*8+col;
      if(index===11||index<s.occupied)continue;
      const a=s.theta+(col-3.5)*3.6+(row%2?1.8:0),[x,y]=polar(325+row*16,a);
      svg('circle',{cx:x,cy:y,r:5.7,fill:'none',stroke:s.color,'stroke-width':.8,opacity:.25,class:'empty-slot'},guides);
      svg('circle',{cx:x,cy:y,r:1.05,fill:s.color,opacity:.22,class:'empty-slot'},guides)
     }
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
     const points=Array.from({length:6},(_,i)=>(n.x+61*Math.cos(i*Math.PI/3))+','+(n.y+61*Math.sin(i*Math.PI/3))).join(' ');
     svg('polygon',{points,stroke:n.color,'stroke-width':.9,fill:n.color,'fill-opacity':.035,opacity:.4},guides)
   }else if(prefs.layout==='circles')svg('circle',{cx:n.x,cy:n.y,r:46,stroke:n.color,'stroke-width':.9,fill:'none',opacity:.28},guides);
   else{const a=theta-.135,d=theta+.135;svg('path',{d:'M '+(owner.x+r*Math.cos(a))+' '+(owner.y+r*Math.sin(a))+' A '+r+' '+r+' 0 0 1 '+(owner.x+r*Math.cos(d))+' '+(owner.y+r*Math.sin(d)),stroke:n.color,'stroke-width':2,fill:'none',opacity:.3},guides)}
  }
 }
 const links=svg('g',{'aria-hidden':'true'},map);
 for(const e of edges){const a=nodes.get(e.a),b=nodes.get(e.b);const mx=(a.x+b.x)/2,my=(a.y+b.y)/2;const d='M '+a.x+' '+a.y+' Q '+(mx+(b.y-a.y)*.07)+' '+(my-(b.x-a.x)*.07)+' '+b.x+' '+b.y;
  svg('path',{d,stroke:e.color,class:'graph-link',fill:'none',opacity:(prefs.layout==='sectors'?.17:1)*prefs.links/100,'data-from':e.a,'data-to':e.b},links);
  if(e.active&&prefs.motion>0)svg('path',{d,stroke:e.color,class:'graph-flow',fill:'none','data-from':e.a,'data-to':e.b},links).style.animationDuration=(140/prefs.motion)+'s'
 }
 if(radial){
  const shortcuts=svg('g',{class:'outer-shortcuts','aria-label':'Внешние значки разделов'},map);
  for(const s of sectorGuides){
   const positions=[{id:s.id,r:341,angle:s.theta},...s.recordIds.map((id,j)=>({id,r:325+Math.floor(j/8)*16,angle:s.theta+(j%8-3.5)*3.6}))];
   for(const pos of positions){
    const n=nodes.get(pos.id);if(!n)continue;const [x,y]=polar(pos.r,pos.angle);
    const g=svg('g',{'data-shortcut':pos.id,class:'outer-shortcut',role:'button',tabindex:'0','aria-label':n.label},shortcuts);
    svg('title',{},g).textContent=n.label;
    svg('circle',{cx:x,cy:y,r:9,fill:'#07131c',stroke:s.color,'stroke-width':1.2},g);
    const t=svg('text',{x,y:y+3.2,'text-anchor':'middle',fill:s.color,class:'outer-symbol'},g);
    t.textContent=pos.id===s.id?({canon:'◇',memory:'▤',lessons:'↑',work:'◉'}[s.kind]):'·';
    const open=()=>{selected=pos.id;setInspector(true);inspect();markLinks(pos.id)};
    g.addEventListener('click',open);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open()}});
    g.addEventListener('pointerenter',()=>markLinks(pos.id));g.addEventListener('pointerleave',()=>markLinks(inspectorOpen?selected:null))
   }
  }
 }
 for(const n of nodes.values()){
  const main=n.id==='empress',big=n.kind==='agent',branch=['canon','memory','lessons','work'].includes(n.kind);
  const g=svg('g',{'data-node':n.id,tabindex:'0',role:'button','aria-label':n.label,class:'graph-node'+(selected===n.id?' selected':'')+(!oldIds.has(n.id)?' newborn':'')},map);
  svg('title',{},g).textContent=big?n.label+' · открыть личный чат':n.label;
  svg('circle',{cx:n.x,cy:n.y,r:Math.max(n.r*1.6,20),fill:'transparent'},g);
  if((big||branch)&&(!radial||main)){svg('circle',{cx:n.x,cy:n.y,r:n.r+10,stroke:n.color,'stroke-width':'.7',opacity:'.45',fill:'none'},g);svg('circle',{cx:n.x,cy:n.y,r:n.r+20,stroke:n.color,'stroke-width':'.5',opacity:'.16',fill:'none','stroke-dasharray':'3 7'},g)}
  if(main&&!radial)svg('circle',{cx:n.x,cy:n.y,r:n.r*2.15,fill:'url(#central-glow)'},g);else if(!radial||(!branch&&!main))svg('circle',{cx:n.x,cy:n.y,r:n.r*1.6,fill:n.color,opacity:(big?.35:.32)*prefs.glow/55,filter:'url(#halo)'},g);
  if(big&&!radial){for(let i=0;i<8;i++){const t=i*Math.PI/4;svg('line',{x1:n.x+Math.cos(t)*(n.r+4),y1:n.y+Math.sin(t)*(n.r+4),x2:n.x+Math.cos(t)*(n.r+25),y2:n.y+Math.sin(t)*(n.r+25),stroke:n.color,opacity:i%2?.2:.48,'stroke-width':i%2?.6:1},g)}}
  svg('circle',{cx:n.x,cy:n.y,r:n.r,fill:'#18131b',stroke:n.color,'stroke-width':big?1.7:1.1,class:'node-outline'},g);
  svg('circle',{cx:n.x,cy:n.y,r:big?n.r*.63:n.r*.62,fill:main?'#09141a':radial&&branch?'#0c1820':n.color,opacity:'.9'},g);
  if(main){
   const c=svg('g',{transform:'translate('+n.x+' '+n.y+')',class:'crownmark',fill:'none',stroke:n.color,'stroke-width':2,'stroke-linecap':'round','stroke-linejoin':'round'},g);
   const k=n.r/63;
   svg('path',{d:'M -28 19 L -34 -13 L -17 -2 L 0 -29 L 17 -2 L 34 -13 L 28 19 Z M -28 26 H 28',transform:'scale('+k+')'},c);
   svg('path',{d:'M 0 -12 L 7 -3 L 0 7 L -7 -3 Z',transform:'scale('+k+')',fill:n.color},c);
   for(const [x,y] of [[-34,-13],[0,-29],[34,-13]])svg('circle',{cx:x*k,cy:y*k,r:2.5,fill:n.color},c);
  }else if(big){const sig=svg('text',{x:n.x,y:n.y+5,'text-anchor':'middle',class:'core-symbol',fill:'#22171a'},g);sig.textContent='狐'}
  if((big||branch)&&prefs.labels){const t=svg('text',{x:n.x,y:n.y+n.r+(radial?14:24),'text-anchor':'middle',fill:n.color,class:main?'queen-label':radial?'radial-label':big?'core-label':'branch-label'},g);t.textContent=radial?n.label.toUpperCase():n.label}
  const choose=()=>{if(big){showView('chat',n.agentId);return}selected=n.id;setInspector(true);map.querySelectorAll('[data-node]').forEach(x=>x.classList.toggle('selected',x.dataset.node===selected));document.querySelectorAll('[data-branch]').forEach(x=>x.classList.toggle('active',x.dataset.branch===selected));inspect();markLinks(n.id);};
  g.addEventListener('pointerenter',()=>markLinks(n.id));g.addEventListener('pointerleave',()=>markLinks(inspectorOpen?selected:null));g.addEventListener('click',choose);if(big)g.addEventListener('contextmenu',e=>{e.preventDefault();selected=n.id;setInspector(true);inspect()});g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose()}});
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
 if(!atlas||!inspectorOpen)return;const n=nodes.get(selected)||nodes.get('empress'),body=$('inspectbody');body.replaceChildren();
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
function renderAtlas(){const sig=JSON.stringify(atlas);if(sig===signature)return;signature=sig;drawGraph();if(!nodes.has(selected))selected='empress';inspect()}
async function refreshAtlas(){const seq=++refreshSeq;try{const data=await api('atlas');if(seq!==refreshSeq)return;atlas=data;renderAtlas()}catch(e){$('graphstats').textContent=e.message}}
window.addEventListener('atlas-update',refreshAtlas);
setInterval(()=>{if(view==='atlas'&&!document.hidden)refreshAtlas()},1800);
applyBox();api('map-settings').then(v=>{savedPrefs=v;prefs={...v};settingsLoaded=true;applyPrefs()}).catch(()=>{});refreshAtlas();
