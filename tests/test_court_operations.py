import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest

from court_operations import CourtOperationsMixin, PROJECT_MAX_FILES, PROJECT_MAX_FILE_BYTES
from server import App

if issubclass(App, CourtOperationsMixin):
    ToolApp = App
else:
    class ToolApp(CourtOperationsMixin, App):
        def __init__(self, path, provider=None):
            super().__init__(path, provider)
            with self.db() as c:
                self.init_court_operations(c)


class NoCloud:
    def complete(self, *a):
        raise AssertionError('local tool called a model')

    def models(self, *a):
        raise AssertionError('local tool called network provider')


class CourtOperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'court.db'
        self.app = ToolApp(self.path, NoCloud())

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, title, **kwargs):
        return next(t for t in self.app.court_task_save('maid', title, **kwargs)['tasks']
                    if t['title'] == title)

    def test_planner_dependencies_reminders_restart(self):
        now = int(time.time())
        first = self.save('Первое', due_at=now-2, priority=1, notes='локальная заметка')
        second = self.save('Второе', due_at=now+1000, dependencies=[first['id']])
        view = self.app.court_operations_state('chancellor')
        self.assertEqual(view['counts']['blocked'], 1)
        self.assertEqual(view['counts']['overdue'], 1)
        self.assertEqual([x['id'] for x in view['reminders']], [first['id']])
        self.assertEqual(view['tasks'][0]['title'], 'Первое')
        self.assertIn('открытом приложении', view['notice'])
        for status in ('done', 'in_progress'):
            with self.assertRaises(ValueError):
                self.app.court_task_status('maid', second['id'], status)
        self.app.court_task_status('maid', first['id'], 'done')
        self.app.court_task_status('chancellor', second['id'], 'in_progress')
        with self.assertRaises(ValueError):
            self.app.court_task_status('maid', first['id'], 'open')
        with self.assertRaises(ValueError):
            self.app.court_task_delete('maid', first['id'])
        with self.assertRaises(ValueError):
            self.app.court_task_save('maid', 'cycle', id=first['id'], dependencies=[second['id']])
        restart = ToolApp(self.path, NoCloud())
        state = restart.court_operations_state('maid')
        self.assertEqual(state['counts']['in_progress'], 1)
        self.assertFalse(state['reminders'])
        self.assertEqual(next(x for x in state['tasks'] if x['id']==first['id'])['notes'], 'локальная заметка')
        restart.court_task_status('maid', second['id'], 'cancelled')
        restart.court_task_delete('maid', second['id'])
        self.assertFalse(restart.court_task_delete('maid', first['id'])['tasks'])

    def test_planner_validation(self):
        for kwargs in ({'due_at':True},{'due_at':-1},{'due_at':'2027'},
                       {'priority':True},{'priority':4},{'dependencies':[99]},
                       {'dependencies':[True]},{'notes':'x'*2001},
                       {'dependencies':[1,1]}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.app.court_task_save('maid','Valid',**kwargs)
        for agent in ('empress','engineer','tester',None,[]):
            with self.assertRaises(ValueError):
                self.app.court_task_save(agent,'Valid')
        self.assertFalse(self.app.court_operations_state('maid')['tasks'])
        task = self.save('A')
        with self.assertRaises(ValueError):
            self.app.court_task_save('maid','A', id=task['id'],dependencies=[task['id']])

    def test_court_runs_only_metadata(self):
        with self.app.db() as c:
            c.execute("INSERT INTO court_runs(id,model,question,status,answer,error,created) VALUES('court-1','mock','PRIVATE_QUESTION','pending','PRIVATE_ANSWER','PRIVATE_ERROR',1234)")
            c.execute("INSERT INTO court_steps(run_id,ordinal,agent,request_id,status,report,error) VALUES('court-1',1,'maid','court-1:maid','queued','PRIVATE_REPORT','PRIVATE_STEP_ERROR')")
        state = self.app.court_operations_state('chancellor')
        self.assertEqual(state['court']['counts']['pending'],1)
        self.assertEqual(state['court']['runs'][0]['steps'][0]['agent'],'maid')
        self.assertNotIn('PRIVATE_', json.dumps(state))
        self.assertNotIn('court', self.app.court_operations_state('maid'))

    def test_static_analysis_no_execution_no_storage(self):
        src = "raise RuntimeError('NOT_EXECUTED_MARKER')\n"
        files = [{'path':'src/main.py','text':src},{'path':'src/bad.py','text':'if :\n'},
                 {'path':'README.md','text':'Привет\nмир'}]
        result = self.app.court_project_analyze(files)
        self.assertEqual(result['files'][0]['sha256'], hashlib.sha256(src.encode()).hexdigest())
        self.assertEqual(result['files'][0]['diagnostics'],[])
        self.assertEqual(result['files'][1]['diagnostics'][0]['kind'],'syntax_error')
        self.assertEqual(result['files'][2]['lines'],2)
        self.assertEqual(result['totals']['diagnostics'],1)
        self.assertNotIn('NOT_EXECUTED_MARKER',json.dumps(result))
        self.assertNotIn(b'NOT_EXECUTED_MARKER',self.path.read_bytes())
        self.assertIn('.py',self.app.court_operations_state('engineer')['extensions'])

    def test_static_reject_traversal_secrets_sizes(self):
        for path in ('../x.py','/x.py','C:\\x.py','.env','secret.py','.git/config.txt',
                     'key.json','foo/.env.txt','src/../main.py','hello.exe','a//b.py'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.app.court_project_analyze([{'path':path,'text':'test'}])
        for bad in ('password = "synthetic_value"','{"password": "synthetic_value"}','-----BEGIN PRIVATE KEY-----',
                    '\x00','x'* (PROJECT_MAX_FILE_BYTES+1)):
            with self.assertRaises(ValueError):
                self.app.court_project_analyze([{'path':'src/a.py','text':bad}])
        for files in ([], [{}], [{'path':'a.py','text':2}],
                      [{'path':'a.py','text':'x'},{'path':'A.py','text':'x'}],
                      [{'path':f'{i}.py','text':'x'} for i in range(PROJECT_MAX_FILES+1)],
                      [{'path':f'{i}.txt','text':'x'*24000} for i in range(3)]):
            with self.assertRaises(ValueError):
                self.app.court_project_analyze(files)

    def test_planner_diagnostics_detect_corrupted_dependency(self):
        first = self.save('One')
        second = self.save('Two', dependencies=[first['id']])
        with self.app.db() as c:
            c.execute('INSERT INTO court_local_dependencies(task_id,prerequisite_id) VALUES(?,?)',
                      (first['id'], second['id']))
            c.execute('INSERT INTO court_local_dependencies(task_id,prerequisite_id) VALUES(?,?)',
                      (first['id'], 9999))
        d = self.app.court_diagnostics(refresh=True)
        checks = {r['key']:r['count'] for r in d['checks']}
        self.assertEqual(d['verdict'], 'FAIL')
        self.assertEqual(checks['planner_cycle'], 1)
        self.assertEqual(checks['planner_dangling'], 1)

    def test_real_diagnostics_cache_and_stale(self):
        first = self.app.court_diagnostics(refresh=True)
        self.assertEqual(first['verdict'],'PASS')
        self.assertFalse(first['cached'])
        self.assertTrue(self.app.court_diagnostics()['cached'])
        with self.app.db() as c:
            c.execute("INSERT INTO knowledge_chunks(document_id,ordinal,text) VALUES(999,0,'PRIVATE_ORPHAN')")
            c.execute("UPDATE court_diagnostic_cache SET checked_at=0")
        state = self.app.court_operations_state('tester')['diagnostics']
        self.assertFalse(state['cached'])
        self.assertEqual(state['verdict'],'FAIL')
        self.assertEqual(next(r['count'] for r in state['checks'] if r['key']=='dangling_chunk'),1)
        self.assertNotIn('PRIVATE_ORPHAN',json.dumps(state))
        with self.app.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM knowledge_chunks WHERE document_id=999").fetchone()[0],1)
        with self.assertRaises(ValueError):
            self.app.court_diagnostics(refresh='yes')


if __name__ == '__main__':
    unittest.main()
