import tempfile,unittest
from pathlib import Path
from server import App
from novel_structure import scene_index
class Mock:
    def __init__(self):self.calls=[]
    def models(self,key):return ["mock"]
    def complete(self,*args):self.calls.append(args);return "Не должно вызываться"
class StructureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.p=Mock();self.a=App(Path(self.temp.name)/"db",self.p)
        n=self.a.create_novel("Империя","История Антона")
        self.id=n["novel"]["id"];self.part=self.a.novel_part(self.id,n["parts"][0]["id"])
    def tearDown(self):self.temp.cleanup()
    def test_volume_ranges_and_export(self):
        a=self.a;v=a.save_volume(self.id,"Начало",1,5)["volumes"][0]
        with self.assertRaises(ValueError):a.save_volume(self.id,"Пересечение",5,8)
        a.save_volume(self.id,"Продолжение",6,10)
        other=a.create_novel("Другой","Другая история")["novel"]["id"]
        with self.assertRaises(ValueError):a.delete_volume(other,v["id"])
        p=a.save_novel_part(self.id,self.part["id"],self.part["revision"],"Часть","", "Первая сцена\n\n***\n\nВторая сцена","Сводка","")
        self.assertEqual(len(p["scenes"]),2)
        a.accept_novel_part(self.id,p["id"],p["revision"])
        out=a.export_novel(self.id)["text"]
        self.assertIn("## Том · Начало",out);self.assertIn("### Глава 1",out);self.assertIn("***",out)
        a.delete_volume(self.id,v["id"])
        self.assertEqual(a.novel_part(self.id,p["id"])["body"],"Первая сцена\n\n***\n\nВторая сцена")
        self.assertEqual(a.novel_state(self.id)["parts"][0]["status"],"accepted")
        self.assertFalse(self.p.calls)
    def test_scene_index_ignores_empty_and_literal_inline_dashes(self):
        x=scene_index("***\n\nАнтон — герой.\n\n---\n\nЛиса улыбнулась.\n\n***")
        self.assertEqual(len(x),2);self.assertEqual(x[0]["title"],"Антон — герой.");self.assertEqual(x[1]["title"],"Лиса улыбнулась.")
    def test_memory_expands_open_hook_without_user_repeating_name(self):
        a=self.a;p=a.save_novel_part(self.id,self.part["id"],self.part["revision"],"Первая глава","","Сапфировый кулон лежал под кроватью.","Утро началось.","")
        a.accept_novel_part(self.id,p["id"],p["revision"])
        a.life_save(self.id,"hook",{"title":"Сапфировый кулон","detail":"Не раскрыто происхождение кулона","kind":"secret","opened_part_id":p["id"],"target_chapter":2})
        new=a.new_novel_part(self.id,True)
        r=a.novel_context(self.id,new["id"],"Продолжи разговор")
        self.assertTrue(any("сапфиров" in t for t in r["focus_terms"]))
        self.assertTrue(any("Сапфировый кулон" in x["excerpt"] for x in r["episodes"]))
        self.assertTrue(any(x["title"]=="Сапфировый кулон" for x in r["life"]["hooks"]))
        self.assertFalse(self.p.calls)
    def test_stale_transferred_quote_cannot_be_accepted(self):
        a=self.a;p=a.save_novel_part(self.id,self.part["id"],self.part["revision"],"Часть","","Антон открыл дверь.","Первая сцена","")
        queue=a.story_extract(self.id,p["id"])
        candidate=next(x for x in queue["candidates"] if x["status"]=="pending")
        p=a.story_candidate_apply(self.id,p["id"],candidate["id"],p["revision"])["part"]
        p=a.save_novel_part(self.id,p["id"],p["revision"],p["title"],p["intent"],"Юкина вернулась.",p["summary"],p["facts"])
        with self.assertRaisesRegex(ValueError,"Цитаты не найдены"):a.accept_novel_part(self.id,p["id"],p["revision"])
        self.assertEqual(a.novel_state(self.id)["canon"],[])
    def test_old_untimed_thread_needs_review(self):
        a=self.a;p=a.save_novel_part(self.id,self.part["id"],self.part["revision"],"Часть","","Антон спрятал письмо.","Завязка","")
        a.accept_novel_part(self.id,p["id"],p["revision"])
        a.life_save(self.id,"hook",{"title":"Письмо","kind":"secret","detail":"Что в письме","opened_part_id":p["id"]})
        import time
        now=int(time.time())
        with a.db() as c:c.executemany("INSERT INTO novel_parts(novel_id,chapter,part,title,body,summary,status,created,updated) VALUES(?,?,1,'Часть','Сцена','Прогулка','accepted',?,?)",[(self.id,i,now,now) for i in range(2,7)])
        a.new_novel_part(self.id,True)
        alerts=a.life_state(self.id)["alerts"]
        self.assertTrue(any(x.get("anchor_kind")=="opening" and x["status"]=="needs_review" for x in alerts))
    def test_volume_change_invalidates_prepared_context(self):
        a=self.a;a.connect("test-only");a.select("mock")
        v=a.novel_preview(self.id,self.part["id"],"continue")
        a.save_volume(self.id,"Том 1",1,50)
        with self.assertRaises(ValueError):a.novel_send(v["id"])
        self.assertFalse(self.p.calls)
