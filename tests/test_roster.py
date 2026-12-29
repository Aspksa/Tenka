"""New roster preserves old identities, scoped memory and actual routing."""
import tempfile,unittest,time
from pathlib import Path
from server import App
from core import KERNELS
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ["mock-free"]
    def complete(self,key,model,messages):
        self.calls.append((model,messages))
        return "Тестовый доклад"
class RosterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"db"
        self.p=Mock();self.a=App(self.path,self.p)
    def tearDown(self):self.tmp.cleanup()
    def test_roster_and_isolated_knowledge(self):
        self.assertEqual(len(KERNELS),12)
        for key in KERNELS:self.a.save_memory(key,"Изолированная записка "+key)
        for key in KERNELS:
            self.assertEqual(len(self.a.memories(key)),1)
            self.assertEqual(self.a.memories(key)[0]["text"],"Изолированная записка "+key)
        self.a.connect("test-only");self.a.select("mock-free")
        p=self.a.preview("writer","Записка",False,False,False,True)
        combined=str(p)
        self.assertIn("Изолированная записка writer",combined)
        self.assertNotIn("Изолированная записка chronicler",combined)
        self.assertFalse(self.p.calls)
        reopened=App(self.path,self.p)
        self.assertEqual(len(reopened.atlas()["agents"]),12)
        self.assertEqual(reopened.memories("empress")[0]["text"],"Изолированная записка empress")
    def test_specialist_routes(self):
        cases=[
            ("Юкина, хронология событий","chronicler"),
            ("Аямэ, напиши сцену романа","writer"),
            ("Хикари, обучение на уроках","mentor"),
            ("Каори, воспроизведи тест ошибки","tester"),
            ("Сакура, сроки и приоритеты","chancellor"),
            ("Хотару, автоматизация инструмента","engineer"),
            ("Составь хронологию событий","chronicler"),
            ("Напиши роман и диалоги","writer"),
            ("Подготовь упражнения для обучения навыку","mentor"),
            ("Найди баг, тест, регрессии","tester"),
            ("Зависимости и приоритеты этапов","chancellor"),
            ("Интеграция API и автоматизация","engineer")]
        for query,want in cases:
            with self.subTest(query=query):
                r=self.a.plan_court(query)
                self.assertEqual(r["agents"][0]["id"],want)
                self.assertLessEqual(r["call_count"],3)
    def test_actual_specialist_court_and_histories(self):
        self.a.connect("test-only");self.a.select("mock-free")
        p=self.a.court_preview("Каори и Хотару, тест автоматизации")
        self.assertEqual({x["agent"] for x in p["calls"]},{"engineer","tester","empress"})
        self.assertEqual(self.p.calls,[])
        self.a.court_send(p["id"]);self.a.court_send(p["id"])
        for _ in range(100):
            r=self.a.court_status(p["id"])
            if r["status"]!="pending":break
            time.sleep(.02)
        self.assertEqual(r["status"],"complete")
        self.assertEqual(len(self.p.calls),3)
        for key in ("tester","engineer","empress"):
            self.assertEqual(len(self.a.history(key)),2)
        self.assertEqual(self.a.history("writer"),[])
        self.assertEqual(self.a.history("maid"),[])
