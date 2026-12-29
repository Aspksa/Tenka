import json,tempfile,time,threading,unittest
from pathlib import Path
from server import App
class Mock:
    def __init__(self):self.calls=[];self.gate=threading.Event()
    def models(self,key):return ["mock","other"]
    def complete(self,key,model,messages):
        self.calls.append((model,messages));self.gate.wait(1)
        return "Антон тихо вошёл в сад."
class NovelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"db";self.p=Mock();self.a=App(self.path,self.p)
    def tearDown(self):
        self.p.gate.set()
        for _ in range(100):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM novel_generations WHERE status='pending'").fetchone():break
            time.sleep(.02)
        self.tmp.cleanup()
    def new(self,title="Королева",premise="Антон встретил лисицу."):
        n=self.a.create_novel(title,premise);return n["novel"]["id"],self.a.novel_part(n["novel"]["id"],n["parts"][0]["id"])
    def save(self,n,p,body="Текст",summary="Краткое содержание",facts="",intent=""):
        return self.a.save_novel_part(n,p["id"],p["revision"],p["title"],intent,body,summary,facts)
    def ready(self):self.a.connect("test-only");self.a.select("mock")
    def finish(self,id):
        self.p.gate.set()
        for _ in range(100):
            r=self.a.novel_generation(id)
            if r["status"]!="pending":return r
            time.sleep(.02)
        self.fail("pending")
    def test_isolation_and_restart(self):
        n,p=self.new();n2,p2=self.new("Чужая книга","Тайна другого романа")
        p=self.save(n,p,"Первый текст","Антон встретил лекаря","Антон · профессия: хирург")
        self.a.accept_novel_part(n,p["id"],p["revision"])
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"хирург")
        self.assertEqual(self.a.novel_state(n2)["canon"],[])
        with self.assertRaises(ValueError):self.a.novel_part(n2,p["id"])
        q=App(self.path,self.p);self.assertEqual(q.novel_part(n,p["id"])["body"],"Первый текст")
        self.assertFalse(self.p.calls)
    def test_canon_conflict_dated_and_reopen(self):
        n,p=self.new();s=self.a.novel_state(n);self.a.save_novel(n,s["novel"]["revision"],"Королева","Замысел","Королева · хвосты: 30")
        p=self.save(n,p,"Сцена","Поднялась корона","Королева · хвосты: 35")
        with self.assertRaisesRegex(ValueError,"Изменения канона"):self.a.accept_novel_part(n,p["id"],p["revision"])
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"30")
        s=self.a.accept_novel_part(n,p["id"],p["revision"],True)
        self.assertEqual(s["canon"][0]["value"],"35");self.assertEqual(s["changes"][0]["before"],"30")
        # No future event appears in memory before this part.
        self.assertEqual(self.a.novel_context(n,p["id"])["canon"][0]["value"],"30")
        accepted=self.a.novel_part(n,p["id"])
        with self.assertRaises(ValueError):self.save(n,accepted,"переписано")
        self.a.reopen_novel_part(n,p["id"],accepted["revision"])
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"30")
        self.assertEqual(self.a.novel_part(n,p["id"])["body"],"Сцена")
    def test_chronological_parts_and_export(self):
        n,p=self.new();p=self.save(n,p,"Первая сцена","Антон пришёл","");self.a.accept_novel_part(n,p["id"],p["revision"])
        next=self.a.new_novel_part(n);self.assertEqual((next["chapter"],next["part"]),(1,2))
        with self.assertRaises(ValueError):self.a.new_novel_part(n)
        with self.assertRaises(ValueError):self.a.reopen_novel_part(n,p["id"],p["revision"]+1)
        next=self.save(n,next,"Вторая сцена","Разговор","");self.a.accept_novel_part(n,next["id"],next["revision"])
        third=self.a.new_novel_part(n,True);self.assertEqual((third["chapter"],third["part"]),(2,1))
        third=self.save(n,third,"Не принятый текст")
        out=self.a.export_novel(n)["text"];self.assertIn("Первая сцена",out);self.assertIn("Вторая сцена",out);self.assertNotIn("Не принятый",out)
    def test_exact_context_and_real_one_call(self):
        n,p=self.new();p=self.save(n,p,"Первый текст","Антон встретил лекаря","Антон · профессия: хирург");self.a.accept_novel_part(n,p["id"],p["revision"])
        nxt=self.a.new_novel_part(n);n2,p2=self.new("Чужая книга","СЕКРЕТ другого романа")
        self.a.save_memory("writer","ЛИЧНАЯ ТАЙНА вне романа")
        self.ready();v=self.a.novel_preview(n,nxt["id"],"continue","Антон идёт к лекарю")
        dumped=json.dumps(v,ensure_ascii=False)
        self.assertIn("хирург",dumped);self.assertIn("Антон встретил лекаря",dumped);self.assertNotIn("СЕКРЕТ",dumped);self.assertNotIn("ЛИЧНАЯ ТАЙНА",dumped)
        self.assertEqual(self.p.calls,[]);self.a.novel_send(v["id"]);self.a.novel_send(v["id"]);result=self.finish(v["id"])
        self.assertEqual(len(self.p.calls),1);self.assertEqual(self.p.calls[0][1],v["messages"])
        self.assertEqual(self.a.novel_part(n,nxt["id"])["body"],"")
        updated=self.a.apply_novel_generation(v["id"],nxt["revision"])
        self.assertIn("Антон тихо",updated["body"])
        self.a.apply_novel_generation(v["id"],nxt["revision"])
        self.assertEqual(len(self.p.calls),1);self.assertEqual(updated["body"].count("Антон"),1)
        self.assertEqual(self.a.history("writer"),[])
    def test_stale_preview_and_candidate_preserve_edits(self):
        n,p=self.new();self.ready();v=self.a.novel_preview(n,p["id"],"continue")
        p=self.save(n,p,"Ручное редактирование")
        with self.assertRaises(ValueError):self.a.novel_send(v["id"])
        self.assertFalse(self.p.calls);v=self.a.novel_preview(n,p["id"],"continue");self.a.novel_send(v["id"]);self.finish(v["id"])
        p=self.save(n,p,"Новый черновик")
        with self.assertRaises(ValueError):self.a.apply_novel_generation(v["id"],p["revision"])
        self.assertEqual(self.a.novel_part(n,p["id"])["body"],"Новый черновик")
        self.assertIn("Антон",self.a.novel_generation(v["id"])["answer"])
    def test_review_never_overwrites_and_model_changes(self):
        n,p=self.new();p=self.save(n,p);self.ready();v=self.a.novel_preview(n,p["id"],"review");self.a.select("other")
        with self.assertRaises(ValueError):self.a.novel_send(v["id"])
        v=self.a.novel_preview(n,p["id"],"review");self.a.novel_send(v["id"]);self.finish(v["id"])
        with self.assertRaises(ValueError):self.a.apply_novel_generation(v["id"],p["revision"])
        self.assertEqual(self.a.novel_part(n,p["id"])["body"],"Текст")
    def test_pending_restart_unknown_and_no_repeat(self):
        n,p=self.new()
        with self.a.db() as c:
            c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('pending','writer','mock','Роман','pending')")
            c.execute("INSERT INTO novel_generations(id,novel_id,part_id,mode,model,revision,novel_revision,status,created) VALUES('pending',?,?,'continue','mock',1,1,'pending',1)",(n,p["id"]))
        q=App(self.path,self.p);self.assertEqual(q.novel_generation("pending")["status"],"unknown")
        q.novel_send("pending");self.assertFalse(self.p.calls)
    def test_limits_and_draft_facts(self):
        n,p=self.new();p=self.save(n,p,"Текст","Описание","ещё не дописано")
        with self.assertRaises(ValueError):self.a.accept_novel_part(n,p["id"],p["revision"])
        with self.assertRaises(ValueError):self.save(n,p,"x"*24001)
        self.assertEqual(self.a.novel_part(n,p["id"])["facts"],"ещё не дописано")
    def test_provider_rejects_truncated_completion(self):
        from server import Provider
        provider=Provider()
        provider.call=lambda *args:{"choices":[{"finish_reason":"length","message":{"content":"оборванная сцена"}}]}
        with self.assertRaises(ValueError):provider.complete_novel("key","m",[])
        provider.call=lambda *args:{"choices":[{"finish_reason":"stop","message":{"content":"цельная сцена"}}]}
        self.assertEqual(provider.complete_novel("key","m",[]),"цельная сцена")
    def test_three_hundred_chapters_distance_recall(self):
        n,p=self.new();now=int(time.time())
        with self.a.db() as c:
            c.execute("UPDATE novel_parts SET status='accepted',body='Начало',summary='Старинный ключ Лунного хранилища',facts='Ключ · владелец: Антон' WHERE id=?",(p["id"],))
            c.executemany("INSERT INTO novel_parts(novel_id,chapter,part,title,body,summary,status,created,updated) VALUES(?,?,1,?,'Сцена','Обычная прогулка','accepted',?,?)",[(n,i,'Глава '+str(i),now,now) for i in range(2,301)])
        draft=self.a.new_novel_part(n,True)
        self.assertEqual(draft["chapter"],301)
        memory=self.a.novel_context(n,draft["id"],"Лунное хранилище и старинный ключ")
        self.assertEqual(memory["accepted_before"],300)
        self.assertTrue(any(x["chapter"]==1 for x in memory["memory"]))
        self.assertEqual(memory["canon"][0]["value"],"Антон")
        self.assertIn("## Глава 300",self.a.export_novel(n)["text"])
    def test_long_story_context_bounded(self):
        n,p=self.new()
        for i in range(18):
            p=self.save(n,p,"Сцена","Краткое содержание "+str(i)+" корабль","");self.a.accept_novel_part(n,p["id"],p["revision"]);p=self.a.new_novel_part(n)
        self.ready();v=self.a.novel_preview(n,p["id"],"continue","корабль")
        self.assertEqual(v["context"]["accepted_before"],18)
        self.assertLessEqual(v["context"]["memory_selected"],6)
        self.assertLessEqual(sum(len(x["content"]) for x in v["messages"]),24000)
