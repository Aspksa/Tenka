import json,tempfile,time,unittest
from pathlib import Path
from server import App
from novel import MAX_CONTEXT

class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['test']
    def complete(self,key,model,messages):self.calls.append(messages);return 'Королева спросила, откуда взялось это блюдо.'

class Tenka15Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.mock=Mock();self.a=App(Path(self.tmp.name)/'db',self.mock);self.a.connect('mock-only');self.a.select('test')
        b=self.a.create_novel('Завтрак','Антон оказался в другом мире.');self.n=b['novel']['id'];self.p=b['parts'][0]['id']
    def tearDown(self):
        for _ in range(100):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM novel_generations WHERE status='pending'").fetchone():break
            time.sleep(.02)
        self.tmp.cleanup()
    def save(self,p,body,intent=''):
        row=self.a.novel_part(self.n,p);return self.a.save_novel_part(self.n,p,row['revision'],row['title'],intent,body,'Кратко: '+body[:100],'')
    def accept(self,p,body):
        r=self.save(p,body);self.a.accept_novel_part(self.n,p,r['revision']);return self.a.novel_part(self.n,p)
    def data(self,p):return json.loads(p['messages'][1]['content'].split('\n',1)[1])
    def finish(self,id):
        for _ in range(200):
            r=self.a.novel_generation(id)
            if r['status']!='pending':return r
            time.sleep(.02)
        self.fail('model mock did not finish')
    def test_auto_contact_without_manual_exposure_and_scene_preview(self):
        q=self.a.world_save(self.n,'character',{'name':'Мирай'})['characters'][0]['id']
        a=self.accept(self.p,'Мирай впервые попробовала блины.')
        # Index is written on acceptance, not only after opening the memory UI.
        with self.a.db() as c:
            count=c.execute("SELECT COUNT(*) FROM novel_auto_items WHERE novel_id=? AND part_id=? AND kind='contact'",(self.n,self.p)).fetchone()[0]
        self.assertGreater(count,0)
        plan=self.a.long_chapter_create(self.n,self.p,target_words=10000,scene_count=20,intent='Знакомство королевы с едой')
        p=plan['part']['id'];self.assertEqual(sum(s['target_words'] for s in plan['scenes']),10000);self.assertEqual(len(plan['scenes']),20)
        self.save(p,'Мирай впервые попробовала блины. Королева впервые попробовала блины.','Блины')
        warnings=self.a.realism_review(self.n,p)['findings'];found=[x for x in warnings if x['kind']=='auto-memory-first-contact'];self.assertEqual(len(found),1);self.assertEqual(found[0]['source']['part_id'],self.p);self.assertIn('Мирай',found[0]['excerpt']);self.assertEqual(found[0]['severity'],'hint')
        # Manual exposure cards remain untouched and pending cue is not canon.
        self.assertFalse(any(r['kind']=='exposure' for r in self.a.realism_state(self.n)['records']))
        v=self.a.novel_preview(self.n,p,'continue','Мирай и блины');d=self.data(v);self.assertEqual(d['long_chapter']['scene']['ordinal'],1);self.assertTrue(any(x['kind']=='contact' for x in d['auto_memory']['hints']));self.assertLessEqual(sum(len(x['content']) for x in v['messages']),MAX_CONTEXT);self.assertEqual(v['call_count'],1);self.assertFalse(self.mock.calls)
        items=self.a.auto_memory_state(self.n,question='блины')['records'];item=next(x for x in items if x['kind']=='contact');self.a.auto_memory_decide(self.n,item['id'],'approve')
        with self.assertRaises(ValueError):self.a.novel_send(v['id'])
        v2=self.a.novel_preview(self.n,p,'continue','Мирай и блины');d2=self.data(v2);self.assertTrue(any(x['id']==item['id'] for x in d2['auto_memory']['confirmed']));self.assertFalse(self.mock.calls)
        self.a.novel_send(v2['id']);r=self.finish(v2['id']);self.assertEqual(r['status'],'complete');self.assertEqual(len(self.mock.calls),1);self.assertEqual(self.mock.calls[0],v2['messages'])
        part=self.a.novel_part(self.n,p);self.assertNotIn('Королева спросила',part['body']);part=self.a.apply_novel_generation(v2['id'],part['revision']);self.assertIn('Королева спросила',part['body'])
        self.a.accept_novel_part(self.n,p,part['revision']);p1=self.a.novel_part(self.n,p);next_state=self.a.long_chapter_next(self.n,p,p1['revision']);p2=next_state['part']['id'];self.assertEqual(next_state['next_scene']['ordinal'],2);self.assertEqual(next_state['progress']['accepted_scenes'],1);self.assertEqual(len(self.mock.calls),1)
        vp=self.a.novel_preview(self.n,p2,'continue','Продолжить');self.assertEqual(self.data(vp)['long_chapter']['scene']['ordinal'],2);self.assertEqual(len(self.mock.calls),1)
    def test_auto_hint_without_any_world_cards(self):
        self.accept(self.p,'Мирай впервые попробовала блины.')
        p=self.a.new_novel_part(self.n,True)['id']
        self.save(p,'Мирай впервые попробовала блины. Королева впервые попробовала блины.','Блины')
        self.assertEqual(self.a.world_state(self.n)['characters'],[])
        state=self.a.auto_memory_state(self.n,question='блины')
        item=next(x for x in state['records'] if x['kind']=='contact')
        self.assertIsNone(item['details']['character_id']);self.assertEqual(item['details']['origin'],'unknown')
        found=[x for x in self.a.realism_review(self.n,p)['findings'] if x['kind']=='auto-memory-first-contact']
        self.assertEqual(len(found),1);self.assertEqual(found[0]['severity'],'hint');self.assertIn('Мирай',found[0]['excerpt']);self.assertEqual(found[0]['source']['part_id'],self.p)
        self.assertFalse(self.mock.calls)

if __name__=='__main__':unittest.main()
