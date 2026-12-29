import json,tempfile,time,unittest
from pathlib import Path
from server import App
from novel import MAX_CONTEXT

class Fake:
    def __init__(self):self.calls=[]
    def models(self,key):return ['test']
    def complete(self,key,model,messages):
        self.calls.append(messages)
        return 'Проверь первое знакомство [SRC:DRAFT] «Мирай спросила о блинах»; неподтверждённое [SRC:DRAFT] «Она давно знала блины».'

class RealismIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.mock=Fake();self.a=App(Path(self.tmp.name)/'db',self.mock);self.a.connect('mock-only');self.a.select('test')
        s=self.a.create_novel('Завтрак','Антон оказался в другом мире');self.n=s['novel']['id'];self.p=s['parts'][0]['id']
        row=self.a.novel_part(self.n,self.p)
        self.a.save_novel_part(self.n,self.p,row['revision'],row['title'],'Мирай знакомится с блинами','Мирай спросила о блинах.','','')
    def tearDown(self):
        for _ in range(100):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM novel_generations WHERE status='pending'").fetchone():break
            time.sleep(.02)
        self.tmp.cleanup()
    def finish(self,id):
        for _ in range(200):
            r=self.a.novel_generation(id)
            if r['status']!='pending':return r
            time.sleep(.02)
        self.fail('model mock did not finish')
    def data(self,p):return json.loads(p['messages'][1]['content'].split('\n',1)[1])
    def test_exact_context_and_stale_preview(self):
        rec=self.a.realism_save(self.n,'concept',{'name':'Блины','origin':'earth','description':'Тонкие лепёшки','equivalents':'Местные лепёшки'})['records'][0]
        v=self.a.novel_preview(self.n,self.p,'continue','Блины')
        d=self.data(v);self.assertEqual(d['realism']['records'][0]['values']['name'],'Блины');self.assertEqual(d['realism']['selected']['concept'],1)
        self.assertEqual(v['context']['realism_selected'],1);self.assertLessEqual(sum(len(x['content']) for x in v['messages']),MAX_CONTEXT)
        self.assertEqual(v['call_count'],1)
        second=self.a.create_novel('Чужой роман','Другая история')
        other=self.a.novel_preview(second['novel']['id'],second['parts'][0]['id'],'continue','Блины')
        self.assertEqual(self.data(other)['realism']['records'],[])
        self.a.realism_save(self.n,'concept',{'name':'Блины','origin':'both','description':'И там, и здесь'},id=rec['id'])
        with self.assertRaises(ValueError):self.a.novel_send(v['id'])
        self.assertFalse(self.mock.calls)
    def test_semantic_review_is_explicit_and_never_rewrites(self):
        self.a.realism_save(self.n,'concept',{'name':'Блины','origin':'earth','description':'Тонкие лепёшки'})
        p=self.a.novel_preview(self.n,self.p,'review','Проверка правдоподобия')
        data=self.data(p);self.assertIn('DRAFT',[r['id'] for r in data['review_sources']]);self.assertTrue(any(r['id'].startswith('R') for r in data['review_sources']))
        self.assertLessEqual(sum(len(x['content']) for x in p['messages']),MAX_CONTEXT);self.assertEqual(p['call_count'],1);self.assertFalse(self.mock.calls)
        self.a.novel_send(p['id']);r=self.finish(p['id']);self.assertEqual(r['status'],'complete');self.assertEqual(len(self.mock.calls),1);self.assertEqual(self.mock.calls[0],p['messages'])
        self.assertEqual([x['verified'] for x in r['review_evidence']],[True,False])
        part=self.a.novel_part(self.n,self.p);self.assertEqual(part['body'],'Мирай спросила о блинах.');self.assertEqual(part['generations'][0]['review_evidence'],r['review_evidence'])
        with self.assertRaises(ValueError):self.a.apply_novel_generation(p['id'],part['revision'])
    def test_quote_checks_all_transmitted_excerpt_but_not_omitted_text(self):
        part=self.a.novel_part(self.n,self.p)
        body='Обычная строчка. '*160+'Мирай спросила о блинах. '+('Другой текст. '*450)+'Она давно знала блины.'
        self.a.save_novel_part(self.n,self.p,part['revision'],part['title'],'Разбор',body,'','')
        p=self.a.novel_preview(self.n,self.p,'review','Проверка правдоподобия')
        self.assertTrue(p['context']['draft_truncated']);self.assertGreater(self.data(p)['draft_excerpt'].find('Мирай спросила о блинах'),1800)
        self.assertNotIn('Она давно знала блины',self.data(p)['draft_excerpt'])
        self.a.novel_send(p['id']);r=self.finish(p['id']);self.assertEqual([x['verified'] for x in r['review_evidence']],[True,False])

    def test_many_realism_records_respect_budget(self):
        for i in range(15):self.a.realism_save(self.n,'magic',{'name':f'Блины {i}','rule':'Лимит '+('сила '*100),'cost':'Цена '+('ресурс '*100)})
        self.a.realism_save(self.n,'theme',{'theme':'Понимание через общение','development':'Герои учатся через опыт'})
        p=self.a.novel_preview(self.n,self.p,'review','Магия и блины');d=self.data(p)
        self.assertLessEqual(sum(len(x['content']) for x in p['messages']),MAX_CONTEXT)
        self.assertEqual(sum(d['realism']['selected'].values()),len(d['realism']['records']))
        self.assertGreater(d['realism']['counts']['magic'],0)
        self.assertTrue(any(r['id']=='DRAFT' for r in d['review_sources']))

if __name__=='__main__':unittest.main()
