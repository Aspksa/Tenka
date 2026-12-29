import tempfile,time,unittest
from pathlib import Path
from server import App
from core import KERNELS

class Fake:
    def __init__(self):self.calls=[]
    def models(self,key):return ["mock"]
    def complete(self,key,model,messages):
        self.calls.append(messages)
        return "Ответ персонажа."

class PersonaTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.db"
        self.fake=Fake()
        self.a=App(self.path,self.fake)
        self.a.connect("mock");self.a.select("mock")
    def tearDown(self):
        for i in range(300):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM requests WHERE status='pending'").fetchone():break
            time.sleep(.01)
        self.tmp.cleanup()
    def preview(self,q,agent="empress",history=True,**kw):
        return self.a.preview(agent,q,history,False,**kw)
    def finish(self,p,agent="empress"):
        self.a.send(p["id"],agent)
        for i in range(300):
            r=self.a.request(p["id"],agent)
            if r["status"]!="pending":
                self.assertEqual(r["status"],"complete");return r
            time.sleep(.01)
        self.fail("pending")
    def test_style_and_mode(self):
        self.assertEqual(len({self.a.persona_state(a)["style"]["voice"] for a in KERNELS}),12)
        self.assertIn("Величественная сдержанность",self.preview("Привет")["messages"][0]["content"])
        self.assertIn("Тёплая находчивость",self.preview("Привет","maid")["messages"][0]["content"])
        self.assertEqual(self.preview("Я взял тебя за руку")["mode"],"scene")
        self.assertEqual(self.preview("Я осторожно взял твою руку")["mode"],"scene")
        self.assertEqual(self.preview("Я обнял жену сегодня")["mode"],"chat")
        self.assertEqual(self.preview("Продолжи сцену для книги")["mode"],"chat")
        self.assertEqual(self.preview("Проверь сцену для книги")["mode"],"chat")
        self.assertEqual(self.preview("Я обнял тебя, проверь код")["mode"],"chat")
        self.assertEqual(self.preview("Я обнял тебя",mode="chat")["mode"],"chat")
        self.assertEqual(self.preview("Привет",mode="scene")["mode"],"scene")
        self.assertEqual(self.fake.calls,[])
    def test_scene_continuity_and_transition(self):
        p=self.preview("Я осторожно взял твою руку",mode="scene")
        self.finish(p)
        self.assertEqual(self.a.history("empress")[-1]["mode"],"scene")
        self.assertEqual(self.a.history("empress")[-1]["request_id"],p["id"])
        self.assertEqual(self.preview("Дальше")["mode"],"scene")
        self.assertEqual(self.preview("Дальше",history=False)["mode"],"chat")
        self.assertEqual(self.preview("Дальше","maid")["mode"],"chat")
        self.finish(self.preview("Проверь код"))
        self.assertEqual(self.preview("Дальше")["mode"],"chat")
        self.assertEqual(len(self.fake.calls),2)
    def test_confirmed_growth_scoped_revoke(self):
        p=self.preview("Сцена: чай в саду");self.finish(p)
        st=self.a.persona_lesson_save("empress",p["id"],"voice","Короче и без повторов")
        lesson=st["lessons"][0]
        self.assertTrue(lesson["active"])
        with self.assertRaises(ValueError):self.a.persona_lesson_save("maid",p["id"],"voice","Чужой урок")
        with self.assertRaises(ValueError):self.a.persona_lesson_save("empress","not-real","voice","Несуществующий ответ")
        self.assertNotIn("Короче и без повторов",str(self.preview("Привет")))
        selected=self.preview("Привет",include_persona=True)
        self.assertIn("Короче и без повторов",str(selected))
        self.assertNotIn("Короче и без повторов",str(self.preview("Привет","maid",include_persona=True)))
        self.a.persona_lesson_revoke("empress",lesson["id"])
        with self.assertRaises(ValueError):self.a.send(selected["id"],"empress")
        self.assertNotIn("Короче и без повторов",str(self.preview("Привет",include_persona=True)))
        reloaded=App(self.path,self.fake)
        self.assertFalse(reloaded.persona_state("empress")["lessons"][0]["active"])
        self.assertEqual(len(self.fake.calls),1)
    def test_public_search_permission_enforced_before_network(self):
        from unittest.mock import patch
        self.a.court_permission_set("guard","public_web_search",False)
        with patch.object(self.a,"_research_fetch") as fetch:
            with self.assertRaises(ValueError):self.a.research("новости","wiki_ru")
            fetch.assert_not_called()
        self.a.court_permission_set("guard","public_web_search",True)
        with patch.object(self.a,"_research_fetch",return_value={"query":{"search":[]}}) as fetch:
            self.assertEqual(self.a.research("новости","wiki_ru")["results"],[])
            fetch.assert_called_once()
    def test_explicit_correction_candidate_only_own_response(self):
        p=self.preview("Привет");self.finish(p)
        self.assertIsNone(self.a.persona_lesson_candidate("empress","Мне нравится сцена"))
        with self.assertRaises(ValueError):self.a.persona_lesson_candidate("maid","Урок характера: короче")
        x=self.a.persona_lesson_candidate("empress","Урок сцены: меньше описаний")
        self.assertEqual((x["request_id"],x["kind"],x["text"]),(p["id"],"scene","меньше описаний"))
        self.assertFalse(self.a.persona_state("empress")["lessons"])
        self.assertEqual(len(self.fake.calls),1)
    def test_legacy_history_never_fabricates_scene(self):
        with self.a.db() as c:
            c.execute("INSERT INTO messages(agent,role,text,model,created) VALUES('empress','assistant','Старинная сцена','mock',1)")
        reloaded=App(self.path,self.fake)
        self.assertIsNone(reloaded.history("empress")[0]["mode"])
        self.assertIsNone(reloaded.history("empress")[0]["request_id"])
        self.assertEqual(self.preview("Дальше")["mode"],"chat")
    def test_control_automatically_checks_actual_response(self):
        state=self.a.save_control_task("empress","Точный ответ","Контрольный вопрос","Ответ персонажа.","exact")
        id=state["controls"][0]["id"]
        p=self.preview("Контрольный вопрос")
        self.finish(p)
        control=next(x for x in self.a.court_learning_state("empress")["controls"] if x["id"]==id)
        self.assertEqual((control["total"],control["passed"]),(1,1))
        self.assertTrue(control["runs"][0]["predeclared"])
        self.assertEqual(len(self.fake.calls),1)
    def test_control_error_never_loses_received_response(self):
        from unittest.mock import patch
        p=self.preview("Тест результата")
        with patch.object(self.a,"auto_control_check",side_effect=RuntimeError("test")):
            r=self.finish(p)
        self.assertEqual(r["answer"],"Ответ персонажа.")
        self.assertEqual(self.a.history("empress")[-1]["text"],r["answer"])
        self.assertEqual(self.a.send(p["id"],"empress")["status"],"complete")
        self.assertEqual(len(self.fake.calls),1)
