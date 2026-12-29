"""Chapter plan persistence, ordered scene materialization and real word counts."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from server import App


class Mock:
    def __init__(self):
        self.calls=[]
    def models(self,key):
        return ["mock"]
    def complete(self,key,model,messages):
        self.calls.append((model,messages))
        return "Три новых слова."


class LongChapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.db"
        self.p=Mock()
        self.a=App(self.path,self.p)
    def tearDown(self):
        for _ in range(100):
            with self.a.db() as c:
                if not c.execute("SELECT 1 FROM novel_generations WHERE status='pending'").fetchone():
                    break
            time.sleep(.02)
        self.tmp.cleanup()
    def new(self,title="Роман"):
        result=self.a.create_novel(title,"Антон и Мирай в незнакомом мире.")
        n=result["novel"]["id"]
        return n,self.a.novel_part(n,result["parts"][0]["id"])
    def save(self,n,p,body="Антон вошёл.",intent="",facts="",summary="Принятая сцена"):
        return self.a.save_novel_part(n,p["id"],p["revision"],p["title"],intent,body,summary,facts)
    def accept(self,n,p):
        self.a.accept_novel_part(n,p["id"],p["revision"])
        return self.a.novel_part(n,p["id"])
    def create(self,n,p,words=10000,scenes=20,intent=""):
        return self.a.long_chapter_create(n,p["id"],words,scenes,intent)
    def next(self,n,p):
        return self.a.long_chapter_next(n,p["id"],p["revision"])
    def test_bounds_and_actual_existing_draft_adopted_unchanged(self):
        n,p=self.new()
        self.assertIsNone(self.a.long_chapter_state(n,p["id"])["plan"])
        for words,count in ((8999,20),(11001,20),(10000,14),(10000,26),(True,20),(10000,True),(10000,"20")):
            with self.subTest(words=words,count=count),self.assertRaises(ValueError):
                self.create(n,p,words,count)
        first=self.save(n,p,"Антон уже был в деревне.",facts="Антон · профессия: хирург")
        first=self.accept(n,first)
        p=self.a.new_novel_part(n)
        p=self.save(n,p,"Мирай сохранила письмо.",intent="Авторское задание",facts="Письмо: сохранено")
        state=self.create(n,p,words=10000,scenes=20,intent="Новая цель главы")
        self.assertEqual(len(state["scenes"]),20)
        self.assertEqual([x["ordinal"] for x in state["scenes"]],list(range(1,21)))
        self.assertEqual(sum(x["target_words"] for x in state["scenes"]),10000)
        self.assertEqual(state["scenes"][0]["part_id"],first["id"])
        self.assertEqual(state["scenes"][1]["part_id"],p["id"])
        self.assertEqual(state["scenes"][0]["status"],"accepted")
        self.assertEqual(state["scenes"][1]["status"],"draft")
        self.assertEqual(state["part"],p)
        self.assertEqual(self.a.novel_part(n,first["id"]),first)
        self.assertEqual(state["progress"]["accepted_words"],5)
        self.assertEqual(state["progress"]["draft_words"],3)
        self.assertEqual(state["progress"]["written_words"],8)
        self.assertEqual(state["progress"]["linked_scenes"],2)
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"хирург")
        self.assertEqual(self.p.calls,[])
        again=self.create(n,p,words=10000,scenes=20,intent="Новая цель главы")
        self.assertEqual(state,again)
        self.assertEqual(len(self.a.novel_state(n)["parts"]),2)
        with self.assertRaises(ValueError):
            self.create(n,p,words=9000,scenes=15)
    def test_whole_15_and_25_scene_sequences_exact_target_and_no_duplicate(self):
        for words,count in ((9000,15),(11000,25)):
            with self.subTest(words=words,count=count):
                n,p=self.new(f"Глава {count}")
                s=self.create(n,p,words,count)
                targets=[x["target_words"] for x in s["scenes"]]
                self.assertEqual(sum(targets),words)
                previous=None
                for i,target in enumerate(targets,1):
                    self.assertEqual(s["next_scene"]["ordinal"],i)
                    self.assertEqual(s["next_scene"]["part_id"],p["id"])
                    # Before accepting, repeat explicit next is a no-op.
                    self.assertEqual(self.next(n,p)["part"]["id"],p["id"])
                    p=self.save(n,p," ".join(["слово"]*target),summary=f"Принята сцена {i}")
                    before=self.a.long_chapter_state(n,p["id"])
                    self.assertEqual(before["progress"]["draft_words"],target)
                    self.assertEqual(before["progress"]["accepted_scenes"],i-1)
                    p=self.accept(n,p)
                    after=self.a.long_chapter_state(n,p["id"])
                    self.assertEqual(after["progress"]["accepted_scenes"],i)
                    self.assertEqual(after["progress"]["accepted_words"],sum(targets[:i]))
                    if i<count:
                        with self.assertRaises(ValueError):
                            self.a.new_novel_part(n)
                        with self.assertRaises(ValueError):
                            self.a.new_novel_part(n,True)
                        s=self.next(n,p)
                        retry=self.next(n,p)
                        self.assertEqual(s["part"]["id"],retry["part"]["id"])
                        self.assertEqual(len(self.a.novel_state(n)["parts"]),i+1)
                        if previous is not None:
                            with self.assertRaises(ValueError):
                                self.next(n,previous)
                        previous=p
                        p=s["part"]
                final=self.a.long_chapter_state(n,p["id"])
                self.assertEqual(final["plan"]["status"],"complete")
                self.assertEqual(final["progress"]["accepted_words"],words)
                self.assertEqual(final["progress"]["written_words"],words)
                self.assertEqual(final["progress"]["percent"],100)
                self.assertIsNone(final["next_scene"])
                self.assertEqual(self.next(n,p)["part"]["id"],p["id"])
                self.assertEqual(len(self.a.novel_state(n)["parts"]),count)
                self.assertTrue(all(x["status"]=="accepted" for x in self.a.novel_state(n)["parts"]))
                nextchapter=self.a.new_novel_part(n,True)
                self.assertEqual(nextchapter["chapter"],2)
                self.assertIsNone(self.a.long_chapter_state(n,nextchapter["id"])["plan"])
                self.assertEqual(self.p.calls,[])
    def test_create_after_accepted_starts_new_chapter_once(self):
        n,p=self.new();p=self.save(n,p,body="Ранее принятый текст.",facts="Герой: Антон",summary="Точная прошлая сцена")
        p=self.accept(n,p)
        result=self.create(n,p,10000,20,"Продолжить поиск")
        draft=result["part"]
        self.assertEqual(draft["chapter"],2)
        self.assertEqual(draft["part"],1)
        self.assertEqual(draft["body"],"")
        self.assertEqual(draft["status"],"draft")
        self.assertEqual(result["scenes"][0]["part_id"],draft["id"])
        self.assertEqual(self.a.novel_part(n,p["id"]),p)
        self.assertEqual(len(self.a.novel_state(n)["parts"]),2)
        self.assertEqual(self.create(n,p,10000,20,"Продолжить поиск")["part"]["id"],draft["id"])
        source=next(s for s in result["plan"]["sources"] if s["kind"]=="accepted")
        self.assertEqual(source["part_id"],p["id"])
        self.assertEqual(source["excerpt"],"Точная прошлая сцена")
        self.assertEqual(source["revision"],p["revision"])
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"Антон")
    def test_restart_counts_and_future_scene_context(self):
        n,p=self.new();s=self.create(n,p,intent="Мирай ищет письмо")
        future=s["scenes"][1]
        updated=self.a.long_chapter_scene_save(n,p["id"],future["id"],s["plan"]["revision"],
                                     "ТАЙНА БУДУЩЕЙ СЦЕНЫ","НЕ ПЕРЕДАВАТЬ БУДУЩЕЕ")
        with self.assertRaises(ValueError):
            self.a.long_chapter_scene_save(n,p["id"],updated["scenes"][0]["id"],updated["plan"]["revision"],"bad","bad")
        p=self.save(n,p,"Три слова здесь.")
        local=self.a.novel_context(n,p["id"])["long_chapter"]
        self.assertEqual(local["scene"]["ordinal"],1)
        self.assertEqual(local["scene"]["actual_words"],3)
        self.assertNotIn("БУДУЩ",json.dumps(local,ensure_ascii=False))
        restored=App(self.path,self.p)
        self.assertEqual(restored.long_chapter_state(n,p["id"]),self.a.long_chapter_state(n,p["id"]))
        self.a=restored
        p=self.accept(n,p);next=self.next(n,p)
        self.assertEqual(next["part"]["title"],"ТАЙНА БУДУЩЕЙ СЦЕНЫ")
        self.assertEqual(next["part"]["intent"],"НЕ ПЕРЕДАВАТЬ БУДУЩЕЕ")
        self.assertEqual(next["scenes"][1]["part_id"],next["part"]["id"])
        self.assertEqual(self.p.calls,[])
        later=self.save(n,next["part"],"Последующие четыре слова здесь.")
        later=self.accept(n,later)
        historical=self.a.novel_context(n,p["id"])["long_chapter"]["progress"]
        self.assertEqual(historical["scope"],"through_current_scene")
        self.assertEqual(historical["written_words"],3)
        self.assertEqual(historical["accepted_scenes"],1)
        self.assertEqual(self.a.long_chapter_state(n,p["id"])["progress"]["accepted_scenes"],2)
    def test_source_premise_change_and_refresh_preserve_all_parts(self):
        n,p=self.new();p=self.save(n,p,"Ручной текст.")
        s=self.create(n,p,intent="Фокус главы")
        before=[(x["id"],x["title"],x["intent"],x["target_words"]) for x in s["scenes"]]
        novel=self.a.novel_state(n)["novel"]
        self.a.save_novel(n,novel["revision"],novel["title"],"Новый авторский замысел","")
        stale=self.a.long_chapter_state(n,p["id"])
        self.assertTrue(stale["plan"]["source_stale"])
        self.assertIsNone(self.a.novel_context(n,p["id"])["long_chapter"]["scene"])
        with self.assertRaises(ValueError):
            self.next(n,p)
        self.a.connect("mock-only");self.a.select("mock")
        with self.assertRaises(ValueError):
            self.a.novel_preview(n,p["id"],"continue")
        refreshed=self.a.long_chapter_refresh(n,p["id"],p["revision"])
        self.assertFalse(refreshed["plan"]["source_stale"])
        self.assertEqual(refreshed["part"],p)
        self.assertEqual(before,[(x["id"],x["title"],x["intent"],x["target_words"]) for x in refreshed["scenes"]])
        self.assertEqual(self.p.calls,[])
    def test_reopened_source_invalid_and_plan_stop_preserves_text(self):
        n,p=self.new();s=self.create(n,p)
        p=self.save(n,p,"Принятая вручную сцена.",facts="Лисичка · хвосты: 30")
        p=self.accept(n,p)
        refreshed=self.a.long_chapter_refresh(n,p["id"],p["revision"])
        self.assertIn(p["id"],[x.get("part_id") for x in refreshed["plan"]["sources"]])
        self.a.reopen_novel_part(n,p["id"],p["revision"])
        reopened=self.a.novel_part(n,p["id"])
        stale=self.a.long_chapter_state(n,p["id"])
        self.assertTrue(stale["plan"]["source_stale"])
        stopped=self.a.long_chapter_stop(n,reopened["id"],reopened["revision"])
        self.assertEqual(stopped["plan"]["status"],"stopped")
        self.assertIsNone(stopped["next_scene"])
        self.assertEqual(stopped["part"],reopened)
        self.assertEqual(self.a.novel_context(n,p["id"])["long_chapter"]["status"],"stopped")
        done=self.accept(n,reopened)
        manual=self.a.new_novel_part(n,True)
        self.assertEqual(manual["chapter"],2)
        self.assertEqual(self.a.novel_part(n,done["id"])["body"],"Принятая вручную сцена.")
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"30")
    def test_diverse_current_sources_and_historical_anchors_not_facts(self):
        n,p=self.new()
        p=self.save(n,p,"Первый текст.",facts="Предмет · владелец: Мирай",summary="Точная первая сцена")
        first=self.accept(n,p)
        for i in range(2,4):
            p=self.a.new_novel_part(n);p=self.save(n,p,f"Текст {i}.",summary=f"Принятая сцена {i}");p=self.accept(n,p)
        arc=self.a.world_save(n,"arc",{"title":"Поиск письма","goal":"Вернуть письмо","status":"active",
                                     "from_chapter":2,"to_chapter":3})["arcs"][0]
        hook=self.a.life_save(n,"hook",{"title":"Тайна письма","detail":"Узнать автора письма",
                        "kind":"clue","opened_part_id":first["id"],"target_chapter":2})["hooks"][0]
        created=self.create(n,p,10000,20,"Продолжи поиск письма")
        draft=created["part"]
        local=self.a.novel_context(n,draft["id"])["long_chapter"]
        kinds={s["kind"] for s in local["sources"]}
        self.assertIn("accepted",kinds);self.assertIn("arc",kinds);self.assertIn("hook",kinds);self.assertIn("canon",kinds)
        self.assertLessEqual(len(json.dumps(local,ensure_ascii=False)),3600)
        draft=self.save(n,draft,"Мирай нашла автора письма.",facts="Предмет · владелец: Антон",summary="Письмо передано")
        self.a.accept_novel_part(n,draft["id"],draft["revision"],True)
        done=self.a.novel_part(n,draft["id"])
        # Natural later accepted resolution is not an edit of the old source.
        self.a.life_save(n,"hook",{"title":"Тайна письма","detail":"Узнать автора письма",
                         "kind":"clue","opened_part_id":first["id"],"target_chapter":2,
                         "resolved_part_id":done["id"]},id=hook["id"])
        draft=self.next(n,done)["part"]
        local=self.a.novel_context(n,draft["id"])["long_chapter"]
        self.assertFalse(local["source_stale"])
        self.assertFalse(any(s["kind"]=="hook" for s in local["sources"]))
        self.assertFalse(any(s["kind"]=="canon" and s["excerpt"]=="Мирай" for s in local["sources"]))
        # An actual edit to a plan source, even one not chosen in context,
        # invalidates the persisted basis instead of silently repurposing it.
        self.a.world_save(n,"arc",{"title":"Поиск письма","goal":"Другая цель","status":"active",
                                   "from_chapter":2,"to_chapter":3},id=arc["id"])
        stale=self.a.long_chapter_state(n,draft["id"])
        self.assertTrue(stale["plan"]["source_stale"])
        self.assertIsNone(self.a.novel_context(n,draft["id"])["long_chapter"]["scene"])

    def test_plan_isolation_and_explicit_single_cloud_fragment(self):
        n,p=self.new();s=self.create(n,p)
        n2,p2=self.new("Чужая тайна")
        with self.assertRaises(ValueError):
            self.a.long_chapter_state(n2,p["id"])
        self.assertIsNone(self.a.long_chapter_state(n2,p2["id"])["plan"])
        self.a.connect("mock-only");self.a.select("mock")
        preview=self.a.novel_preview(n,p["id"],"continue","Небольшой фрагмент")
        self.assertEqual(preview["call_count"],1)
        self.assertEqual(self.p.calls,[])
        self.assertNotIn("Чужая тайна",json.dumps(preview,ensure_ascii=False))
        self.a.novel_send(preview["id"])
        for _ in range(100):
            generation=self.a.novel_generation(preview["id"])
            if generation["status"]!="pending":break
            time.sleep(.02)
        self.assertEqual(generation["status"],"complete")
        self.assertEqual(len(self.p.calls),1)
        self.assertEqual(self.a.long_chapter_state(n,p["id"])["progress"]["written_words"],0)
        updated=self.a.apply_novel_generation(preview["id"],p["revision"])
        self.assertEqual(updated["status"],"draft")
        self.assertEqual(self.a.long_chapter_state(n,p["id"])["progress"]["draft_words"],3)
        self.assertEqual(self.a.long_chapter_state(n,p["id"])["progress"]["accepted_scenes"],0)
        self.assertEqual(self.a.novel_state(n)["canon"],[])
        self.assertEqual(len(self.p.calls),1)

if __name__=="__main__":
    unittest.main()
