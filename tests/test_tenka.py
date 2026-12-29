import json, tempfile, time, unittest, threading, urllib.request, urllib.error
from pathlib import Path
from server import App, handler, ThreadingHTTPServer

class Mock:
    def __init__(self): self.calls=[]; self.gate=threading.Event()
    def models(self,key): return ["GigaChat/GigaChat-4-708B-A41","second"]
    def complete(self,key,model,messages):
        self.calls.append((model,messages)); self.gate.wait(1);return "Ответ"
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Mock();self.path=Path(self.tmp.name)/"test.db";self.a=App(self.path,self.p)
    def tearDown(self):
        self.p.gate.set()
        for _ in range(100):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM requests WHERE status='pending'").fetchone():break
            time.sleep(.01)
        self.tmp.cleanup()
    def ready(self):
        self.a.connect("test-only");self.a.select("GigaChat/GigaChat-4-708B-A41")
    def finish(self,id,agent):
        self.p.gate.set()
        for _ in range(100):
            r=self.a.request(id,agent)
            if r["status"]!="pending":return r
            time.sleep(.02)
        self.fail("pending")
    def test_isolation(self):
        self.a.save_memory("empress","личная тайна императрицы")
        m=self.a.save_memory("maid","личная тайна Мирай")[0]
        self.assertEqual(len(self.a.memories("empress")),1)
        with self.assertRaises(ValueError):self.a.delete_memory("empress",m["id"])
        with self.assertRaises(ValueError):self.a.save_memory("empress","подмена",m["id"])
        self.ready()
        p=self.a.preview("maid","Привет",True,True)
        s=json.dumps(p,ensure_ascii=False)
        self.assertIn("личная тайна Мирай",s);self.assertNotIn("личная тайна императрицы",s)
        self.assertEqual(self.p.calls,[])
        self.a.send(p["id"],"maid");self.finish(p["id"],"maid")
        self.assertEqual(len(self.a.history("maid")),2);self.assertEqual(self.a.history("empress"),[])
        self.assertEqual(App(self.path,self.p).memories("maid")[0]["text"],m["text"])
    def test_memory_explicit(self):
        self.ready();self.a.save_memory("maid","запись")
        p=self.a.preview("maid","Первое сообщение",False,False)
        self.assertNotIn("запись",json.dumps(p,ensure_ascii=False));self.assertEqual(len(p["messages"]),2)
    def test_duplicate(self):
        self.ready();p=self.a.preview("empress","Задача",True,False)
        self.a.send(p["id"],"empress");self.a.send(p["id"],"empress")
        self.assertEqual(self.finish(p["id"],"empress")["status"],"complete")
        self.a.send(p["id"],"empress");self.assertEqual(len(self.p.calls),1)
        self.assertEqual(len(self.a.history("empress")),2)
    def test_cross_persona(self):
        self.ready();p=self.a.preview("empress","Задача",True,False)
        with self.assertRaises(ValueError):self.a.send(p["id"],"maid")
        self.assertFalse(self.p.calls)
    def test_no_model_substitution(self):
        self.ready();p=self.a.preview("maid","Задача",True,False);self.a.select("second")
        with self.assertRaises(ValueError):self.a.send(p["id"],"maid")
        self.assertFalse(self.p.calls)
    def test_local_no_key(self):
        with self.assertRaises(ValueError):self.a.preview("empress","Задача",True,False)
        self.assertFalse(self.p.calls)
    def test_disconnect(self):
        self.ready();p=self.a.preview("maid","Задача",True,False);self.a.disconnect()
        with self.assertRaises(ValueError):self.a.send(p["id"],"maid")
        self.assertFalse(self.p.calls)
    def test_interrupted(self):
        with self.a.db() as c:c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('x','maid','m','q','pending')")
        b=App(self.path,self.p)
        self.assertEqual(b.request("x","maid")["status"],"unknown")
        self.assertFalse(self.p.calls)
    def test_memory_edit_delete(self):
        m=self.a.save_memory("maid","old")[0]
        self.assertEqual(self.a.save_memory("maid","new",m["id"])[0]["text"],"new")
        self.assertEqual(self.a.delete_memory("maid",m["id"]),[])
    def test_atlas_counts_and_confirmed_lessons(self):
        self.ready()
        self.a.save_memory("maid","Личная запись")
        initial=self.a.atlas()["agents"]
        self.assertEqual(initial[0]["counts"]["memory"],0)
        self.assertEqual(initial[1]["counts"]["memory"],1)
        p=self.a.preview("maid","Что помогло?",False,False)
        self.a.send(p["id"],"maid")
        self.assertEqual(self.a.atlas()["agents"][1]["counts"]["pending"],1)
        with self.assertRaises(ValueError):self.a.save_lesson("maid",p["id"],"helped","Слишком рано")
        self.finish(p["id"],"maid")
        with self.assertRaises(ValueError):self.a.save_lesson("empress",p["id"],"helped","Чужой результат")
        self.a.save_lesson("maid",p["id"],"helped","Урок только Мирай")
        local=self.a.atlas()["agents"][1]
        self.assertEqual(local["counts"]["lessons"],1)
        self.assertEqual(local["counts"]["complete"],1)
        self.assertEqual(self.a.atlas()["agents"][0]["counts"]["lessons"],0)
        p2=self.a.preview("maid","Следующий вопрос",False,False,True)
        self.assertIn("Урок только Мирай",json.dumps(p2,ensure_ascii=False))
        p3=self.a.preview("empress","Следующий вопрос",False,False,True)
        self.assertNotIn("Урок только Мирай",json.dumps(p3,ensure_ascii=False))
        self.a.save_lesson("maid",p["id"],"failed","Уточнённый урок")
        row=self.a.atlas()["agents"][1]["lessons"][0]
        self.assertEqual(row["outcome"],"failed")
        self.assertEqual(self.a.atlas()["agents"][1]["counts"]["lessons"],1)
        self.a.delete_lesson("maid",row["id"])
        self.assertEqual(self.a.atlas()["agents"][1]["counts"]["lessons"],0)
        self.assertEqual(len(self.p.calls),1)
    def test_map_settings_are_local_validated_and_persistent(self):
        from map_settings import DEFAULTS
        self.assertEqual(self.a.map_settings(),DEFAULTS)
        changed={**DEFAULTS,"palette":"ruby","spacing":115,"motion":0,"labels":False}
        self.a.save_map_settings(changed)
        self.assertEqual(App(self.path,self.p).map_settings(),changed)
        before=self.a.atlas()
        for bad in [{**changed,"spacing":999},{**changed,"palette":"bad"},{**changed,"labels":"false"},{**changed,"node_size":True},{"palette":"ruby"}]:
            with self.assertRaises(ValueError):self.a.save_map_settings(bad)
        self.assertEqual(self.a.map_settings(),changed)
        self.assertEqual(self.a.atlas(),before)
        self.assertFalse(self.p.calls)
    def test_old_ring_preferences_migrate(self):
        from map_settings import DEFAULTS
        old={k:v for k,v in DEFAULTS.items() if k not in ("slots","records")}
        old["palette"]="imperial"
        with self.a.db() as c:c.execute("INSERT INTO map_preferences(id,value) VALUES(1,?)",(json.dumps(old),))
        current=self.a.map_settings()
        self.assertEqual(current["palette"],"imperial")
        self.assertTrue(current["slots"])
        self.assertTrue(current["records"])
    def test_http(self):
        s=ThreadingHTTPServer(("127.0.0.1",0),handler(self.a));t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
        url=f"http://127.0.0.1:{s.server_port}"
        try:
            with urllib.request.urlopen(url+"/") as r:self.assertIn(self.a.token.encode(),r.read())
            q=urllib.request.Request(url+"/api/state",data=b"{}",headers={"X-Tenka":self.a.token,"Content-Type":"application/json"})
            with urllib.request.urlopen(q) as r:self.assertEqual(len(json.load(r)["agents"]),12)
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(url+"/api/state",data=b"{}"))
            self.assertEqual(e.exception.code,403)
        finally:s.shutdown();s.server_close();t.join()

if __name__=="__main__":unittest.main()
