"""Difficulty, explicit bounded review and source-backed literal comparison."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from server import App


class CompareProvider:
    def __init__(self):
        self.calls=[]
        self.gate=threading.Event()
        self.lock=threading.Lock()
    def models(self,key):return ["mock"]
    def complete(self,key,model,messages):
        with self.lock:
            self.calls.append([dict(m) for m in messages])
            index=len(self.calls)
        if not self.gate.wait(5):raise RuntimeError("timeout")
        if index<=2:
            return f"Общая оговорка о данных\nСтоимость: {10*index} руб"
        return "Вывод на основе обоих докладов"


class IntelligenceDispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.p=CompareProvider()
        self.a=App(Path(self.tmp.name)/"test.db",self.p)
        self.a.connect("mock-key");self.a.select("mock")
    def tearDown(self):
        self.p.gate.set()
        for _ in range(400):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM court_runs WHERE status='pending'").fetchone():break
            time.sleep(.01)
        self.tmp.cleanup()
    def wait(self,condition):
        for _ in range(400):
            if condition():return
            time.sleep(.01)
        self.fail("timeout")
    def test_difficulty_local_and_plan_condition(self):
        simple=self.a.plan_court("Привет!")
        self.assertEqual(simple["difficulty"]["recommended_mode"],"direct")
        p=self.a.plan_court("Сэйра, изучи документ. Затем Рэйна, сравни выводы на основе его доклада, если данные полные.")
        self.assertEqual(p["difficulty"]["level"],"complex")
        self.assertTrue(p["conditions"])
        for condition in p["conditions"]:
            self.assertEqual(condition["text"],p["question"][condition["start"]:condition["end"]])
        self.assertEqual(p["execution"],"sequential")
        self.assertEqual(p["local_plan"][1]["depends_on"],["librarian"])
        self.assertEqual(p["local_plan"][-1]["depends_on"],["librarian","advisor"])
        self.assertEqual(len(self.p.calls),0)
    def test_true_independent_review_actual_comparison(self):
        p=self.a.court_preview("Проверь логические риски решения",verify=True)
        self.assertTrue(p["verification"]["enabled"])
        self.assertEqual(p["execution"],"parallel")
        self.assertEqual(p["call_count"],3)
        self.assertEqual(p["calls"][0]["subtask"],p["calls"][1]["subtask"])
        self.assertFalse(any(c["depends_on"] for c in p["calls"][:-1]))
        self.assertEqual(len(self.p.calls),0)
        self.a.court_send(p["id"])
        self.wait(lambda:len(self.p.calls)==2)
        self.assertEqual(self.a.court_status(p["id"])["report_comparison"]["status"],"insufficient")
        self.p.gate.set()
        self.wait(lambda:self.a.court_status(p["id"])["status"]!="pending")
        r=self.a.court_status(p["id"])
        self.assertEqual(r["status"],"complete")
        self.assertEqual(r["verification"],p["verification"])
        self.assertEqual(r["report_comparison"]["literal_matches"],["Общая оговорка о данных"])
        diff=r["report_comparison"]["literal_differences"][0]
        self.assertEqual(diff["label"],"стоимость")
        self.assertEqual({x["value"] for x in diff["values"]},{"10","20"})
        self.assertEqual({x["request_id"] for x in diff["values"]},{s["request_id"] for s in r["steps"][:-1]})
        self.assertIn("Стоимость",self.p.calls[-1][-1]["content"])
        self.assertNotIn("Стоимость",str(self.a.court_tasks()))
        self.a.court_send(p["id"]);self.assertEqual(len(self.p.calls),3)
    def test_dependency_or_budget_not_overridden(self):
        p=self.a.plan_court("Сэйра, изучи документ. Затем Рэйна, проверь выводы.",verify=True)
        self.assertFalse(p["verification"]["enabled"])
        self.assertEqual(p["execution"],"sequential")
        self.assertEqual(p["call_count"],3)
        p=self.a.plan_court("Мирай, помоги с письмом",execution="sequential",verify=True)
        self.assertFalse(p["verification"]["enabled"])
        self.assertEqual(p["call_count"],2)
    def test_automatic_narrow_risk_review_and_opt_out(self):
        p=self.a.plan_court("Проверь безопасность доступа если доступ разрешён, иначе проверь разрешения.")
        self.assertTrue(p["verification"]["enabled"])
        self.assertEqual(p["call_count"],3)
        p=self.a.plan_court("Мирай, подготовь письмо, если есть условия безопасности")
        self.assertFalse(p["verification"]["enabled"])
        self.assertEqual(p["call_count"],2)
        self.assertEqual(self.p.calls,[])
    def test_strategy_preview_separate_scope_and_stale(self):
        strategy_rev=[1]
        def scope(c,agent,question,include_shared=False,include_own=True):
            rows=[]
            if include_own:rows.append({"id":1,"version":strategy_rev[0],"text":"own-only lesson"})
            if include_shared:rows.append({"id":2,"version":strategy_rev[0],"text":"shared-only lesson"})
            return rows
        self.a.strategy_context=scope
        plain=self.a.court_preview("Мирай, подготовь письмо")
        self.assertNotIn("own-only lesson",str(plain))
        self.assertNotIn("shared-only lesson",str(plain))
        shared=self.a.court_preview("Мирай, подготовь письмо",include_shared=True)
        self.assertIn("shared-only lesson",str(shared["calls"][0]["messages"]))
        self.assertNotIn("own-only lesson",str(shared))
        self.assertIn({"source":"strategy","source_id":2,"version":1,"agent":None,"request_id":None},shared["calls"][0]["source_refs"])
        self.assertNotIn("shared-only lesson",str(shared["calls"][-1]))
        private=self.a.court_preview("Мирай, подготовь письмо",include_own=True)
        self.assertIn("own-only lesson",str(private))
        self.assertNotIn("shared-only lesson",str(private))
        strategy_rev[0]=2
        with self.assertRaises(ValueError):self.a.court_send(shared["id"])
        self.assertEqual(self.p.calls,[])
    def test_real_strategy_scope_and_revocation(self):
        for agent,id_ in (("maid","lesson-maid"),("advisor","lesson-advisor")):
            with self.a.db() as c:
                c.execute("INSERT INTO requests(id,agent,model,question,status,answer) VALUES(?,?,?,?,'complete',?)",
                          (id_,agent,"mock","Подготовь письмо","PRIVATE-SOURCE-"+agent))
            self.a.save_lesson(agent,id_,"helped","PRIVATE-LESSON-"+agent)
            self.a.save_strategy(agent,"Письмо","Подготовь письмо: "+agent+"-approved-method",id_)
        strategy=self.a.court_learning_state("advisor")["strategies"][0]
        self.a.share_strategy("advisor",strategy["id"],["maid"])
        q="Мирай, подготовь письмо"
        shared=self.a.court_preview(q,include_shared=True)
        self.assertIn("advisor-approved-method",str(shared["calls"][0]))
        self.assertNotIn("maid-approved-method",str(shared))
        self.assertNotIn("PRIVATE-",str(shared))
        self.assertTrue(any(x["source"]=="strategy" and x["source_id"]==strategy["id"] for x in shared["calls"][0]["source_refs"]))
        private=self.a.court_preview(q,include_own=True)
        self.assertIn("maid-approved-method",str(private))
        self.assertNotIn("advisor-approved-method",str(private))
        self.a.revoke_strategy("advisor",strategy["id"])
        with self.assertRaises(ValueError):self.a.court_send(shared["id"])
        self.assertEqual(self.p.calls,[])
