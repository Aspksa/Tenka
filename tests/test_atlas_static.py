"""Exercise the map's real layout functions against dense, synthetic local rows."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('node'), 'Node.js required to execute map layout')
class AtlasGeometryTests(unittest.TestCase):
    def test_six_and_twelve_agent_geometry_and_real_routes(self):
        path = Path(__file__).resolve().parents[1] / 'web' / 'atlas.js'
        script = r"""
const assert=require('node:assert/strict'), fs=require('node:fs');
const source=fs.readFileSync(process.argv[1],'utf8');
const base=()=>({x:0,y:0,w:1200,h:780});
const ids=['empress','maid','guard','librarian','scout','advisor','chronicler','writer','mentor','tester','chancellor','engineer'];
const colors=Object.fromEntries([...ids,'memory','canon','lessons','work'].map(id=>[id,'#acf']));
let prefs={records:true,spacing:100,node_size:140,layout:'sectors'},nodes,edges,sectorGuides;
const branchVisible=()=>prefs.records;
const rows=(agent,kind)=>Array.from({length:12},(_,i)=>({id:kind+':'+agent+':'+i,text:'Память',question:'Запрос',status:'complete'}));
const allAgents=ids.map(id=>({id,name:id,counts:{memory:12,lessons:12,requests:12,pending:0},memory:rows(id,'mem'),lessons:rows(id,'lesson'),requests:rows(id,'req')}));const atlas={agents:allAgents};
const extrasFor=()=>[];const memoryRecords=a=>a.memory;
const short=(s,n)=>s.slice(0,n);
// Reuse node creation and edge creation directly, together with the actual layout.
eval(source.slice(source.indexOf('const addNode='),source.indexOf('const short='))+
source.slice(source.indexOf('function packedCells('),source.indexOf('function outerRecord(')) + `
for(const size of [6,12]){atlas.agents=allAgents.slice(0,size);
for(const layout of ['sectors','circles','hex','network','grid','classic']) for(const spacing of [80,100,115]){
  prefs={...prefs,layout,spacing};buildNodes();
  assert.equal(nodes.size,size+size*4+size*3*12);
  assert.equal([...nodes.values()].filter(n=>n.kind==='agent').length,size);
  assert(edges.every(e=>nodes.has(e.a)&&nodes.has(e.b)));
  const vals=[...nodes.values()];
  for(let i=0;i<vals.length;i++)for(let j=i+1;j<vals.length;j++){
    const a=vals[i],b=vals[j],d=Math.hypot(a.x-b.x,a.y-b.y);
    assert(d+.001>=a.r+b.r,layout+' '+spacing+' '+a.id+' / '+b.id);
  }
}}
prefs.records=false;buildNodes();assert.equal(nodes.size,60);
atlas.court=[{id:'one',status:'pending',steps:[{agent:'guard',status:'pending',request_id:'one:guard'}, {agent:'scout',status:'queued',request_id:'one:scout'},{agent:'empress',status:'queued',request_id:'one'}]}];
buildNodes();assert.deepEqual(edges.filter(e=>e.kind==='court').map(e=>[e.a,e.b,e.active]),[['empress','guard',true]]);
atlas.court[0].steps[0].status='complete'; atlas.court[0].steps[1].status='complete'; atlas.court[0].steps[2].status='pending';
buildNodes();assert.deepEqual(edges.filter(e=>e.kind==='court').map(e=>[e.a,e.b,e.active]),[['guard','empress',true],['scout','empress',true]]);
atlas.court[0].status='complete';buildNodes();assert.equal(edges.filter(e=>e.kind==='court').length,0);
`)
"""
        result = subprocess.run([shutil.which('node'), '-e', script, str(path)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
