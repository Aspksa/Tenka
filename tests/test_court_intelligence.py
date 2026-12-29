"""Actual App integration: deterministic local routing, true live task state."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from server import App


class GateProvider:
    def __init__(self):
        self.lock=threading.Lock()
        self.calls=[]
        self.gate=threading.Event()
        self.fail_name=None
    def models(self,key):
        return ["mock","other"]
    def complete(self,key,model,messages):
        with self.lock:
            self.calls.append((model,[dict(m) for m in messages]))
            index=len(self.calls)
        if not self.gate.wait(5):
            raise RuntimeError("mock timeout")
        if self.fail_name and self.fail_name in messages[0]["content"]:
            raise RuntimeError("private secret must not escape")
        return f"Фактический доклад {index}"


class CourtIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.db"
        self.p=GateProvider();self.a=App(self.path,self.p)
        self.a.connect("mock-key");self.a.select("mock")
    def tearDown(self):
        self.p.gate.set()
        for _ in range(400):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM court_runs WHERE status='pending'").fetchone():break
            time.sleep(.01)
        self.tmp.cleanup()
    def wait_calls(self,n):
        for _ in range(300):
            if len(self.p.calls)>=n:return
            time.sleep(.01)
        self.fail("Provider calls did not start")
    def wait_result(self,id):
        for _ in range(400):
            r=self.a.court_status(id)
            if r["status"]!="pending":return r
            time.sleep(.01)
        self.fail("Court did not finish")
    def finish(self,id):
        self.p.gate.set()
        return self.wait_result(id)
    def parallel_preview(self,**kwargs):
        return self.a.court_preview("Сэйра, изучи документ. Акира, найди свежие новости.",**kwargs)
    def test_exact_split_and_real_parallel_barrier_global_metadata_only(self):
        p=self.parallel_preview()
        self.assertEqual(p["execution"],"parallel")
        self.assertEqual(p["call_count"],3)
        self.assertEqual([x["agent"] for x in p["calls"]],["librarian","scout","empress"])
        self.assertEqual(self.p.calls,[])
        for o in p["objectives"]:
            self.assertEqual(o["text"],p["question"][o["start"]:o["end"]])
        self.assertEqual(p["calls"][0]["messages"][-1]["content"],"Сэйра, изучи документ.")
        self.assertEqual(p["calls"][1]["messages"][-1]["content"],"Акира, найди свежие новости.")
        self.a.court_send(p["id"]);self.wait_calls(2)
        r=self.a.court_status(p["id"])
        self.assertEqual([s["status"] for s in r["steps"]],["pending","pending","queued"])
        self.assertTrue(all(s["started"] for s in r["steps"][:2]))
        self.assertEqual(self.a.court_send(p["id"])["status"],"pending")
        result=self.finish(p["id"])
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len(self.p.calls),3)
        actual=[messages for _,messages in self.p.calls[:2]]
        for x in p["calls"][:2]:self.assertIn(x["messages"],actual)
        final=self.p.calls[-1][1][-1]["content"]
        for s in result["steps"][:2]:
            self.assertIn(s["request_id"],final)
            self.assertIn(s["report"],final)
            self.assertIn(s["subtask"],final)
        self.assertTrue(all(s["finished"] for s in result["steps"]))
        projection=json.dumps(self.a.court_tasks(),ensure_ascii=False)
        self.assertNotIn(p["question"],projection)
        self.assertNotIn("Фактический доклад",projection)
        self.assertNotIn("изучи документ",projection)
        self.assertNotIn('"report"',projection)
        self.assertNotIn('"error"',projection)
        self.assertIn("Поручение двора",projection)
        self.a.court_send(p["id"])
        self.assertEqual(len(self.p.calls),3)
    def test_dependency_explicit_sequential_second_gets_actual_first_report(self):
        question="Сэйра, изучи документ. Затем Рэйна, сравни выводы на основе его доклада."
        p=self.a.court_preview(question,execution="parallel")
        self.assertEqual(p["execution"],"sequential")
        self.assertIn("Независимость",p["execution_note"])
        self.assertEqual(p["calls"][1]["depends_on"],["librarian"])
        self.assertIn("Будет подставлен реальный доклад",p["calls"][1]["messages"][-1]["content"])
        self.a.court_send(p["id"]);self.wait_calls(1)
        self.assertEqual([s["status"] for s in self.a.court_status(p["id"])["steps"]],["pending","queued","queued"])
        time.sleep(.08);self.assertEqual(len(self.p.calls),1)
        result=self.finish(p["id"]);self.assertEqual(result["status"],"complete")
        self.assertEqual(len(self.p.calls),3)
        dynamic=self.p.calls[1][1][-1]["content"]
        self.assertIn(result["steps"][0]["report"],dynamic)
        self.assertIn(result["steps"][0]["request_id"],dynamic)
        self.assertEqual(p["calls"][1]["messages"][:-1],self.p.calls[1][1][:-1])
    def test_implicit_conjunction_sequential_and_temporal_address_split(self):
        plan=self.a.plan_court("Изучи документацию и сравни риски архитектуры")
        self.assertEqual(plan["execution"],"sequential")
        self.assertEqual(len(plan["objectives"]),2)
        self.assertEqual(plan["agents"][1]["depends_on"],[plan["agents"][0]["id"]])
        p=self.a.court_preview("Акира, найди информацию, затем Рэйна, сопоставь источники",execution="parallel")
        self.assertEqual(p["execution"],"sequential")
        self.assertEqual([x["agent"] for x in p["calls"]],["scout","advisor","empress"])
        self.assertIn("найди информацию",p["calls"][0]["subtask"])
        self.assertNotIn("Рэйна",p["calls"][0]["subtask"])
        self.assertIn("сопоставь источники",p["calls"][1]["subtask"])
        self.assertNotIn("Акира",p["calls"][1]["subtask"])
        self.assertEqual(p["calls"][1]["depends_on"],["scout"])
        self.assertIn("Будет подставлен реальный доклад",p["calls"][1]["messages"][-1]["content"])
        self.assertEqual(self.p.calls,[])

    def test_partial_parallel_failure_preserves_success_no_synthesis(self):
        self.p.fail_name="Сэйра"
        p=self.parallel_preview()
        self.a.court_send(p["id"]);self.wait_calls(2)
        r=self.finish(p["id"])
        self.assertEqual(r["status"],"unknown")
        self.assertEqual([x["status"] for x in r["steps"]],["unknown","complete","cancelled"])
        self.assertTrue(r["steps"][1]["report"].startswith("Фактический доклад"))
        self.assertEqual(len(self.p.calls),2)
        self.assertNotIn("private secret",json.dumps(r))
        self.a.court_send(p["id"]);self.assertEqual(len(self.p.calls),2)
    def test_cancel_keeps_actual_in_flight_report_and_skips_synthesis(self):
        p=self.parallel_preview()
        self.a.court_send(p["id"]);self.wait_calls(2)
        cancel=self.a.court_cancel(p["id"])
        self.assertTrue(cancel["cancel_requested"])
        self.assertEqual(cancel["status"],"pending")
        self.assertEqual([s["status"] for s in cancel["steps"]],["pending","pending","cancelled"])
        r=self.finish(p["id"])
        self.assertEqual(r["status"],"unknown")
        self.assertEqual([s["status"] for s in r["steps"]],["complete","complete","cancelled"])
        self.assertEqual(len(self.p.calls),2)
        self.assertEqual(self.a.court_cancel(p["id"])["status"],"unknown")
    def test_two_confirmed_runs_active_and_third_or_ordinary_blocked(self):
        first=self.a.court_preview("Сэйра, прочти предоставленный текст.")
        second=self.a.court_preview("Акира, найди свежие новости.")
        third=self.a.court_preview("Кэйра, проверь безопасность.")
        self.a.court_send(first["id"]);self.wait_calls(1)
        self.a.court_send(second["id"]);self.wait_calls(2)
        pending=[r for r in self.a.court_tasks() if r["status"]=="pending"]
        self.assertEqual({r["id"] for r in pending},{first["id"],second["id"]})
        with self.assertRaises(ValueError):self.a.court_send(third["id"])
        normal=self.a.preview("maid","Привет",False,False)
        with self.assertRaises(ValueError):self.a.send(normal["id"],"maid")
        self.p.gate.set()
        self.assertEqual(self.wait_result(first["id"])["status"],"complete")
        self.assertEqual(self.wait_result(second["id"])["status"],"complete")
        self.assertEqual(len(self.p.calls),4)
    def test_recovery_of_parallel_pending_never_resurrects_or_retries(self):
        p=self.parallel_preview()
        self.a.court_send(p["id"]);self.wait_calls(2)
        recovered=App(self.path,self.p)
        r=recovered.court_status(p["id"])
        self.assertEqual(r["status"],"unknown")
        self.assertEqual([s["status"] for s in r["steps"]],["unknown","unknown","cancelled"])
        self.p.gate.set();time.sleep(.12)
        self.assertEqual(recovered.court_status(p["id"]),r)
        recovered.court_send(p["id"])
        self.assertEqual(len(self.p.calls),2)
    def test_explicit_and_unassigned_names_override_feedback(self):
        question="Проверь безопасность и сроки"
        self.assertEqual(self.a.plan_court(question)["agents"][0]["id"],"guard")
        # Unrated successful calls are not evidence of ability.
        with self.a.db() as c:
            for i in range(3):
                c.execute("INSERT INTO requests(id,agent,model,question,status,answer) VALUES(?, 'chancellor','mock',?,'complete','PRIVATE ANSWER')",(f"old-{i}",question))
        self.assertEqual(self.a.plan_court(question)["agents"][0]["id"],"guard")
        for i in range(3):self.a.save_lesson("chancellor",f"old-{i}","helped","PRIVATE LESSON")
        p=self.a.court_preview(question)
        chosen=p["agents"][0]
        self.assertEqual(chosen["id"],"chancellor")
        self.assertEqual(chosen["experience"]["matched"],3)
        self.assertNotIn("PRIVATE",json.dumps(p))
        self.assertEqual(self.a.plan_court("Кэйра, проверь безопасность и сроки")["agents"][0]["id"],"guard")
        n=self.a.plan_court("Кэйра, проверь безопасность. Сэйра, изучи документ. Акира, найди новости.")
        self.assertEqual(len(n["agents"]),2)
        self.assertTrue(any("Акира" in x["text"] for x in n["unassigned"]))
        # Removing the evidence invalidates the previously approved route.
        lesson=next(x for x in self.a.atlas()["agents"] if x["id"]=="chancellor")["lessons"][0]
        self.a.delete_lesson("chancellor",lesson["id"])
        with self.assertRaises(ValueError):self.a.court_send(p["id"])
        self.assertEqual(self.p.calls,[])
    def test_profile_shared_scope_and_version_invalidation(self):
        q="Кэйра, проверь безопасность данных"
        self.a.save_agent_profile("guard","GUARD STYLE","","")
        self.a.save_agent_profile("maid","MAID PRIVATE STYLE","","")
        self.a.save_agent_profile("empress","EMPRESS STYLE","","")
        self.a.save_user_preference("Безопасность данных","GUARD PREF",["guard"])
        self.a.save_user_preference("Безопасность данных","MAID PRIVATE PREF",["maid"])
        self.a.save_court_knowledge("Безопасность данных","GUARD FACT","owner","Автор утвердил",["guard"])
        self.a.save_court_knowledge("Безопасность данных","MAID PRIVATE FACT","owner","Автор утвердил",["maid"])
        p=self.a.court_preview(q)
        self.assertNotIn("GUARD STYLE",json.dumps(p));self.assertNotIn("GUARD FACT",json.dumps(p))
        p=self.a.court_preview(q,include_profile=True)
        text=json.dumps(p)
        self.assertIn("GUARD STYLE",text);self.assertIn("EMPRESS STYLE",text)
        self.assertNotIn("GUARD PREF",text);self.assertNotIn("MAID PRIVATE",text)
        p=self.a.court_preview(q,include_shared=True,include_own=True,include_profile=True)
        text=json.dumps(p)
        self.assertIn("GUARD PREF",text);self.assertIn("GUARD FACT",text);self.assertNotIn("MAID PRIVATE",text)
        self.assertTrue(any(x["source"]=="court_knowledge" for x in p["calls"][0]["source_refs"]))
        self.a.save_agent_profile("guard","CHANGED STYLE","","")
        with self.assertRaises(ValueError):self.a.court_send(p["id"])
        self.assertEqual(self.p.calls,[])

if __name__=="__main__":
    unittest.main()
