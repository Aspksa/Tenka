import json
from pathlib import Path
import tempfile
import unittest

from court_tools import CourtToolsMixin,RECIPE_STEPS
from server import App

if issubclass(App,CourtToolsMixin):
    ToolApp=App
else:
    class ToolApp(CourtToolsMixin,App):
        def __init__(self,path,provider=None):
            super().__init__(path,provider)
            with self.db() as c:self.init_court_tools(c)


class NoCloud:
    def complete(self,*a):raise AssertionError('local tool called a model')
    def models(self,*a):raise AssertionError('local tool called a network provider')


class CourtToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'court.db';self.a=ToolApp(self.path,NoCloud())
    def tearDown(self):self.tmp.cleanup()
    def data(self):
        with self.a.db() as c:
            c.execute("INSERT INTO requests(id,agent,model,question,status,answer,error) VALUES('private-r','maid','mock','PRIVATE_QUESTION','complete','PRIVATE_ANSWER','PRIVATE_ERROR')")
            c.execute("INSERT INTO court_runs(id,model,question,status,answer,error,created) VALUES('court-1','mock','COURT_QUESTION','pending','COURT_ANSWER','COURT_ERROR',1234)")
            c.execute("INSERT INTO court_steps(run_id,ordinal,agent,request_id,status,report,error) VALUES('court-1',1,'maid','court-1:maid','queued','PRIVATE_REPORT','STEP_ERROR')")
        self.a.save_memory('maid','PRIVATE_MEMORY')
        self.a.save_lesson('maid','private-r','helped','PRIVATE_LESSON')
        self.a.import_document('maid','PRIVATE_DOC_TITLE','PRIVATE_DOC_BODY')
        with self.a.db() as c:return c.execute("SELECT id FROM lessons WHERE request_id='private-r'").fetchone()[0]
    def no_private(self,out):
        s=json.dumps(out,ensure_ascii=False)
        for value in ('PRIVATE_','COURT_QUESTION','COURT_ANSWER','COURT_ERROR','STEP_ERROR'):self.assertNotIn(value,s)
    def test_chronicle_and_chancellery_metadata(self):
        self.data()
        chronicler=self.a.role_tools('chronicler');self.no_private(chronicler)
        self.assertEqual(chronicler['data']['counts'],{'requests':1,'confirmed_lessons':1,'court_runs':1})
        self.assertEqual(chronicler['data']['requests'][0]['id'],'private-r')
        self.assertNotIn('created',chronicler['data']['requests'][0]);self.assertEqual(chronicler['data']['requests'][0]['sequence'],1)
        self.assertIn('UTC',next(r['detail'] for r in chronicler['items'] if r['kind']=='court'))
        self.assertIn('UTC',next(r['detail'] for r in chronicler['items'] if r['kind']=='lesson'))
        self.assertIn('время не сохранено',next(r['detail'] for r in chronicler['items'] if r['kind']=='request'))
        chancellor=self.a.role_tools('chancellor');self.no_private(chancellor)
        self.assertEqual(chancellor['data']['counts']['pending'],1)
        self.assertEqual(chancellor['data']['step_counts']['queued'],1)
        self.assertEqual(chancellor['data']['runs'][0]['steps'][0]['request_id'],'court-1:maid')
        for i in range(25):
            with self.a.db() as c:c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES(?,'maid','mock','PRIVATE_MORE','complete')",(str(i),))
        recent=self.a.role_tools('chronicler')['data'];self.assertEqual(len(recent['requests']),20);self.assertEqual(recent['counts']['requests'],26)
    def test_mentor_active_publications_only(self):
        id=self.data();out=self.a.role_tools('mentor');self.no_private(out);self.assertEqual(out['data']['growth']['totals']['confirmed'],1)
        self.assertEqual(out['data']['library']['count'],0)
        shared=self.a.share_lesson('maid',id)[0];out=self.a.role_tools('mentor');self.assertEqual(out['data']['library']['count'],1)
        self.assertEqual(out['data']['library']['items'][0]['text'],'PRIVATE_LESSON')
        self.assertNotIn('PRIVATE_MEMORY',json.dumps(out))
        self.a.adopt_shared('mentor',shared['id']);self.assertEqual(self.a.role_tools('mentor')['data']['growth']['totals']['received'],1)
        self.a.save_lesson('maid','private-r','failed','EDITED LESSON')
        out=self.a.role_tools('mentor');self.no_private(out);self.assertEqual(out['data']['library']['count'],0);self.assertEqual(out['data']['growth']['totals']['received'],0)
    def test_writer_scope_and_local_statistics(self):
        self.data();self.a.import_document('writer','Мой рассказ','Пример истории')
        result=self.a.role_tools('writer');self.no_private(result)
        self.assertEqual([r['title'] for r in result['data']['documents']],['Мой рассказ'])
        stats=self.a.writing_stats('writer','Привет, мир! Привет.\n\nНовая глава?')
        self.assertEqual((stats['words'],stats['unique_words'],stats['sentences'],stats['paragraphs']),(5,4,3,2))
        with self.assertRaises(ValueError):self.a.writing_stats('maid','abc')
        with self.assertRaises(ValueError):self.a.writing_stats('writer','x'*24001)
    def test_structural_diagnostics_real_findings(self):
        self.data();out=self.a.role_tools('tester');self.no_private(out)
        self.assertEqual(out['data']['status'],'ok');self.assertEqual(out['data']['verdict'],'PASS')
        with self.a.db() as c:
            c.execute("INSERT INTO knowledge_chunks(document_id,ordinal,text) VALUES(999,0,'PRIVATE_ORPHAN')")
            c.execute("INSERT INTO court_steps(run_id,ordinal,agent,request_id,status) VALUES('missing-run',1,'maid','missing-request','complete')")
        out=self.a.role_tools('tester');self.no_private(out)
        self.assertEqual(out['data']['status'],'warning');self.assertEqual(out['data']['verdict'],'FAIL')
        by_key={r['key']:r['count'] for r in out['data']['checks']}
        self.assertEqual(by_key['dangling_chunk'],1);self.assertEqual(by_key['dangling_step'],1);self.assertEqual(by_key['dangling_step_request'],1)
        # Diagnostic reports but never repairs.
        with self.a.db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM knowledge_chunks WHERE document_id=999').fetchone()[0],1)
    def test_engineer_recipe_allowlist_restart_and_real_outputs(self):
        self.data();self.a.import_document('engineer','Своя инструкция','Локальный текст')
        for bad in ([],['not-a-tool'],['court_status;rm -rf /'],['court_status','court_status'],{'step':'growth'},[True]):
            with self.assertRaises(ValueError):self.a.save_recipe('engineer','Unsafe',bad)
        for other in ('maid','tester','empress'):
            with self.assertRaises(ValueError):self.a.save_recipe(other,'Invalid',['growth'])
        saved=self.a.save_recipe('engineer','Проверка двора',list(RECIPE_STEPS))[0]
        self.assertEqual(saved['run_count'],0)
        app=ToolApp(self.path,NoCloud())  # restore after restart; pending run gets unknown
        self.assertEqual(app.list_recipes('engineer')[0]['steps'],list(RECIPE_STEPS))
        result=app.run_recipe('engineer',saved['id']);self.no_private(result)
        by_step={r['step']:r['result'] for r in result['results']}
        self.assertEqual(by_step['chronicle']['counts']['requests'],1)
        self.assertEqual(by_step['court_status']['counts']['unknown'],1)
        self.assertEqual(by_step['own_documents'][0]['title'],'Своя инструкция')
        self.assertEqual(app.list_recipes('engineer')[0]['run_count'],1)
        self.assertIsNotNone(app.list_recipes('engineer')[0]['last_run'])
        with self.assertRaises(ValueError):app.run_recipe('maid',saved['id'])
        self.assertEqual(app.save_recipe('engineer','Новая версия',['growth'],saved['id'])[0]['run_count'],0)
        self.assertEqual(app.delete_recipe('engineer',saved['id']),[])
        with self.assertRaises(ValueError):app.run_recipe('engineer',saved['id'])
    def test_recipe_tamper_fails_closed(self):
        saved=self.a.save_recipe('engineer','Тест',['growth'])[0]
        with self.a.db() as c:c.execute('UPDATE court_recipes SET steps=? WHERE id=?',(json.dumps(['__import__']),saved['id']))
        with self.assertRaises(ValueError):self.a.run_recipe('engineer',saved['id'])
    def test_role_scope(self):
        for other in ('maid','empress','unknown',None,[],'engineer'):
            if other=='engineer':continue
            with self.assertRaises(ValueError):self.a.list_recipes(other)
        for other in ('maid','empress','unknown',None,[]):
            with self.assertRaises(ValueError):self.a.role_tools(other)


if __name__=='__main__':unittest.main()
