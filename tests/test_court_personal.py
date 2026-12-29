import json
from pathlib import Path
import tempfile
import time
import unittest
from datetime import datetime, timezone

from server import App


class NoCloud:
    def complete(self,*a): raise AssertionError('local tool called a model')
    def models(self,*a): raise AssertionError('local tool called a provider')


class PersonalCourtTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'court.db'
        self.app=App(self.path,NoCloud())

    def tearDown(self):
        self.temp.cleanup()

    def task(self,title,**kw):
        return next(t for t in self.app.court_task_save('maid',title,**kw)['tasks'] if t['title']==title)

    def test_calendar_week_timezone_and_priorities(self):
        # 2027-01-03 15:10 UTC: Sunday globally, Monday January 4 in Vladivostok.
        when=int(datetime(2027,1,3,15,10,tzinfo=timezone.utc).timestamp())
        a=self.task('Отчёт',due_at=when,priority=1)
        self.task('Прочитать',priority=3)
        view=self.app.court_calendar('chancellor','2027-01-04',600)
        self.assertEqual(view['week_start'],'2027-01-04')
        self.assertEqual(view['week_end'],'2027-01-10')
        self.assertEqual(view['days'][0]['tasks'][0]['id'],a['id'])
        self.assertEqual(view['priorities'][0]['id'],a['id'])
        self.assertEqual(len(view['undated']),1)
        utc=self.app.court_calendar('maid','2027-01-03',0)
        self.assertEqual(utc['days'][-1]['tasks'][0]['id'],a['id'])
        for args in (('maid','2027-02-29',0),('maid','2027-01-03',841),('tester',None,0)):
            with self.assertRaises(ValueError): self.app.court_calendar(*args)
        self.assertIn('agenda',self.app.court_operations_state('maid'))

    def test_notification_scope_revision_and_replay(self):
        self.task('Local notification',notes='SECRET_NOTE',due_at=int(time.time())-10)
        state=self.app.court_permission_state()
        self.assertFalse(next(c['allowed'] for c in state['capabilities'] if c['id']=='browser_reminders'))
        with self.assertRaises(ValueError): self.app.court_notification_preview('maid')
        with self.assertRaises(ValueError): self.app.court_permission_set('maid','browser_reminders',True)
        with self.assertRaises(ValueError): self.app.court_permission_set('guard','browser_reminders',1)
        with self.assertRaises(ValueError): self.app.court_permission_set('guard','execute_shell',True)
        revision=self.app.court_permission_set('guard','browser_reminders',True)['revision']
        p=self.app.court_notification_preview('maid')
        self.assertEqual(p['revision'],revision)
        self.assertNotIn('SECRET_NOTE',json.dumps(p))
        self.app.court_permission_set('guard','browser_reminders',False)
        self.app.court_permission_set('guard','browser_reminders',True)
        with self.assertRaises(ValueError): self.app.court_notification_confirm('maid',p['token'])
        next_p=self.app.court_notification_preview('maid')
        result=self.app.court_notification_confirm('maid',next_p['token'])
        self.assertEqual(result['items'],next_p['items'])
        self.assertFalse(self.app.court_notification_preview('maid')['items'])
        with self.assertRaises(ValueError): self.app.court_notification_confirm('maid',next_p['token'])
        restarted=App(self.path,NoCloud())
        self.assertFalse(restarted.court_notification_preview('maid')['items'])
        self.assertTrue(next(c['allowed'] for c in restarted.court_permission_state()['capabilities'] if c['id']=='browser_reminders'))

    def test_existing_capabilities_default_allow_and_revoke(self):
        caps={x['id']:x['allowed'] for x in self.app.court_permission_state()['capabilities']}
        self.assertTrue(caps['project_analysis'])
        self.assertTrue(caps['public_web_search'])
        f=[{'path':'readme.md','text':'hello'}]
        self.assertEqual(self.app.court_project_analyze(f)['totals']['files'],1)
        self.app.court_permission_set('guard','project_analysis',False)
        with self.assertRaises(ValueError): self.app.court_project_analyze(f)
        self.app.court_permission_set('guard','public_web_search',False)
        with self.assertRaises(ValueError): self.app.court_require_permission('public_web_search')
        r=App(self.path,NoCloud())
        with self.assertRaises(ValueError): r.court_project_analyze(f)
        self.app.court_permission_set('guard','project_analysis',True)
        self.assertEqual(self.app.court_project_analyze(f)['totals']['files'],1)

    def test_notification_stale_task_change(self):
        self.app.court_permission_set('guard','browser_reminders',True)
        task=self.task('Original',due_at=int(time.time())-10)
        p=self.app.court_notification_preview('maid')
        self.app.court_task_save('maid','Edited',due_at=task['due_at'],id=task['id'])
        with self.assertRaises(ValueError): self.app.court_notification_confirm('maid',p['token'])
        q=self.app.court_notification_preview('maid')
        self.assertEqual(q['items'][0]['title'],'Edited')
        self.app.court_task_status('maid',task['id'],'done')
        with self.assertRaises(ValueError): self.app.court_notification_confirm('maid',q['token'])

    def test_restricted_lesson_not_visible_to_other_roles(self):
        with self.app.db() as c:
            c.execute("INSERT INTO requests(id,agent,model,question,status,answer,error) VALUES('private-r','maid','mock','QUESTION','complete','ANSWER','')")
        self.app.save_lesson('maid','private-r','helped','RESTRICTED_LESSON_BODY')
        with self.app.db() as c:
            id=c.execute("SELECT id FROM lessons WHERE request_id='private-r'").fetchone()[0]
        self.app.share_lesson('maid',id,agents=['scout'])
        self.assertNotIn('RESTRICTED_LESSON_BODY',json.dumps(self.app.role_tools('mentor')))
        self.assertEqual(self.app._published_lessons(False,'engineer')['count'],0)
        self.assertEqual(self.app._published_lessons(True,'scout')['items'][0]['text'],'RESTRICTED_LESSON_BODY')
        recipe=self.app.save_recipe('engineer','Check scoped library',['shared_library'])[0]
        self.assertEqual(self.app.run_recipe('engineer',recipe['id'])['results'][0]['result']['count'],0)

    def test_diagnostics_detect_actual_orphans(self):
        clean=self.app.court_diagnostics(refresh=True)
        self.assertEqual(clean['verdict'],'PASS')
        with self.app.db() as c:
            c.execute("INSERT INTO court_request_clock VALUES('missing',100,99)")
            c.execute("INSERT INTO court_permissions VALUES('unknown_capability',1,100)")
        dirty=self.app.court_diagnostics(refresh=True)
        self.assertEqual(dirty['verdict'],'FAIL')
        checks={r['key']:r['count'] for r in dirty['checks']}
        self.assertEqual(checks['clock_orphan'],1)
        self.assertEqual(checks['clock_order'],1)
        self.assertEqual(checks['permission_unknown'],1)
        self.assertNotIn('unknown_capability',json.dumps(dirty))
        with self.app.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM court_request_clock WHERE request_id='missing'").fetchone()[0],1)

if __name__=='__main__': unittest.main()
