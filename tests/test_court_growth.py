from contextlib import closing
import json,sqlite3,tempfile,time,unittest
from pathlib import Path
from server import App


class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ['mock','other']
    def complete(self,key,model,messages):self.calls.append((model,messages));return 'PRIVATE_MODEL_ANSWER'


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db';self.provider=Mock();self.a=App(self.path,self.provider)
    def tearDown(self):self.tmp.cleanup()
    def ready(self,model='mock'):
        self.a.connect('test');self.a.select(model)
    def request(self,agent,question,model='mock',status='complete',id=None):
        id=id or 'r'+str(time.time_ns())
        with self.a.db() as c:c.execute('INSERT INTO requests(id,agent,model,question,status,answer) VALUES(?,?,?,?,?,?)',(id,agent,model,question,status,'PRIVATE_MODEL_ANSWER'))
        return id
    def actual(self,agent,question):
        self.ready();p=self.a.preview(agent,question,False,False);self.a.send(p['id'],agent)
        for _ in range(100):
            r=self.a.request(p['id'],agent)
            if r['status']!='pending':self.assertEqual(r['status'],'complete');return p['id']
            time.sleep(.02)
        self.fail('request pending')
    def profile(self,agent,question='',prefs=False):
        with self.a.db() as c:return self.a.agent_profile_context(c,agent,question,prefs)
    def facts(self,agent,question):
        with self.a.db() as c:return self.a.court_knowledge_context(c,agent,question)
    def route(self,agent,question):
        with self.a.db() as c:return self.a.court_route_experience(c,agent,question)
    def test_scoped_profile_and_preference_candidate(self):
        self.assertEqual(self.profile('maid'),{});self.assertEqual(self.profile('guard'),{})
        profile=self.a.save_agent_profile('maid','Говорить спокойно','Краткие списки','Точность')
        self.assertEqual(profile['version'],1);self.assertEqual(self.a.save_agent_profile('maid','Говорить спокойно','Краткие списки','Точность')['version'],1)
        self.assertEqual(self.profile('maid')['profile']['style'],'Говорить спокойно');self.assertEqual(self.profile('guard'),{})
        candidate=self.a.user_preference_candidate('maid','Предпочитаю: отвечать коротко')
        self.assertEqual(candidate['agents'],['maid']);self.assertEqual(self.a.user_preferences(),[])
        for text in ('Предпочитаю чай','Мне кажется, красиво','Запомни: чай','Мне нравится: '):self.assertIsNone(self.a.user_preference_candidate('maid',text))
        pref=self.a.save_user_preference(**candidate)[0]
        self.assertEqual(self.profile('maid','ответ',False)['preferences'],[])
        self.assertEqual(self.profile('maid','ответ',True)['preferences'][0]['text'],'отвечать коротко')
        self.assertEqual(self.profile('guard','ответ',True),{})
        self.a.save_user_preference('Стиль','Только факты',['guard'],pref['id']);self.assertEqual(self.profile('maid','ответ',True)['preferences'],[])
        self.assertEqual(self.profile('guard','ответ',True)['preferences'][0]['text'],'Только факты')
        self.a.revoke_user_preference(pref['id']);self.assertEqual(self.profile('guard','ответ',True),{})
        self.a.save_agent_profile('maid');self.assertEqual(self.profile('maid'),{})
        with self.assertRaises(ValueError):self.a.save_user_preference('x','y',[])
    def test_actual_request_dated_skill_rating_and_private_metadata(self):
        rid=self.actual('maid','PRIVATE_QUESTION организация дела');out=self.a.court_growth('maid');self.assertEqual(out['counts']['completed'],1)
        self.assertEqual(out['counts']['undated_completed'],0);self.assertIsNotNone(out['history'][0]['created']);self.assertIsNotNone(out['history'][0]['completed_at'])
        self.assertTrue(all(r['status']=='unassessed' for r in out['skills']))
        out=self.a.save_request_evaluation('maid',rid,'organization',4,'PRIVATE_COMMENT')
        skill=next(r for r in out['skills'] if r['id']=='organization');self.assertEqual(skill['status'],'evaluated');self.assertEqual(skill['rated'],1);self.assertEqual(skill['average_rating'],4)
        self.assertEqual(out['counts']['rated'],1);self.assertEqual(out['timeline'][-1]['completed'],1);self.assertEqual(out['timeline'][-1]['evaluated'],1)
        serialized=json.dumps(out['history'],ensure_ascii=False);self.assertNotIn('PRIVATE_',serialized)
        self.a.save_lesson('maid',rid,'helped','PRIVATE_LESSON')
        self.assertEqual(self.a.court_growth('maid')['counts']['evaluated'],1)  # same request, not doubled
        self.a.revoke_request_evaluation('maid',rid,'organization');out=self.a.court_growth('maid');self.assertEqual(out['counts']['rated'],0);self.assertEqual(out['counts']['evaluated'],1)
        with self.assertRaises(ValueError):self.a.save_request_evaluation('guard',rid,'privacy',4)
        with self.assertRaises(ValueError):self.a.save_request_evaluation('maid',rid,'privacy',5)
        with self.assertRaises(ValueError):self.a.save_request_evaluation('maid',rid,'organization',True)
    def test_legacy_dates_not_invented(self):
        old=Path(self.tmp.name)/'legacy.db'
        with closing(sqlite3.connect(old)) as connection, connection as c:
            c.execute("CREATE TABLE requests(id TEXT PRIMARY KEY, agent TEXT NOT NULL, model TEXT NOT NULL, question TEXT NOT NULL, status TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '')")
            c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('old','maid','mock','legacy','complete')")
        app=App(old,self.provider);g=app.court_growth('maid');self.assertEqual(g['counts']['completed'],1);self.assertEqual(g['counts']['undated_completed'],1);self.assertEqual(g['timeline'],[]);self.assertIsNone(g['history'][0]['completed_at'])
        with app.db() as c:c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('new','maid','mock','new','pending')");c.execute("UPDATE requests SET status='complete' WHERE id='new'")
        g=app.court_growth('maid');self.assertEqual(g['counts']['completed'],2);self.assertEqual(g['counts']['undated_completed'],1);self.assertEqual(g['timeline'][-1]['completed'],1)
    def test_comparable_benchmarks_same_task_model_version(self):
        q='Проверить структуру отчёта';b=self.a.save_benchmark('maid','Контроль',q,'Точность')['benchmarks'][0];id=b['id']
        a=self.request('maid',q);b2=self.request('maid',q);other=self.request('maid',q,'other');wrong=self.request('maid','другой вопрос')
        self.a.rate_benchmark('maid',id,a,2);self.a.rate_benchmark('maid',id,b2,4);out=self.a.rate_benchmark('maid',id,other,5)['benchmarks'][0]
        comp=out['comparisons'];self.assertEqual(len(comp),1);self.assertEqual(comp[0]['delta'],2);self.assertEqual((comp[0]['before_request_id'],comp[0]['after_request_id']),(a,b2));self.assertEqual(comp[0]['model'],'mock')
        with self.assertRaises(ValueError):self.a.rate_benchmark('maid',id,wrong,4)
        with self.assertRaises(ValueError):self.a.rate_benchmark('guard',id,a,4)
        version=self.a.save_benchmark('maid','Контроль',q,'Новый критерий',id)['benchmarks'][0];self.assertEqual(version['version'],2)
        c=self.request('maid',q);out=self.a.rate_benchmark('maid',id,c,3)['benchmarks'][0];self.assertEqual(len(out['comparisons']),1);self.assertEqual(out['comparisons'][0]['version'],1)
        self.a.revoke_benchmark_rating('maid',id,b2,version=1);self.assertEqual(self.a.court_growth('maid')['benchmarks'][0]['comparisons'],[])
        self.a.revoke_benchmark('maid',id);self.assertEqual(self.a.court_growth('maid')['counts']['rated'],0)
    def test_route_evidence_bounded_real_and_no_private_text(self):
        id=self.request('maid','Проверить автомобиль Тойота PRIVATE_QUESTION');bad=self.request('maid','Проверить автомобиль Тойота');other=self.request('maid','Космос телескоп');pending=self.request('maid','Проверить автомобиль Тойота',status='pending')
        self.a.save_lesson('maid',id,'helped','PRIVATE_LESSON');self.a.save_request_evaluation('maid',id,'organization',5,'PRIVATE_COMMENT')
        self.a.save_lesson('maid',bad,'failed','Не помогло');self.a.save_request_evaluation('maid',other,'organization',5)
        with self.assertRaises(ValueError):self.a.save_request_evaluation('maid',pending,'organization',5)
        out=self.route('maid','автомобиль Тойота');self.assertEqual(out['matched'],2);self.assertEqual(out['helped'],1);self.assertEqual(out['failed'],1);self.assertEqual(out['rated'],1);self.assertNotIn('PRIVATE_',json.dumps(out))
        self.assertLessEqual(abs(out['score']),1);self.assertEqual(self.route('guard','автомобиль Тойота')['matched'],0)
        self.a.revoke_request_evaluation('maid',id,'organization');self.assertEqual(self.route('maid','автомобиль Тойота')['rated'],0)
        lesson=self.a.atlas()['agents'][1]['lessons'];lid=next(r['id'] for r in lesson if r['request_id']==id);self.a.delete_lesson('maid',lid)
        self.assertEqual(self.route('maid','автомобиль Тойота')['matched'],1)
    def test_global_fact_scope_version_revoke_and_graph(self):
        f=self.a.save_court_knowledge('Масло','Подтверждённое масло 0W30','owner','Сверено хозяином',['maid'])['facts'][0];id=f['id']
        self.assertEqual(self.facts('maid','масло')[0]['version'],1);self.assertEqual(self.facts('guard','масло'),[])
        out=self.a.save_court_knowledge('Масло','Подтверждённое масло 0W20','owner','Новая проверка',['guard'],id);self.assertEqual(out['facts'][0]['version'],2);self.assertEqual(len(out['history']),2)
        self.assertEqual(self.facts('maid','масло'),[]);self.assertEqual(self.facts('guard','масло')[0]['version'],2)
        self.assertEqual(len(self.a.court_knowledge_state('guard')['history']),1)
        ids={n['id'] for n in out['graph']['nodes']};self.assertTrue(all(x['source'] in ids and x['target'] in ids for x in out['graph']['links']));self.assertTrue(any(x['kind']=='version' for x in out['graph']['links']))
        self.a.revoke_court_knowledge(id);self.assertEqual(self.facts('guard','масло'),[]);self.assertEqual(self.a.court_knowledge_state()['facts'][0]['reason'],'revoked')
        with self.assertRaises(ValueError):self.a.save_court_knowledge('x','y','owner','',['maid'])
    def test_source_invalidation_shared_document_request(self):
        rid=self.request('maid','PRIVATE_WORK');self.a.save_lesson('maid',rid,'helped','PRIVATE_LESSON')
        lid=next(x['id'] for x in self.a.atlas()['agents'][1]['lessons'] if x['request_id']==rid)
        share=self.a.share_lesson('maid',lid)[0]
        f=self.a.save_court_knowledge('Общий совет','Совет проверен','lesson',share['id'],['guard'])['facts'][0]
        self.assertEqual(self.facts('guard','совет')[0]['source_ref'],share['id']);self.assertNotIn('PRIVATE_',json.dumps(self.facts('guard','совет')))
        self.a.save_lesson('maid',rid,'failed','Иное мнение');self.assertEqual(self.facts('guard','совет'),[]);self.assertFalse(next(r for r in self.a.court_knowledge_state()['facts'] if r['id']==f['id'])['active'])
        doc=self.a.import_document('maid','PRIVATE_TITLE','PRIVATE_BODY');self.a.save_court_knowledge('Маркер','Маркер проверен','document',{'agent':'maid','document_id':doc['id']},['guard']);self.assertNotIn('PRIVATE_',json.dumps(self.facts('guard','Маркер')))
        self.a.delete_document('maid',doc['id']);self.assertEqual(self.facts('guard','Маркер'),[])
        r=self.request('maid','PRIVATE_QUESTION');self.a.save_request_evaluation('maid',r,'quality',4)
        self.a.save_court_knowledge('Результат','Результат проверен','request',{'agent':'maid','request_id':r},['guard']);self.assertTrue(self.facts('guard','Результат'));self.assertNotIn('PRIVATE_',json.dumps(self.facts('guard','Результат')))
        self.a.revoke_request_evaluation('maid',r,'quality');self.assertEqual(self.facts('guard','Результат'),[])
    def test_fact_skill_graph_actual_common_source_and_scope(self):
        rid=self.request('maid','PRIVATE_WORK_GRAPH');self.a.save_lesson('maid',rid,'helped','PRIVATE_LESSON')
        lid=next(x['id'] for x in self.a.atlas()['agents'][1]['lessons'] if x['request_id']==rid)
        shared=self.a.share_lesson('maid',lid)[0]['id'];self.a.save_request_evaluation('maid',rid,'organization',4,'PRIVATE_COMMENT')
        fact=self.a.save_court_knowledge('Навык','Проверенное основание','lesson',shared,['maid','guard'])['facts'][0]
        state=self.a.court_knowledge_state();graph=state['graph'];nodes={r['id']:r for r in graph['nodes']};skill='skill:maid:organization';request='request:'+rid
        self.assertIn(skill,nodes);self.assertEqual(nodes[skill]['kind'],'skill');self.assertNotIn('rating',nodes[skill])
        self.assertIn({'source':request,'target':skill,'kind':'evaluated_skill_evidence','record_id':rid},graph['links'])
        self.assertIn({'source':'fact:'+str(fact['id'])+':v1','target':skill,'kind':'common_evaluated_source','record_id':fact['id']},graph['links'])
        self.assertTrue(all(x['source'] in nodes and x['target'] in nodes for x in graph['links']))
        self.assertNotIn('PRIVATE_',json.dumps(graph));self.assertNotIn(skill,{r['id'] for r in self.a.court_knowledge_state('guard')['graph']['nodes']})
        self.assertIn(skill,{r['id'] for r in self.a.court_knowledge_state('maid')['graph']['nodes']})
        self.a.revoke_request_evaluation('maid',rid,'organization');state=self.a.court_knowledge_state()
        self.assertTrue(state['facts'][0]['active']);self.assertNotIn(skill,{r['id'] for r in state['graph']['nodes']})
        # A request-backed fact also links the actual evaluated skill, but only
        # while the original request evidence and fact version remain valid.
        self.a.save_request_evaluation('maid',rid,'quality',5)
        self.a.save_court_knowledge('Проверка','Итог проверен','request',{'agent':'maid','request_id':rid},['maid','guard'])
        graph=self.a.court_knowledge_state()['graph'];self.assertIn('skill:maid:quality',{r['id'] for r in graph['nodes']})
        self.a.revoke_request_evaluation('maid',rid,'quality');graph=self.a.court_knowledge_state()['graph'];self.assertNotIn('skill:maid:quality',{r['id'] for r in graph['nodes']})

    def test_preview_stale_context_and_restart(self):
        self.ready();p=self.a.preview('maid','Привет',False,False);self.a.save_agent_profile('maid','Кратко','','')
        with self.assertRaises(ValueError):self.a.send(p['id'],'maid')
        self.assertFalse(self.provider.calls)
        self.a.save_user_preference('Стиль','Структура',['maid']);app=App(self.path,self.provider)
        with app.db() as c:self.assertEqual(app.agent_profile_context(c,'maid','Стиль',True)['preferences'][0]['text'],'Структура')

if __name__=='__main__':unittest.main()
