import json,tempfile,time,unittest
from pathlib import Path
from server import App
from knowledge import local_rag_match


class Mock:
    def __init__(self):self.calls=[];self.answer='25'
    def models(self,key):return ['mock']
    def complete(self,key,model,messages):self.calls.append((model,messages));return self.answer


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db';self.provider=Mock();self.a=App(self.path,self.provider)
    def tearDown(self):self.tmp.cleanup()
    def request(self,agent,question,answer='Ответ',id=None,status='complete'):
        id=id or 'r'+str(time.time_ns())
        with self.a.db() as c:c.execute('INSERT INTO requests(id,agent,model,question,status,answer) VALUES(?,?,?,?,?,?)',(id,agent,'mock',question,status,answer))
        return id
    def actual(self,agent,question):
        self.a.connect('test');self.a.select('mock');p=self.a.preview(agent,question,False,False);self.a.send(p['id'],agent)
        for _ in range(100):
            r=self.a.request(p['id'],agent)
            if r['status']!='pending':self.assertEqual(r['status'],'complete');return p['id']
            time.sleep(.02)
        self.fail('request pending')
    def strategies(self,agent,q,shared=False,own=True):
        with self.a.db() as c:return self.a.strategy_context(c,agent,q,include_shared=shared,include_own=own)
    def facts(self,agent,q):
        with self.a.db() as c:return self.a.court_knowledge_context(c,agent,q)
    def test_auto_control_predeclared_actual_request_and_growth(self):
        q='Сколько будет 17 + 8? Ответь только числом.'
        task=self.a.save_control_task('mentor','Счёт',q,'25','number','practice')['controls'][0]
        rid=self.actual('mentor',q)
        state=self.a.court_learning_state('mentor');run=state['controls'][0]['runs'][0]
        self.assertEqual(run['request_id'],rid);self.assertTrue(run['passed']);self.assertTrue(run['predeclared']);self.assertTrue(run['current_version']);self.assertEqual(len(self.provider.calls),1)
        self.assertEqual(self.a.auto_control_check('mentor',rid)['checked'],0)
        growth=self.a.court_growth('mentor');skill=next(r for r in growth['skills'] if r['id']=='practice');self.assertEqual(skill['status'],'checked');self.assertEqual(skill['control_passed'],1);self.assertEqual(growth['counts']['control_passed'],1)
        row=self.a.save_strategy('mentor','Счёт и проверка','Проверять сумму арифметикой',rid)['strategies'][0];self.assertEqual(row['source_kind'],'control_pass')
        self.assertTrue(self.strategies('mentor','проверять сумму'))
        updated=self.a.save_control_task('mentor','Счёт',q,'26','number','practice',task['id'])
        self.assertFalse(updated['strategies'][0]['active']);self.assertEqual(updated['controls'][0]['runs'][0]['version'],1);self.assertTrue(updated['controls'][0]['runs'][0]['valid']);self.assertFalse(updated['controls'][0]['runs'][0]['current_version'])
        self.assertEqual(self.strategies('mentor','проверять сумму'),[])
        with self.assertRaises(ValueError):self.a.save_strategy('mentor','Счёт','Метод',rid)
    def test_control_predeclared_version_snapshot_and_retrospective(self):
        q='Проверить ответ';old=self.request('mentor',q,'{"ok":true}')
        task=self.a.save_control_task('mentor','JSON',q,'{"ok":true}','json')['controls'][0]
        self.assertEqual(self.a.auto_control_check('mentor',old)['matched'],0)
        retrospective=self.a.check_control_task('mentor',task['id'],old)['controls'][0]['runs'][0]
        self.assertTrue(retrospective['passed']);self.assertFalse(retrospective['predeclared'])
        with self.assertRaises(ValueError):self.a.save_strategy('mentor','Поздний','Проверять',old)
        pending=self.request('mentor',q,'{"ok":true}',status='pending')
        self.a.save_control_task('mentor','JSON',q,'{"ok":false}','json',id=task['id'])
        with self.a.db() as c:c.execute("UPDATE requests SET status='complete' WHERE id=?",(pending,))
        self.assertEqual(self.a.auto_control_check('mentor',pending)['checked'],1)
        run=next(r for r in self.a.court_learning_state('mentor')['controls'][0]['runs'] if r['request_id']==pending)
        self.assertTrue(run['passed']);self.assertTrue(run['predeclared']);self.assertEqual(run['version'],1);self.assertFalse(run['current_version'])
    def test_control_formats_failed_source_and_scope(self):
        task=self.a.save_control_task('tester','Структура','Верни JSON','{"ok": true}','json','proof')['controls'][0]
        id=self.request('tester','Верни JSON','{"ok":1}');run=self.a.check_control_task('tester',task['id'],id)['controls'][0]['runs'][0];self.assertFalse(run['passed'])
        self.a.save_lesson('tester',id,'helped','В остальном полезно')
        with self.assertRaises(ValueError):self.a.save_strategy('tester','Стратегия','Проверить JSON',id)
        for mode,expected in [('number','1+2'),('json','{"x":1,"x":2}'),('json','NaN'),('unknown','1')]:
            with self.assertRaises(ValueError):self.a.save_control_task('tester','Некорректно','Вопрос',expected,mode)
        foreign=self.request('maid','Верни JSON','{"ok":true}')
        with self.assertRaises(ValueError):self.a.check_control_task('tester',task['id'],foreign)
        self.a.revoke_control_result('tester',task['id'],id);self.assertEqual(self.a.court_learning_state('tester')['counts']['checked'],0)
        self.assertEqual(self.a.auto_control_check('tester',id)['checked'],0)
    def test_strategy_checked_source_sharing_revalidation_and_preview(self):
        rid=self.request('maid','PRIVATE_PROMPT автомобиль','PRIVATE_ANSWER');self.a.save_lesson('maid',rid,'helped','PRIVATE_LESSON')
        row=self.a.save_strategy('maid','Ремонт машины','Сначала проверять состояние автомобиля',rid)['strategies'][0]
        self.assertTrue(self.strategies('maid','автомобиль'));self.assertEqual(self.strategies('guard','автомобиль',True,False),[])
        self.a.share_strategy('maid',row['id'],['guard'])
        shared=self.strategies('guard','автомобиль',True,False);self.assertEqual(len(shared),1);self.assertNotIn('PRIVATE_',json.dumps(shared));self.assertEqual(self.strategies('guard','автомобиль',False,True),[])
        self.assertEqual(self.strategies('writer','автомобиль',True,False),[])
        self.a.save_strategy('maid','Ремонт машины','Проверять автомобиль подробно',rid,row['id'])
        self.assertEqual(self.strategies('guard','автомобиль',True,False),[]);self.a.share_strategy('maid',row['id'],['guard'])
        self.a.connect('test');self.a.select('mock');preview=self.a.preview('guard','автомобиль',False,False,include_knowledge=True)
        self.a.share_strategy('maid',row['id'],[])
        with self.assertRaises(ValueError):self.a.send(preview['id'],'guard')
        self.assertEqual(self.provider.calls,[])
        self.a.share_strategy('maid',row['id'],['guard']);self.a.save_lesson('maid',rid,'failed','Уточнённый неудачный результат')
        self.assertEqual(self.strategies('maid','автомобиль'),[]);self.assertEqual(self.strategies('guard','автомобиль',True,False),[])
        self.assertFalse(self.a.court_learning_state('maid')['strategies'][0]['active'])
    def test_scoped_lessons_fact_subset_and_republication(self):
        rid=self.request('maid','ремонт машины');self.a.save_lesson('maid',rid,'helped','Проверка автомобиля')
        lid=next(x['id'] for x in self.a.atlas()['agents'][1]['lessons'] if x['request_id']==rid)
        share=self.a.share_lesson('maid',lid,['guard'])[0];self.assertEqual(set(share['agents']),{'maid','guard'})
        self.assertEqual(self.a.shared_library('writer'),[]);self.assertEqual(self.a.retrieve_knowledge('writer','автомобиль')['results'],[]);self.assertTrue(self.a.retrieve_knowledge('guard','автомобиль')['results'])
        self.assertEqual(self.a.court_growth('writer')['counts']['available'],0);self.assertEqual(self.a.court_growth('guard')['counts']['available'],1)
        with self.assertRaises(ValueError):self.a.adopt_shared('writer',share['id'])
        self.a.adopt_shared('guard',share['id']);self.assertEqual(self.a.growth_summary('guard')['received'],1)
        with self.assertRaises(ValueError):self.a.save_court_knowledge('Автомобиль','Совет','lesson',share['id'],['writer'])
        fact=self.a.save_court_knowledge('Автомобиль','Совет','lesson',share['id'],['guard'])['facts'][0]
        self.assertTrue(self.facts('guard','автомобиль'))
        self.assertEqual(self.a.share_lesson('maid',lid)[0]['id'],share['id'])
        nextshare=self.a.share_lesson('maid',lid,['writer'])[0];self.assertNotEqual(nextshare['id'],share['id']);self.assertEqual(self.a.growth_summary('guard')['received'],0);self.assertEqual(self.facts('guard','автомобиль'),[])
        app=App(self.path,self.provider);self.assertEqual(app.shared_library('guard'),[]);self.assertEqual(app.shared_library('writer')[0]['id'],nextshare['id'])
    def test_local_synonym_rag_exact_priority_and_gap(self):
        self.a.save_memory('maid','Автомобиль готов');self.a.save_memory('maid','Машина в гараже');self.a.save_memory('maid','Ремонт двигателя')
        result=self.a.retrieve_knowledge('maid','автомобиль');self.assertEqual(result['results'][0]['match']['kind'],'exact')
        synonym=next(r for r in result['results'] if 'Машина' in r['text']);self.assertEqual(synonym['match']['kind'],'synonym');self.assertTrue(synonym['match']['approximate'])
        self.assertTrue(local_rag_match('двигателя','двигатель')['score'] or local_rag_match('двигателя','двигателю')['score'])
        gap=self.a.knowledge_gap('maid','автомобиль астрономия');self.assertEqual(gap['status'],'partial_match');self.assertIn('астрономия',gap['unmatched_terms']);self.assertIn('автомобиль',gap['matched_terms'])
        self.assertEqual(self.a.knowledge_gap('guard','автомобиль')['status'],'no_local_source')
        self.a.save_court_knowledge('Автомобиль','Подтверждённая машина','owner','Проверено',['guard']);self.assertTrue(self.facts('guard','машина'))
        self.assertEqual(self.a.knowledge_gap('guard','машина')['status'],'local_match')
        self.assertFalse(self.provider.calls)

if __name__=='__main__':unittest.main()
