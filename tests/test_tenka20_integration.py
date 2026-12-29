import json,tempfile,time,unittest
from pathlib import Path
from server import App
from core import kernel

class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['test']
    def complete(self,key,model,messages):self.calls.append(messages);return 'Проверяемый ответ.'

class Tenka20Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.mock=Mock();self.a=App(Path(self.tmp.name)/'db',self.mock);self.a.connect('mock-only');self.a.select('test')
    def tearDown(self):
        for _ in range(100):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM requests WHERE status='pending'").fetchone():break
            time.sleep(.02)
        self.tmp.cleanup()
    def preview(self,agent,question='Как составить план?',memory=False,knowledge=False):
        return self.a.preview(agent,question,False,memory,False,knowledge)
    def raw(self,p):return json.dumps(p['messages'],ensure_ascii=False)
    def finish(self,id,agent):
        for _ in range(200):
            r=self.a.request(id,agent)
            if r['status']!='pending':return r
            time.sleep(.02)
        self.fail('model mock did not finish')
    def test_profile_and_scoped_preference_exact_and_versioned(self):
        self.assertEqual(self.preview('empress')['messages'][0]['content'],kernel('empress')['canon'])
        self.a.save_agent_profile('empress',style='Говорит спокойно и с собственным мнением',habits='Сначала конкретный вывод',values='Честность')
        self.a.save_user_preference('План','Люблю короткий план с тремя шагами',agents=['empress'])
        own=self.preview('empress');self.assertIn('собственным мнением',self.raw(own));self.assertNotIn('тремя шагами',self.raw(own))
        allowed=self.preview('empress',memory=True);self.assertIn('тремя шагами',self.raw(allowed));self.assertNotIn('собственным мнением',self.raw(self.preview('maid',memory=True)))
        self.assertNotIn('тремя шагами',self.raw(self.preview('maid',memory=True)))
        self.a.save_agent_profile('empress',style='Чёткая речь',habits='Сначала конкретный вывод',values='Честность')
        with self.assertRaises(ValueError):self.a.send(allowed['id'],'empress')
        self.assertFalse(self.mock.calls)
        v=self.preview('empress',memory=True);self.a.send(v['id'],'empress');r=self.finish(v['id'],'empress');self.assertEqual(r['status'],'complete');self.assertEqual(self.mock.calls,[v['messages']])
    def test_verified_knowledge_optional_scoped_and_revoke_stales(self):
        self.a.save_court_knowledge('Правило плана','Учитывай три этапа',source_kind='owner',source_ref='Авторская подтверждённая инструкция',agents=['empress'])
        k=self.a.court_knowledge_state('empress');fact=next(x for x in k['facts'] if x['title']=='Правило плана')
        self.assertNotIn('Учитывай три этапа',self.raw(self.preview('empress')))
        selected=self.preview('empress',knowledge=True);self.assertIn('Учитывай три этапа',self.raw(selected));self.assertNotIn('Учитывай три этапа',self.raw(self.preview('maid',knowledge=True)))
        self.a.revoke_court_knowledge(fact['id'])
        with self.assertRaises(ValueError):self.a.send(selected['id'],'empress')
        self.assertFalse(self.mock.calls)

if __name__=='__main__':unittest.main()
