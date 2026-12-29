import json
import tempfile
import unittest
from pathlib import Path

from server import App
from story_candidates import MAX_CANDIDATES, MAX_EXCERPT


class NoCloud:
    def models(self,*args):
        raise AssertionError("This operation is local")
    def complete(self,*args):
        raise AssertionError("This operation is local")


class StoryCandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.db"
        self.a=App(self.path,NoCloud())
    def tearDown(self):
        self.tmp.cleanup()
    def new(self,title="Роман",premise="Антон прибывает в деревню."):
        response=self.a.create_novel(title,premise)
        n=response["novel"]["id"]
        return n,self.a.novel_part(n,response["parts"][0]["id"])
    def save(self,n,p,body="Антон вошёл в комнату. Мирай обнаружила письмо.",facts="",summary="Письмо получено.",intent=""):
        return self.a.save_novel_part(n,p["id"],p["revision"],p["title"],intent,body,summary,facts)
    def accept(self,n,p,allow=False):
        self.a.accept_novel_part(n,p["id"],p["revision"],allow)
    def queue(self,n,p):
        return self.a.story_extract(n,p["id"])
    def test_exact_extraction_no_duplicate_no_world_or_canon_effect(self):
        n,p=self.new();p=self.save(n,p)
        rev=self.a.novel_state(n)["novel"]["revision"]
        q=self.queue(n,p)
        self.assertEqual({i["kind"] for i in q["candidates"]},{"name","action","event"})
        self.assertEqual(q,self.queue(n,p))
        self.assertEqual(q["revision"],p["revision"])
        self.assertTrue(all(i["inference"]=="heuristic" and i["status"]=="pending" for i in q["candidates"]))
        for i in q["candidates"]:
            self.assertEqual(i["excerpt"],p["body"][i["start"]:i["end"]])
            self.assertEqual(i["fact_value"],i["excerpt"])
            self.assertEqual(i["source_hash"],q["source_hash"])
            self.assertEqual(i["source_revision"],p["revision"])
        self.assertEqual(self.a.novel_state(n)["novel"]["revision"],rev)
        self.assertEqual(self.a.novel_state(n)["canon"],[])
        self.assertEqual(self.a.world_state(n)["characters"],[])
        self.assertEqual(self.a.world_state(n)["events"],[])
    def test_transfer_requires_acceptance_and_idempotent(self):
        n,p=self.new();p=self.save(n,p,facts="Антон · профессия: хирург")
        q=self.queue(n,p);c=q["candidates"][0]
        result=self.a.story_candidate_apply(n,p["id"],c["id"],p["revision"])
        draft=result["part"]
        self.assertEqual(draft["revision"],p["revision"]+1)
        self.assertIn("Антон · профессия: хирург",draft["facts"])
        literal=c["fact_key"]+": "+c["excerpt"]
        self.assertEqual(draft["facts"].count(literal),1)
        self.assertEqual(self.a.novel_state(n)["canon"],[])
        self.assertEqual(self.a.world_state(n)["characters"],[])
        again=self.a.story_candidate_apply(n,p["id"],c["id"],p["revision"])
        self.assertEqual(again["part"]["revision"],draft["revision"])
        self.assertEqual(again["part"]["facts"],draft["facts"])
        self.assertEqual(next(x for x in again["candidates"] if x["id"]==c["id"])["status"],"transferred")
        # Fact-only transfer doesn't stale other exact source candidates.
        next_candidate=next(x for x in again["candidates"] if x["status"]=="pending")
        result=self.a.story_candidate_apply(n,p["id"],next_candidate["id"],draft["revision"])
        self.accept(n,result["part"])
        canon=self.a.novel_state(n)["canon"]
        self.assertIn(c["excerpt"],[x["value"] for x in canon])
        self.assertEqual(self.a.world_state(n)["characters"],[])
        with self.assertRaises(ValueError):
            self.queue(n,p)
    def test_body_edit_and_revert_stales_prior_rows_and_restart(self):
        n,p=self.new();p=self.save(n,p)
        q=self.queue(n,p);c=q["candidates"][0]
        changed=self.save(n,p,body="Виктория открыла окно.")
        reverted=self.save(n,changed,body=p["body"])
        old=self.a.story_candidates(n,p["id"])
        self.assertEqual(old["counts"]["pending"],0)
        self.assertTrue(all(x["status"]=="stale" and not x["source_current"] for x in old["candidates"]))
        with self.assertRaises(ValueError):
            self.a.story_candidate_apply(n,p["id"],c["id"],reverted["revision"])
        new=self.queue(n,reverted)
        self.assertGreater(new["counts"]["pending"],0)
        self.assertNotIn(c["id"],[x["id"] for x in new["candidates"] if x["status"]=="pending"])
        restored=App(self.path,NoCloud())
        self.assertEqual(restored.story_candidates(n,p["id"]),new)
    def test_dismiss_scope_and_fact_conflicts(self):
        n,p=self.new();p=self.save(n,p);c=self.queue(n,p)["candidates"][0]
        n2,p2=self.new("Другая книга");p2=self.save(n2,p2)
        with self.assertRaises(ValueError):
            self.a.story_candidate_apply(n2,p2["id"],c["id"],p2["revision"])
        with self.assertRaises(ValueError):
            self.a.story_candidates(n2,p["id"])
        rejected=self.a.story_candidate_dismiss(n,p["id"],c["id"])
        self.assertEqual(rejected["counts"]["dismissed"],1)
        self.assertEqual(rejected,self.queue(n,p))
        self.assertEqual(rejected,self.a.story_candidate_dismiss(n,p["id"],c["id"]))
        with self.assertRaises(ValueError):
            self.a.story_candidate_apply(n,p["id"],c["id"],p["revision"])
        chosen=next(x for x in rejected["candidates"] if x["status"]=="pending")
        edit=self.save(n,p,body=p["body"],facts=chosen["fact_key"]+": другое")
        with self.assertRaises(ValueError):
            self.a.story_candidate_apply(n,p["id"],chosen["id"],edit["revision"])
        self.assertEqual(self.a.novel_part(n,p["id"])["facts"],edit["facts"])
        edit=self.save(n,edit,body=edit["body"],facts="Не дописан")
        with self.assertRaises(ValueError):
            self.a.story_candidate_apply(n,p["id"],chosen["id"],edit["revision"])
        self.assertEqual(self.a.novel_part(n,p["id"])["facts"],"Не дописан")
    def test_transferred_edited_body_keeps_author_fact_but_stales_evidence(self):
        n,p=self.new();p=self.save(n,p);c=self.queue(n,p)["candidates"][0]
        draft=self.a.story_candidate_apply(n,p["id"],c["id"],p["revision"])["part"]
        edited=self.save(n,draft,body="Новое содержание.",facts=draft["facts"])
        q=self.a.story_candidates(n,p["id"])
        r=next(x for x in q["candidates"] if x["id"]==c["id"])
        self.assertEqual(r["status"],"stale")
        self.assertTrue(r["was_transferred"])
        self.assertEqual(edited["facts"],draft["facts"])
        with self.assertRaises(ValueError):
            self.a.story_candidate_apply(n,p["id"],c["id"],edited["revision"])
    def test_bounded_extractions(self):
        n,p=self.new()
        body=("Антон вошёл в длинный коридор. Мирай обнаружила письмо. "*600)[:24000]
        p=self.save(n,p,body=body);q=self.queue(n,p)
        self.assertLessEqual(len(q["candidates"]),MAX_CANDIDATES)
        for x in q["candidates"]:
            self.assertLessEqual(len(x["excerpt"]),MAX_EXCERPT)
            self.assertEqual(x["excerpt"],p["body"][x["start"]:x["end"]])
    def test_chapter_plan_latest_accepted_canon_arcs_and_hooks_only(self):
        n,p=self.new();p=self.save(n,p,"Первый текст","Антон · профессия: хирург","Первая принятая сцена")
        self.accept(n,p)
        second=self.a.new_novel_part(n,True)
        second=self.save(n,second,"Второй текст","Королева · хвосты: 30","Последняя принятая сцена")
        self.accept(n,second)
        third=self.a.new_novel_part(n,True)
        third=self.save(n,third,"СЕКРЕТ НЕПРИНЯТОГО ТЕКСТА","Чужая тайна: секрет","СЕКРЕТ НЕПРИНЯТОГО ПЕРЕСКАЗА")
        self.a.world_save(n,"arc",{"title":"Поиск письма","goal":"Вернуть письмо","obstacle":"Запечатанный сундук",
                                   "payoff":"Ответ автора позднее","status":"active","from_chapter":2,"to_chapter":3})
        self.a.world_save(n,"arc",{"title":"ДАЛЁКАЯ ЛИНИЯ","goal":"Не для этой главы","status":"planned",
                                   "from_chapter":6,"to_chapter":7})
        self.a.life_save(n,"hook",{"title":"Открытое обещание","detail":"Письмо будет прочитано",
                                   "kind":"promise","opened_part_id":p["id"],"target_chapter":3})
        self.a.life_save(n,"hook",{"title":"Закрытая линия","detail":"Уже закрыта","kind":"thread",
                                   "opened_part_id":p["id"],"resolved_part_id":second["id"]})
        self.a.life_save(n,"hook",{"title":"БУДУЩАЯ ТАЙНА","detail":"Не для этой главы","kind":"secret","target_chapter":7})
        n2,p2=self.new("Чужая книга","СЕКРЕТ ДРУГОГО РОМАНА")
        before=self.a.novel_state(n)
        plan=self.a.chapter_plan(n,"Продолжи поиск письма")
        text=json.dumps(plan,ensure_ascii=False)
        self.assertEqual(plan["chapter"],3)
        self.assertEqual(plan["current_draft_id"],third["id"])
        self.assertEqual(plan["beats"][0]["source"]["part_id"],second["id"])
        self.assertIn("Последняя принятая сцена",text)
        self.assertIn("хирург",text)
        self.assertIn("Поиск письма",text)
        self.assertIn("Открытое обещание",text)
        hook=next(s for s in plan["sources"] if s["kind"]=="hook")
        self.assertEqual(hook["part_id"],p["id"])
        for secret in ("СЕКРЕТ","ДАЛЁКАЯ ЛИНИЯ","Закрытая линия","БУДУЩАЯ ТАЙНА"):
            self.assertNotIn(secret,text)
        self.assertLessEqual(len(plan["intent"]),4000)
        self.assertEqual(before,self.a.novel_state(n))
        self.assertEqual(self.a.novel_part(n,third["id"])["body"],"СЕКРЕТ НЕПРИНЯТОГО ТЕКСТА")
    def test_first_chapter_uses_author_premise_not_draft_content(self):
        n,p=self.new(premise="Подлинный замысел")
        p=self.save(n,p,"НЕПРИНЯТОЕ","НЕПРИНЯТАЯ СТРОКА: x","НЕПРИНЯТОЕ")
        q=self.a.chapter_plan(n)
        self.assertEqual(q["chapter"],1)
        self.assertIn("Подлинный замысел",q["intent"])
        self.assertNotIn("НЕПРИНЯТ",json.dumps(q,ensure_ascii=False))

if __name__=="__main__":
    unittest.main()
