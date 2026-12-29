import json,tempfile,time,threading,unittest
from pathlib import Path
from server import App
class Mock:
    def __init__(self):self.calls=[];self.fail_at=None;self.block_at=None;self.gate=threading.Event()
    def models(self,key):return ["mock","other"]
    def complete(self,key,model,messages):
        self.calls.append((model,messages))
        i=len(self.calls)
        if i==self.block_at:self.gate.wait(1)
        if i==self.fail_at:raise ValueError("private secret not exposed")
        if i==1:return "Аямэ: новый фрагмент для рукописи"
        return "Доклад проверяющей "+str(i)
class LiteraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Mock();self.path=Path(self.tmp.name)/"db";self.a=App(self.path,self.p);self.a.connect("test-only");self.a.select("mock")
        self.n=self.a.create_novel("Роман","ЗАМЫСЕЛ своей книги")
        self.id=self.n["novel"]["id"];self.part=self.a.novel_part(self.id,self.n["parts"][0]["id"])
        self.a.save_memory("chronicler","секретная личная память")
        self.a.create_novel("Другая книга","ЧУЖАЯ история")
    def tearDown(self):
        self.p.gate.set()
        for _ in range(120):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM novel_generations WHERE status='pending'").fetchone():break
            time.sleep(.02)
        self.tmp.cleanup()
    def preview(self,q="Канон и мотивация",**kw):
        return self.a.novel_preview(self.id,self.part["id"],"continue",q,**kw)
    def finish(self,id):
        self.p.gate.set()
        for _ in range(120):
            r=self.a.novel_generation(id)
            if r["status"]!="pending":return r
            time.sleep(.02)
        self.fail("pending")
    def test_selective_planning_and_manual(self):
        tests={"канон":"chronicler","мотивация":"advisor","ошибки":"tester","стиль и диалог":"mentor"}
        for q,a in tests.items():
            self.assertEqual(self.a.plan_literary_review("continue",q)[0]["agent"],a)
        self.assertEqual(len(self.a.plan_literary_review("continue","канон сюжет ошибки стиль")),2)
        self.assertEqual(self.a.plan_literary_review("continue","канон","mentor")[0]["agent"],"mentor")
        self.assertEqual(self.preview()["call_count"],1)
        self.assertFalse(self.p.calls)
    def test_real_calls_preview_privacy_and_duplicate(self):
        p=self.preview(council=True);self.assertEqual(p["call_count"],3)
        self.assertEqual({x["agent"] for x in p["review_calls"]},{"chronicler","advisor"})
        self.assertNotIn("секретная личная память",str(p));self.assertNotIn("ЧУЖАЯ",str(p));self.assertFalse(self.p.calls)
        self.a.novel_send(p["id"]);self.a.novel_send(p["id"]);r=self.finish(p["id"])
        self.assertEqual(len(self.p.calls),3);self.assertEqual(self.p.calls[0][1],p["messages"])
        for call,review in zip(self.p.calls[1:],p["review_calls"]):
            self.assertEqual(call[1][:-1],review["messages"][:-1])
            self.assertIn("Аямэ: новый фрагмент",call[1][-1]["content"]);self.assertNotIn("секретная личная память",str(call))
        self.assertTrue(all(x["status"]=="complete" for x in r["steps"]))
        self.assertEqual(self.a.novel_part(self.id,self.part["id"])["body"],"")
        self.assertNotIn("Аямэ: новый фрагмент",str(self.a.atlas()));self.assertNotIn("Доклад проверяющей",str(self.a.atlas()))
        self.assertEqual(self.a.history("chronicler"),[])
        self.a.apply_novel_generation(p["id"],self.part["revision"])
        self.assertIn("Аямэ",self.a.novel_part(self.id,self.part["id"])["body"])
        self.a.novel_send(p["id"]);self.assertEqual(len(self.p.calls),3)
    def test_active_actual_review_route_and_stop(self):
        self.p.block_at=2;p=self.preview(council=True);self.a.novel_send(p["id"])
        for _ in range(100):
            if len(self.p.calls)>=2:break
            time.sleep(.01)
        t=self.a.literary_tasks()[0];self.assertEqual(t["kind"],"literary")
        self.assertEqual(t["agent"],"writer")
        self.assertEqual([x["agent"] for x in t["steps"] if x["status"]=="pending"],["chronicler"])
        self.assertNotIn("новый фрагмент",str(t))
        self.a.disconnect();r=self.finish(p["id"]);self.assertEqual(len(self.p.calls),2)
        self.assertEqual(r["status"],"complete");self.assertIn("не завершился",r["error"]);self.assertIn("Аямэ",r["answer"])
        self.assertEqual([x["status"] for x in r["steps"]],["complete","complete","cancelled"])
    def test_failure_does_not_discard_author_or_repeat(self):
        self.p.fail_at=2;p=self.preview(council=True);self.a.novel_send(p["id"]);r=self.finish(p["id"])
        self.assertEqual(r["status"],"complete");self.assertEqual(len(self.p.calls),2)
        self.assertEqual([x["status"] for x in r["steps"]],["complete","unknown","cancelled"])
        self.assertNotIn("private secret",str(r));self.assertEqual(self.a.novel_part(self.id,self.part["id"])["body"],"")
        self.a.apply_novel_generation(p["id"],self.part["revision"])
        self.a.novel_send(p["id"]);self.assertEqual(len(self.p.calls),2)
    def test_reports_to_rewrite_and_local_feedback(self):
        p=self.preview(council=True,reviewer="mentor");self.a.novel_send(p["id"]);self.finish(p["id"])
        with self.assertRaises(ValueError):self.a.novel_preview(self.id,self.part["id"],"rewrite","",review_id=p["id"])
        updated=self.a.apply_novel_generation(p["id"],self.part["revision"])
        v=self.a.novel_preview(self.id,self.part["id"],"rewrite","Доработка",review_id=p["id"])
        self.assertIn("Доклад проверяющей",str(v));self.assertEqual(v["call_count"],1)
        s=self.a.save_literary_lesson(p["id"],"helped","Диалог лучше через поступки")
        lesson=s["literary_lessons"][0]
        with self.assertRaises(ValueError):self.a.novel_send(v["id"])
        fresh=self.a.novel_preview(self.id,self.part["id"],"rewrite","Диалог",council=True,reviewer="mentor",review_id=p["id"])
        self.assertIn("Диалог лучше через поступки",str(fresh))
        other=self.a.list_novels()[0]
        if other["id"]==self.id:other=self.a.list_novels()[1]
        otherpart=self.a.novel_state(other["id"])["parts"][0]["id"]
        self.assertNotIn("Диалог лучше через поступки",str(self.a.novel_preview(other["id"],otherpart,"continue","Диалог")))
        self.a.delete_literary_lesson(lesson["id"])
        self.assertNotIn("Диалог лучше через поступки",str(self.a.novel_preview(self.id,self.part["id"],"continue","Диалог")))
    def test_restart_after_author_durable(self):
        with self.a.db() as c:
            c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('run','writer','mock','Роман','pending')")
            c.execute("INSERT INTO novel_generations(id,novel_id,part_id,mode,model,revision,novel_revision,status,answer,created) VALUES('run',?,?,'continue','mock',1,1,'pending','Сохранённый авторский фрагмент',1)",(self.id,self.part["id"]))
            c.execute("INSERT INTO literary_steps(generation_id,ordinal,agent,request_id,status) VALUES('run',1,'writer','run','complete'),('run',2,'mentor','run:lit:mentor','pending'),('run',3,'tester','run:lit:tester','queued')")
        q=App(self.path,self.p);r=q.novel_generation("run")
        self.assertEqual(r["status"],"complete");self.assertIn("Сохранённый",r["answer"])
        self.assertEqual([x["status"] for x in r["steps"]],["complete","unknown","cancelled"])
        q.novel_send("run");self.assertFalse(self.p.calls)
