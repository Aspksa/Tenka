"""Court workflow: true calls, strict preview/confirmation, durable reports."""
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from core import KERNELS
from court import CourtMixin


class MockCourtProvider:
    def __init__(self):
        self.calls = []
        self.gate = threading.Event()
        self.fail_at = None
        self.answer = "Доклад"
    def models(self,key):
        return ["selected", "other"]
    def complete(self,key,model,messages):
        self.calls.append((key,model,messages))
        n = len(self.calls)
        if not self.gate.wait(3):
            raise RuntimeError("Mock timed out")
        if n == self.fail_at:
            raise RuntimeError("secret-token must not be persisted")
        return f"{self.answer} {n}"


class Harness(CourtMixin):
    def __init__(self, path, provider):
        self.path = Path(path)
        self.provider = provider
        self.key = "secret-token"
        self.model = "selected"
        self.models = ["selected", "other"]
        self.lock = threading.RLock()
        self.shared = []
        with self.db() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, agent TEXT NOT NULL, model TEXT NOT NULL, question TEXT NOT NULL, status TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, agent TEXT NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, model TEXT NOT NULL, created INTEGER NOT NULL);
            """)
            self.init_court(c)
    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path,timeout=10)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()
    def retrieve_knowledge(self, agent, question):
        return {"results":[{"source":"memory","agent":agent,"source_id":7,"text":"private-only"}]+self.shared}


class CourtTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = MockCourtProvider()
        self.a = Harness(Path(self.tmp.name)/"test.db", self.p)
        self.kernels = patch.dict(KERNELS, {k: {"name":k,"role":k,"canon":"canon:"+k}
                                        for k in ("empress","maid","guard","librarian","scout","advisor")})
        self.kernels.start()
        self.addCleanup(self.kernels.stop)
    def tearDown(self):
        self.p.gate.set()
        for _ in range(200):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM court_runs WHERE status='pending'").fetchone():
                    break
            time.sleep(.01)
        self.tmp.cleanup()
    def finish(self,id):
        self.p.gate.set()
        for _ in range(300):
            result = self.a.court_status(id)
            if result["status"] != "pending":
                return result
            time.sleep(.01)
        self.fail("PENDING")
    def wait_calls(self,n):
        for _ in range(200):
            if len(self.p.calls) >= n:
                return
            time.sleep(.01)
        self.fail("Calls not started")
    def test_plan_and_preview_never_invoke_provider(self):
        plan = self.a.plan_court("Разведчица, проверь свежие новости и сравни источники, советница.")
        self.assertEqual({x["id"] for x in plan["agents"]},{"scout","advisor"})
        self.assertEqual(plan["call_count"],3)
        p = self.a.court_preview(plan["question"])
        self.assertEqual(p["call_count"],3)
        self.assertEqual(p["calls"][-1]["agent"],"empress")
        self.assertNotIn("secret-token",json.dumps(p))
        self.assertNotIn("private-only",json.dumps(p))
        self.assertEqual(self.p.calls,[])
        self.assertEqual(self.a.court_tasks(),[])
    def test_route_specialists_and_opt_in_default(self):
        self.assertEqual(self.a.plan_court("Начальница гвардии, защита данных")["agents"][0]["id"],"guard")
        self.assertEqual(self.a.plan_court("Библиотекарь: прочти документ")["agents"][0]["id"],"librarian")
        self.assertEqual(self.a.plan_court("Привет")["agents"][0]["id"],"maid")
        self.assertEqual(self.a.plan_court("Акира, собери для меня данные")["agents"][0]["id"],"scout")
        self.assertEqual(self.a.plan_court("Сэйра, посмотри на это")["agents"][0]["id"],"librarian")
        for bad in ("", " "*3, None, "a"*8001):
            with self.assertRaises(ValueError):
                self.a.plan_court(bad)
    def test_real_calls_duplicate_confirmation_and_provenance(self):
        self.a.shared = [{"source":"shared","source_id":1,"agent":"guard","text":"shared lesson","outcome":"helped"}]
        p = self.a.court_preview("Мирай, составь список. Советница, сравни варианты.",True)
        # Caller can't mutate the stored preview.
        p["calls"][0]["messages"][-1]["content"] = "tampered"
        first = self.a.court_send(p["id"])
        self.wait_calls(1)
        self.assertEqual(first["model"],"selected")
        duplicate = self.a.court_send(p["id"])
        self.assertEqual(duplicate["status"],"pending")
        result = self.finish(p["id"])
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len(result["steps"]),3)
        self.assertTrue(all(x["status"]=="complete" for x in result["steps"]))
        self.assertEqual(len(self.p.calls),3)
        self.a.court_send(p["id"])
        self.assertEqual(len(self.p.calls),3)
        rendered = [json.dumps(msgs,ensure_ascii=False) for _,_,msgs in self.p.calls]
        self.assertIn("shared lesson",rendered[0])
        self.assertNotIn("tampered",str(rendered))
        self.assertNotIn("private-only",str(rendered))
        self.assertIn("Доклад 1",rendered[-1])
        self.assertIn("Доклад 2",rendered[-1])
        self.assertIn(result["steps"][0]["request_id"],rendered[-1])
        self.assertTrue(all(model=="selected" for _,model,_ in self.p.calls))
        with self.a.db() as c:
            rows = list(c.execute("SELECT agent,status,answer FROM requests"))
            self.assertEqual(len(rows),3)
            self.assertTrue(all(x["status"]=="complete" for x in rows))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM messages").fetchone()[0],6)
        b = Harness(self.a.path,self.p)
        self.assertEqual(b.court_status(p["id"]),result)
    def test_model_changed_revocation_and_blocked_normal_request(self):
        p = self.a.court_preview("Мирай, помоги")
        self.a.model = "other"
        with self.assertRaises(ValueError):
            self.a.court_send(p["id"])
        self.a.model = "selected"
        self.a.shared = [{"source":"shared","source_id":1,"agent":"guard","text":"shared lesson"}]
        p = self.a.court_preview("Мирай, помоги",True)
        self.a.shared = []
        with self.assertRaises(ValueError):
            self.a.court_send(p["id"])
        p = self.a.court_preview("Мирай, помоги")
        with self.a.db() as c:
            c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('normal','maid','selected','q','pending')")
        with self.assertRaises(ValueError):
            self.a.court_send(p["id"])
        self.assertFalse(self.p.calls)
    def test_failure_no_retry_or_secret_leak(self):
        self.p.fail_at = 1
        p = self.a.court_preview("Мирай и советница")
        self.a.court_send(p["id"])
        result = self.finish(p["id"])
        self.assertEqual(result["status"],"unknown")
        self.assertEqual([x["status"] for x in result["steps"]],["unknown","cancelled","cancelled"])
        self.assertNotIn("secret-token",json.dumps(result))
        self.a.court_send(p["id"])
        self.assertEqual(len(self.p.calls),1)
    def test_disconnect_mid_run_blocks_remaining_calls(self):
        p = self.a.court_preview("Мирай и советница")
        self.a.court_send(p["id"])
        self.wait_calls(1)
        self.a.key = ""
        result = self.finish(p["id"])
        self.assertEqual([x["status"] for x in result["steps"]],["complete","cancelled","cancelled"])
        self.assertEqual(result["status"],"unknown")
        self.assertEqual(len(self.p.calls),1)
    def test_interrupted_recovery_never_calls(self):
        with self.a.db() as c:
            c.execute("INSERT INTO court_runs(id,model,question,status,created) VALUES('x','selected','q','pending',1)")
            c.execute("INSERT INTO court_steps(run_id,ordinal,agent,request_id,status) VALUES('x',1,'maid','x:maid','pending')")
            c.execute("INSERT INTO court_steps(run_id,ordinal,agent,request_id,status) VALUES('x',2,'empress','x','queued')")
            for id,agent in (("x","empress"),("x:maid","maid")):
                c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES(?,?,'selected','q','pending')",(id,agent))
        b = Harness(self.a.path,self.p)
        r = b.court_status("x")
        self.assertEqual(r["status"],"unknown")
        self.assertEqual([x["status"] for x in r["steps"]],["unknown","cancelled"])
        with b.db() as c:
            self.assertEqual({x["status"] for x in c.execute("SELECT status FROM requests")},{"unknown"})
        b.court_send("x")
        self.assertFalse(self.p.calls)

class IntegratedCourtTests(unittest.TestCase):
    def test_real_roles_and_revoked_shared_context(self):
        from server import App
        with tempfile.TemporaryDirectory() as directory:
            provider = MockCourtProvider()
            provider.gate.set()
            app = App(Path(directory)/"real.db",provider)
            app.connect("secret-token")
            app.select("selected")
            # Establish a confirmed source, without additional provider calls.
            with app.db() as c:
                c.execute("INSERT INTO requests(id,agent,model,question,status,answer) VALUES('seed','maid','selected','q','complete','a')")
            app.save_lesson("maid","seed","helped","Безопасность данных и проверка новостей")
            lesson = next(x for x in app.atlas()["agents"] if x["id"]=="maid")["lessons"][0]
            shared = app.share_lesson("maid",lesson["id"])[0]
            app.save_memory("guard","Безопасность данных: личная тайна")
            app.save_memory("scout","Проверка новостей: личная тайна разведчицы")
            question = "Начальница гвардии и разведчица, безопасность данных и проверка новостей"
            p = app.court_preview(question,True)
            self.assertEqual(p["call_count"],3)
            self.assertEqual({x["agent"] for x in p["calls"][:-1]},{"guard","scout"})
            rendered = json.dumps(p,ensure_ascii=False)
            self.assertIn("Кэйра",rendered)
            self.assertIn("Акира",rendered)
            self.assertIn("Безопасность данных и проверка новостей",rendered)
            self.assertNotIn("личная тайна",rendered)
            # Edit the source lesson, which atomically revokes the publication.
            app.save_lesson("maid","seed","failed","Изменённый урок")
            self.assertEqual(app.shared_library(),[])
            with self.assertRaises(ValueError):
                app.court_send(p["id"])
            self.assertEqual(provider.calls,[])
            # Republish the new lesson and revoke it manually before confirmation.
            app.save_lesson("maid","seed","helped","Безопасность данных и проверка новостей")
            shared = app.share_lesson("maid",lesson["id"])[0]
            p = app.court_preview(question,True)
            app.revoke_shared(shared["id"])
            with self.assertRaises(ValueError):
                app.court_send(p["id"])
            self.assertEqual(provider.calls,[])
            # New approved preview can run; every actual provider call is counted.
            p = app.court_preview(question,False)
            app.court_send(p["id"])
            for _ in range(300):
                r = app.court_status(p["id"])
                if r["status"]!="pending":break
                time.sleep(.01)
            self.assertEqual(r["status"],"complete")
            self.assertEqual(len(provider.calls),3)
            self.assertEqual([x["agent"] for x in r["steps"]],
                             [x["agent"] for x in p["calls"]])
            self.assertTrue(all(x["status"]=="complete" for x in r["steps"]))
            self.assertEqual(len(app.history("guard")),2)
            self.assertEqual(len(app.history("scout")),2)
            self.assertEqual(len(app.history("empress")),2)
            self.assertEqual(app.history("maid"),[])
            self.assertNotIn("личная тайна",json.dumps(provider.calls,ensure_ascii=False))

if __name__ == "__main__":
    unittest.main()
