import json,tempfile,time,unittest
from pathlib import Path
from server import App
from novel_auto_memory import MAX_CONTEXT


class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['mock']
    def complete(self,*args):self.calls.append(args);return 'Сцена.'


class AutoMemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db';self.provider=Mock();self.a=App(self.path,self.provider)
    def tearDown(self):self.tmp.cleanup()
    def novel(self,title='Роман'):
        out=self.a.create_novel(title,'Волшебный мир');n=out['novel']['id'];return n,self.a.novel_part(n,out['parts'][0]['id'])
    def accept(self,n,p,body,facts=''):
        p=self.a.save_novel_part(n,p['id'],p['revision'],p['title'],'',body,'Краткое содержание',facts)
        self.a.accept_novel_part(n,p['id'],p['revision'],True);return self.a.novel_part(n,p['id'])
    def character(self,n,name):return self.a.world_save(n,'character',{'name':name})['characters'][-1]['id']
    def concept(self,n,name):return self.a.realism_save(n,'concept',{'name':name,'origin':'earth','description':'Авторское понятие'})
    def context(self,n,p,q=''):
        with self.a.db() as c:return self.a.auto_memory_context(c,self.a._novel(c,n),self.a._part(c,n,p['id']),q)
    def contacts(self,n,p):
        with self.a.db() as c:return self.a.auto_memory_contacts(c,self.a._novel(c,n),self.a._part(c,n,p['id']))
    def item(self,n,kind,part_id=None):
        return next(r for r in self.a.auto_memory_state(n)['records'] if r['kind']==kind and (part_id is None or r['source']['part_id']==part_id))
    def test_acceptance_extraction_and_exact_offsets(self):
        n,p=self.novel();a=self.character(n,'Мирай');self.concept(n,'блины')
        body='  Мирай впервые попробовала блины.\nМирай не знала, как готовить блины.\nМирай подошла к столу.'
        p=self.accept(n,p,body)
        state=self.a.auto_memory_state(n);self.assertEqual(state['index'],{'accepted':1,'indexed':1,'remaining':0})
        contact=self.item(n,'contact');knowledge=self.item(n,'knowledge');self.assertEqual(contact['details']['character_id'],a)
        self.assertEqual(contact['details']['mode'],'tried');self.assertEqual(knowledge['details']['known'],False)
        for r in (contact,knowledge):
            s=r['source'];self.assertEqual(p['body'][s['start']:s['end']],r['excerpt']);self.assertEqual(s['revision'],p['revision']);self.assertEqual(r['status'],'pending')
        self.assertEqual(self.context(n,p,'блины')['hints'],[])
        nxt=self.a.new_novel_part(n,True);ctx=self.context(n,nxt,'Мирай блины');self.assertTrue(any(r['id']==contact['id'] for r in ctx['hints']));self.assertEqual(ctx['confirmed'],[])
        self.a.auto_memory_decide(n,contact['id'],'approve');ctx=self.context(n,nxt,'Мирай блины');approved=next(r for r in ctx['confirmed'] if r['id']==contact['id']);self.assertTrue(approved['annotation_confirmed'])
        self.assertEqual(self.a.world_state(n)['knowledge'],[]);self.assertEqual(self.a.world_state(n)['characters'][0]['id'],a)
        self.assertEqual(self.provider.calls,[])
    def test_no_cards_unresolved_first_contact_without_auto_identity(self):
        n,p=self.novel();p=self.accept(n,p,'Мирай впервые попробовала блины. Она впервые увидела кофе.')
        item=self.item(n,'contact');self.assertIsNone(item['details']['character_id']);self.assertFalse(item['details']['character_known']);self.assertEqual(item['details']['concept'],'блины');self.assertEqual(item['details']['origin'],'unknown')
        self.assertEqual(sum(r['kind']=='contact' for r in self.a.auto_memory_state(n)['records']),1)
        self.a.auto_memory_decide(n,item['id'],'approve');draft=self.a.new_novel_part(n);confirmed=self.context(n,draft,'Мирай блины')['confirmed'][0];self.assertFalse(confirmed['annotation_confirmed']);self.assertEqual(self.a.world_state(n)['characters'],[]);self.assertEqual(self.a.realism_state(n)['records'],[])
    def test_duplicate_group_preserves_sources_and_decisions(self):
        n,p=self.novel();self.character(n,'Мирай');self.concept(n,'блины');p=self.accept(n,p,'Мирай впервые попробовала блины.')
        old=self.item(n,'contact');self.a.auto_memory_decide(n,old['id'],'approve')
        nxt=self.a.new_novel_part(n,True);nxt=self.accept(n,nxt,'Мирай впервые попробовала блины.')
        group=self.item(n,'contact');self.assertEqual(group['source_count'],2);self.assertEqual(group['id'],old['id']);self.assertEqual({s['source']['part_id'] for s in group['sources']},{p['id'],nxt['id']});self.assertEqual({s['status'] for s in group['sources']},{'approved','pending'})
        nextdraft=self.a.new_novel_part(n);ctx=self.context(n,nextdraft,'Мирай блины');self.assertEqual(sum(x['kind']=='contact' for x in ctx['confirmed']),1);self.assertFalse(any(x['kind']=='contact' for x in ctx['hints']))
        self.a.auto_memory_decide(n,old['id'],'dismiss');new=self.item(n,'contact');self.assertNotEqual(new['id'],old['id']);self.assertEqual(new['status'],'pending')
    def test_reopened_source_quarantined_reaccept_requires_new_approval(self):
        n,p=self.novel();self.character(n,'Мирай');self.concept(n,'блины');p=self.accept(n,p,'Мирай впервые попробовала блины.')
        row=self.item(n,'contact');self.a.auto_memory_decide(n,row['id'],'approve')
        self.a.reopen_novel_part(n,p['id'],p['revision']);stale=self.item(n,'contact');self.assertEqual(stale['status'],'stale');self.assertFalse(stale['active'])
        with self.assertRaises(ValueError):self.a.auto_memory_decide(n,row['id'],'approve')
        p=self.accept(n,self.a.novel_part(n,p['id']),'Мирай впервые попробовала блины.');new=self.item(n,'contact')
        self.assertNotEqual(new['id'],row['id']);self.assertEqual(new['status'],'pending');self.assertEqual(new['source_count'],2)
        draft=self.a.new_novel_part(n);ctx=self.context(n,draft,'блины');self.assertFalse(ctx['confirmed']);self.assertTrue(any(x['id']==new['id'] for x in ctx['hints']))
    def test_knowledge_conflict_demotes_approved_and_resolve_does_not_overwrite(self):
        n,p=self.novel();a=self.character(n,'Мирай');self.concept(n,'кофе');p=self.accept(n,p,'Мирай не знала кофе.')
        item=self.item(n,'knowledge');self.a.auto_memory_decide(n,item['id'],'approve')
        draft=self.a.new_novel_part(n,True);ctx=self.context(n,draft,'Мирай кофе');self.assertTrue(any(x['id']==item['id'] for x in ctx['confirmed']))
        self.a.world_save(n,'knowledge',{'character_id':a,'topic':'Кофе','known':True,'detail':'Знает теперь'})
        ctx=self.context(n,draft,'кофе');self.assertFalse(any(x['id']==item['id'] for x in ctx['confirmed']));hint=next(x for x in ctx['hints'] if x['id']==item['id']);self.assertEqual(hint['context_status'],'requires_review');self.assertEqual(hint['conflict']['basis'],'knowledge');self.assertFalse(hint['annotation_confirmed'])
        with self.assertRaises(ValueError):self.a.auto_memory_decide(n,item['id'],'approve')
        self.a.auto_memory_decide(n,item['id'],'resolve','Раньше не знала, теперь знает')
        ctx=self.context(n,draft,'кофе');clarification=next(x for x in ctx['confirmed'] if x['id']==item['id']);self.assertEqual(clarification['context_status'],'author_clarification');self.assertFalse(clarification['annotation_confirmed']);self.assertTrue(self.a.world_state(n)['knowledge'][0]['known'])
    def test_canon_explicit_key_conflict(self):
        n,p=self.novel();p=self.accept(n,p,'Корона: серебряная.','Корона: золотая')
        item=self.item(n,'canon');self.assertEqual(item['conflict']['basis'],'canon');self.assertEqual(item['conflict']['source']['excerpt'],'золотая')
        with self.assertRaises(ValueError):self.a.auto_memory_decide(n,item['id'],'approve')
        self.a.auto_memory_decide(n,item['id'],'resolve','Цитата образная, канон остаётся прежним');self.assertEqual(self.a.novel_state(n)['canon'][0]['value'],'золотая')
    def test_old_scenes_incremental_index_readonly_context(self):
        n,p=self.novel();now=int(time.time())
        with self.a.db() as c:
            c.execute("UPDATE novel_parts SET status='accepted',body='Антон обнаружил древний амулет Лунной башни.',summary='Начало' WHERE id=?",(p['id'],))
            c.executemany("INSERT INTO novel_parts(novel_id,chapter,part,title,body,summary,status,created,updated) VALUES(?,?,1,?,'Обычная прогулка','Обычная прогулка','accepted',?,?)",[(n,i,'Глава '+str(i),now,now) for i in range(2,301)])
        draft=self.a.new_novel_part(n,True);ctx=self.context(n,draft,'амулет Лунной башни');self.assertEqual(ctx['index']['indexed'],0)
        state=self.a.auto_memory_state(n,draft['id'],'амулет Лунной башни');self.assertEqual(state['index']['indexed'],20);self.assertEqual(state['index']['accepted'],300);self.assertTrue(any(r['source']['chapter']==1 for r in state['records']))
        ctx=self.context(n,draft,'амулет Лунной башни');self.assertTrue(any(r['source']['chapter']==1 for r in ctx['hints']));self.assertEqual(ctx['index']['indexed'],20);self.assertLessEqual(len(json.dumps(ctx,ensure_ascii=False)),MAX_CONTEXT)
        self.assertEqual(self.a.auto_memory_state(n,draft['id'])['index']['indexed'],40)
    def test_stale_identity_excluded_and_cross_novel(self):
        n,p=self.novel();a=self.character(n,'Мирай');self.concept(n,'блины');p=self.accept(n,p,'Мирай впервые попробовала блины.')
        item=self.item(n,'contact');self.a.auto_memory_decide(n,item['id'],'approve');draft=self.a.new_novel_part(n)
        n2,p2=self.novel('Чужая книга');self.assertEqual(self.context(n2,p2,'блины')['hints'],[])
        with self.assertRaises(ValueError):self.a.auto_memory_decide(n2,item['id'],'approve')
        self.a.world_save(n,'character',{'name':'Другая'},a);ctx=self.context(n,draft,'Мирай блины');self.assertFalse(any(r['kind']=='contact' for r in ctx['confirmed']+ctx['hints']));self.assertTrue(any(r['kind']=='episode' for r in ctx['hints']));self.assertEqual(self.contacts(n,draft),[])
    def test_custom_approval_is_note_not_confirmed_modality(self):
        n,p=self.novel();self.character(n,'Мирай');self.concept(n,'блины');p=self.accept(n,p,'Мирай впервые попробовала блины.')
        item=self.item(n,'contact');self.a.auto_memory_decide(n,item['id'],'approve','Она только наблюдала, а не попробовала')
        draft=self.a.new_novel_part(n);row=next(r for r in self.context(n,draft,'Мирай блины')['confirmed'] if r['id']==item['id'])
        self.assertEqual(row['context_status'],'author_annotation');self.assertFalse(row['annotation_confirmed'])
        self.assertFalse(next(r for r in self.contacts(n,draft) if r['id']==item['id'])['annotation_confirmed'])
        self.a.auto_memory_decide(n,item['id'],'approve');self.assertTrue(next(r for r in self.contacts(n,draft) if r['id']==item['id'])['annotation_confirmed'])

    def test_preview_stale_after_decision_and_restart(self):
        n,p=self.novel();p=self.accept(n,p,'Антон подошёл к столу.');item=self.item(n,'event');draft=self.a.new_novel_part(n)
        self.a.connect('test');self.a.select('mock');preview=self.a.novel_preview(n,draft['id'],'continue','Стол')
        self.a.auto_memory_decide(n,item['id'],'approve','Особая метка автора')
        with self.assertRaises(ValueError):self.a.novel_send(preview['id'])
        self.assertFalse(self.provider.calls)
        app=App(self.path,self.provider);state=app.auto_memory_state(n,question='Особая метка автора');self.assertTrue(any(r['id']==item['id'] and r['status']=='approved' for r in state['records']))

if __name__=='__main__':unittest.main()
