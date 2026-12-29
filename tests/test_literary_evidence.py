import json,tempfile,time,unittest
from pathlib import Path
from server import App
from literary_evidence import verify_quotes
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ["mock"]
    def complete(self,key,model,msg):
        self.calls.append(msg)
        if len(self.calls)==1:return "Антон подал лисичке чашку."
        return 'Проверка канона [SRC:C1] «Королева · хвосты: 30». Предположение [SRC:C1] «Королева · хвосты: 40».'
class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Mock();self.a=App(Path(self.tmp.name)/"db",self.p);self.a.connect("test-only");self.a.select("mock")
        self.n=self.a.create_novel("Утро","Антон встретил королеву")
        self.id=self.n["novel"]["id"];self.part=self.a.novel_part(self.id,self.n["parts"][0]["id"])
        self.a.save_novel(self.id,self.n["novel"]["revision"],"Утро","Антон встретил королеву","Королева · хвосты: 30")
    def tearDown(self):
        for _ in range(100):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM novel_generations WHERE status='pending'").fetchone():break
            time.sleep(.02)
        self.tmp.cleanup()
    def finish(self,id):
        for _ in range(120):
            r=self.a.novel_generation(id)
            if r["status"]!="pending":return r
            time.sleep(.02)
        self.fail("pending")
    def test_exact_quote_only(self):
        src=[{"id":"P42","label":"Глава 2, часть 1","text":"Антон знает тайну."}]
        r=verify_quotes('[SRC:P42] «Антон знает тайну.» [SRC:P42] «Антон не знает» [SRC:P99] «что-то» [SRC:AYAME] «сцена»',src,"сцена")
        self.assertEqual([x["verified"] for x in r],[True,False,False,True])
    def test_real_review_citations_and_comparison(self):
        p=self.a.novel_preview(self.id,self.part["id"],"continue","Канон",council=True,reviewer="chronicler")
        self.assertIn("SRC:",p["review_calls"][0]["messages"][0]["content"])
        self.a.novel_send(p["id"]);self.finish(p["id"])
        summary=self.a.editor_summary(p["id"])
        self.assertEqual(summary["completed"],1);self.assertEqual(summary["citations"],2);self.assertEqual(summary["verified_quotes"],1)
        self.assertEqual(summary["reviewers"][0]["evidence"][0]["source_label"],"Замысел")
        self.assertNotIn("Королева · хвосты",str(self.a.atlas()))
        diff=self.a.generation_comparison(p["id"])
        self.assertEqual(diff["diff"]["metrics"]["before_words"],0)
        self.assertGreater(diff["diff"]["metrics"]["after_words"],0)
        part=self.a.apply_novel_generation(p["id"],self.part["revision"])
        self.a.save_novel_part(self.id,part["id"],part["revision"],part["title"],part["intent"],"Антон предложил королеве горячий чай.","","")
        after=self.a.generation_comparison(p["id"],"current")
        self.assertTrue(after["changed"])
        updated=self.a.save_edit_lesson(p["id"],"Показывать внимание героя действием")
        note=updated["literary_lessons"][0]["text"]
        self.assertIn("Подтверждённая правка",note);self.assertIn("горячий чай",note)
    def test_old_prose_recall_not_only_summary(self):
        now=int(time.time())
        with self.a.db() as c:
            c.execute("UPDATE novel_parts SET status='accepted',body='Антон спрятал сапфировый кулон в шкатулке.',summary='Утро началось' WHERE id=?",(self.part["id"],))
            c.executemany("INSERT INTO novel_parts(novel_id,chapter,part,title,body,summary,status,created,updated) VALUES(?,?,1,?,'Прогулка по саду','День прошёл','accepted',?,?)",[(self.id,i,'Глава '+str(i),now,now) for i in range(2,301)])
        draft=self.a.new_novel_part(self.id,True)
        r=self.a.novel_context(self.id,draft["id"],"сапфировый кулон")
        self.assertEqual(r["accepted_before"],300);self.assertEqual(r["episode_matches"],1)
        self.assertIn("сапфировый кулон",r["episodes"][0]["excerpt"]);self.assertEqual(r["episodes"][0]["chapter"],1)
        v=self.a.novel_preview(self.id,draft["id"],"continue","сапфировый кулон",council=True,reviewer="chronicler")
        self.assertIn("сапфировый кулон",str(v["review_calls"]))
    def test_world_and_plan_are_actual_preview_and_versioned(self):
        s=self.a.world_save(self.id,"character",{"name":"Антон","appearance":"","personality":"Спокойный хирург","voice":"Короткие фразы","goal":"Вернуться домой","conflict":"Не доверяет магии"})
        self.assertEqual(s["characters"][0]["name"],"Антон")
        p=self.a.novel_preview(self.id,self.part["id"],"continue","Антон и романтика",approach="romance")
        raw=json.dumps(p,ensure_ascii=False)
        self.assertIn("Короткие фразы",raw);self.assertEqual(p["scene_plan"]["approach"],"romance")
        other=self.a.create_novel("Чужая книга","Другая история")
        v=self.a.novel_preview(other["novel"]["id"],other["parts"][0]["id"],"continue","Антон")
        self.assertNotIn("Короткие фразы",str(v))
        self.a.world_save(self.id,"character",{"name":"Антон","appearance":"","personality":"Спокойный хирург","voice":"Остроумные фразы","goal":"Вернуться домой","conflict":"Не доверяет магии"},s["characters"][0]["id"])
        with self.assertRaises(ValueError):self.a.novel_send(p["id"])
        self.assertFalse(self.p.calls)
