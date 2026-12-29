"""Local realism evidence: exact sources, no invented canon or cloud calls."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from realism_review import CRITERIA, realism_prompt, realism_review_prompt, MAX_FINDINGS
from server import App


class NoCloud:
    def models(self,key):
        return ["mock"]
    def complete(self,*args):
        raise AssertionError("Local realism must not invoke a model")


class RealismReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.a=App(Path(self.temp.name)/"test.db",NoCloud())
    def tearDown(self):
        self.temp.cleanup()
    def new(self,title="Роман"):
        result=self.a.create_novel(title,"Антон и Мирай в незнакомом мире.")
        n=result["novel"]["id"]
        return n,self.a.novel_part(n,result["parts"][0]["id"])
    def save(self,n,p,body="Антон увидел письмо.",summary="Описание",facts=""):
        return self.a.save_novel_part(n,p["id"],p["revision"],p["title"],"",body,summary,facts)
    def accept(self,n,p,allow=False):
        self.a.accept_novel_part(n,p["id"],p["revision"],allow)
    def char(self,n,name="Мирай"):
        return next(r for r in self.a.world_save(n,"character",{"name":name})["characters"] if r["name"]==name)["id"]
    def record(self,n,kind,values,part_id=None):
        value=self.a.realism_save(n,kind,values,part_id)
        return next(r for r in sorted(value["records"],key=lambda r:r["id"],reverse=True) if r["kind"]==kind)
    def concept(self,n):
        return self.record(n,"concept",{"name":"Блины","origin":"earth","description":"Тонкие изделия из теста",
                                        "limitations":"Название незнакомо местным, пока не показано"})
    def encounter(self,mode="tried"):
        n,p=self.new();character=self.char(n);self.concept(n)
        p=self.save(n,p,"Мирай познакомилась с блюдом.",facts="Королева · хвосты: 30")
        self.accept(n,p)
        e=self.record(n,"exposure",{"character_id":character,"concept":"Блины","mode":mode,
                                  "detail":"Подтверждённая запись контакта","limits":"Не умеет готовить"},p["id"])
        draft=self.a.new_novel_part(n)
        return n,p,draft,character,e
    def test_exact_23_criteria_and_prompts(self):
        self.assertEqual([x[0] for x in CRITERIA],[1]+list(range(3,25)))
        for text in (realism_prompt(),realism_review_prompt()):
            self.assertIn("блины",text)
            self.assertIn("довер",text)
            self.assertIn("календар",text)
            self.assertIn("чужие мысли",text)
            self.assertLess(len(text),5500)
        self.assertIn("недостаточно данных",realism_review_prompt())
        self.assertIn("не переписывание",realism_review_prompt())
    def test_prior_same_contact_repeat_first_and_precise_record(self):
        n,p,draft,_,e=self.encounter()
        text="Мирай впервые попробовала блины."
        result=self.a.realism_review(n,draft["id"],text)
        self.assertEqual(result["revision"],draft["revision"])
        f=next(x for x in result["findings"] if x["kind"]=="first-contact")
        self.assertEqual(f["severity"],"warning")
        self.assertEqual(f["criterion"],17)
        self.assertEqual(f["excerpt"],text)
        self.assertEqual(f["source"]["part_id"],p["id"])
        self.assertEqual(f["source"]["record_id"],e["id"])
        self.assertEqual(f["source"]["excerpt"],"Подтверждённая запись контакта")
        self.assertEqual(f["source"]["mode"],"tried")
        self.assertFalse(any(x["kind"] in ("first-contact","evidence-gap") for x in
            self.a.realism_review(n,draft["id"],"Мирай снова попробовала блины.")["findings"]))
        # A controlled plural inflection still matches the source term.
        self.assertTrue(any(x["kind"]=="first-contact" for x in
            self.a.realism_review(n,draft["id"],"Мирай впервые отведала блинов.")["findings"]))
        self.assertEqual(self.a.novel_part(n,draft["id"])["body"],"")
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"30")
    def test_heard_is_not_first_taste_or_skill(self):
        n,p,draft,_,_=self.encounter("heard")
        for text in ("Мирай впервые попробовала блины.","Мирай впервые увидела блины.",
                     "Мирай впервые научилась готовить блины."):
            with self.subTest(text=text):
                self.assertFalse(any(f["kind"]=="first-contact" for f in self.a.realism_review(n,draft["id"],text)["findings"]))
        q=self.a.realism_review(n,draft["id"],"Мирай снова попробовала блины.")
        f=next(x for x in q["findings"] if x["kind"]=="evidence-gap")
        self.assertEqual(f["severity"],"unknown")
        self.assertEqual(f["source"]["mode"],"heard")
        self.assertIn("не ошибка",f["reason"])
    def test_familiarity_without_encounter_is_unknown_and_multiple_names_skip(self):
        n,p=self.new();self.char(n);self.char(n,"Антон");self.concept(n)
        result=self.a.realism_review(n,p["id"],"Мирай снова попробовала блины.")
        f=next(x for x in result["findings"] if x["kind"]=="evidence-gap")
        self.assertEqual(f["severity"],"unknown")
        self.assertNotIn("source",f)
        self.assertFalse(any(x["kind"]=="evidence-gap" for x in
            self.a.realism_review(n,p["id"],"Мирай и Антон снова попробовали блины.")["findings"]))
        self.assertEqual(self.a.novel_state(n)["canon"],[])
    def test_separate_accepted_contact_stages(self):
        n,p,second,char,heard=self.encounter("heard")
        second=self.save(n,second,"Мирай попробовала блины.")
        self.accept(n,second)
        tried=self.record(n,"exposure",{"character_id":char,"concept":"Блины","mode":"tried",
                                        "detail":"Попробовала впервые"},second["id"])
        third=self.a.new_novel_part(n)
        result=self.a.realism_review(n,third["id"],"Мирай впервые попробовала блины.")
        f=next(x for x in result["findings"] if x["kind"]=="first-contact")
        self.assertEqual(f["source"]["record_id"],tried["id"])
        self.assertNotEqual(f["source"]["record_id"],heard["id"])
        for text in ("Мирай впервые научилась готовить блины.","Мирай впервые приготовила блины."):
            self.assertFalse(any(f["kind"]=="first-contact" for f in self.a.realism_review(n,third["id"],text)["findings"]))
        third=self.save(n,third,"Мирай впервые приготовила блины.")
        self.accept(n,third)
        prepared=self.record(n,"exposure",{"character_id":char,"concept":"Блины","mode":"prepared"},third["id"])
        fourth=self.a.new_novel_part(n)
        q=self.a.realism_review(n,fourth["id"],"Мирай впервые приготовила блины.")
        f=next(x for x in q["findings"] if x["kind"]=="first-contact")
        self.assertEqual(f["source"]["record_id"],prepared["id"])
        self.assertFalse(any(x["kind"]=="first-contact" for x in
            self.a.realism_review(n,fourth["id"],"Мирай впервые научилась готовить блины.")["findings"]))
        fourth=self.save(n,fourth,"Мирай научилась готовить блины.")
        self.accept(n,fourth)
        mastered=self.record(n,"exposure",{"character_id":char,"concept":"Блины","mode":"mastered"},fourth["id"])
        fifth=self.a.new_novel_part(n)
        result=self.a.realism_review(n,fifth["id"],"Мирай впервые научилась готовить блины.")
        f=next(x for x in result["findings"] if x["kind"]=="first-contact")
        self.assertEqual(f["source"]["record_id"],mastered["id"])

    def test_later_explanation_can_clarify_older_explicit_unknown(self):
        n,p,second,char,heard=self.encounter("heard")
        row=next(x for x in self.a.world_save(n,"knowledge",{"character_id":char,"topic":"Блины",
                 "known":False,"detail":"Не знает что это за блюдо","part_id":p["id"]})["knowledge"] if x["topic"]=="Блины")
        second=self.save(n,second,"Мирай получила объяснение.")
        self.accept(n,second)
        learned=self.record(n,"exposure",{"character_id":char,"concept":"Блины","mode":"learned",
                                           "detail":"Объяснили название и состав"},second["id"])
        draft=self.a.new_novel_part(n)
        result=self.a.realism_review(n,draft["id"],"Мирай знала название «блины».")
        f=next(x for x in result["findings"] if x["kind"]=="knowledge-gap")
        self.assertEqual(f["severity"],"unknown")
        self.assertEqual(f["source"]["record_id"],learned["id"])
        self.assertEqual(f["source"]["previous_knowledge"]["record_id"],row["id"])
        self.assertIn("не доказанное противоречие",f["reason"])
        # Author knowledge row remains intact; exposure is not an implicit write.
        self.assertFalse(next(x for x in self.a.world_state(n)["knowledge"] if x["id"]==row["id"])["known"])

    def test_world_known_flag_not_assumed_from_concept_origin(self):
        n,p,draft,char,_=self.encounter("heard")
        # Character-specific explicit statement "does not know" is evidence;
        # Earth-origin alone is not.
        row=next(x for x in self.a.world_save(n,"knowledge",{"character_id":char,"topic":"Блины",
                 "known":False,"detail":"Не знает рецепта","part_id":p["id"]})["knowledge"] if x["topic"]=="Блины")
        result=self.a.realism_review(n,draft["id"],"Мирай знала название «блины».")
        f=next(x for x in result["findings"] if x["kind"]=="knowledge-gap")
        self.assertEqual(f["source"]["record_id"],row["id"])
        self.assertFalse(f["source"]["known"])
        self.assertIn("не автоматический",f["reason"])
        self.assertFalse(any(f["kind"]=="knowledge-gap" for f in
            self.a.realism_review(n,draft["id"],"Мирай не знала название «блины».")["findings"]))
    def test_no_future_or_reopened_or_other_novel_evidence(self):
        n,p,draft,char,e=self.encounter()
        # Reviewing the earlier accepted scene must not see its own exposure as prior.
        self.assertFalse(any(x["kind"]=="first-contact" for x in self.a.realism_review(n,p["id"],"Мирай впервые попробовала блины.")["findings"]))
        # Novel boundary.
        other,q=self.new("Чужая книга");self.char(other);self.concept(other)
        self.assertFalse(any(x["kind"]=="first-contact" for x in self.a.realism_review(other,q["id"],"Мирай впервые попробовала блины.")["findings"]))
        with self.assertRaises(ValueError):
            self.a.realism_review(other,p["id"])
        # Exact source revision invalidates stale records; make p the last accepted
        # part in an isolated novel so reopening is permitted.
        n2,r=self.new("История");c=self.char(n2);self.concept(n2)
        r=self.save(n2,r);self.accept(n2,r)
        self.record(n2,"exposure",{"character_id":c,"concept":"Блины","mode":"tried"},r["id"])
        actual=self.a.novel_part(n2,r["id"]);self.a.reopen_novel_part(n2,r["id"],actual["revision"])
        self.assertFalse(any(x["kind"]=="first-contact" for x in self.a.realism_review(n2,r["id"],"Мирай впервые попробовала блины.")["findings"]))
    def test_structured_chronology_and_spatial_gap_not_fake_duration_conflict(self):
        n,p=self.new();p=self.save(n,p);self.accept(n,p)
        prev=self.record(n,"scene_time",{"place":"Сад","day_index":15,"duration_minutes":10},p["id"])
        cur=self.a.new_novel_part(n);cur=self.save(n,cur,"Следующая сцена.");self.accept(n,cur)
        now=self.record(n,"scene_time",{"place":"Башня","day_index":13,"duration_minutes":5,"travel_minutes":60},cur["id"])
        result=self.a.realism_review(n,cur["id"])
        f=next(x for x in result["findings"] if x["kind"]=="temporal-order")
        self.assertEqual(f["source"]["record_id"],prev["id"])
        self.assertEqual(f["source"]["excerpt"],"15")
        self.assertEqual(f["excerpt"],"13")
        self.assertFalse(any(x["kind"] in ("duration","spatial-transition") for x in result["findings"]))
        # Travel of zero is explicitly supplied; absence, not zero, triggers gap.
        records=self.a.realism_state(n)["records"]
        self.a.realism_save(n,"scene_time",{"place":"Башня","day_index":16,"duration_minutes":5},
                            cur["id"],id=now["id"])
        q=self.a.realism_review(n,cur["id"])
        self.assertTrue(any(x["kind"]=="spatial-transition" and x["severity"]=="unknown" for x in q["findings"]))
    def test_physical_limitation_and_literal_repetition_no_canon_mutation(self):
        n,p=self.new();char=self.char(n,"Антон");p=self.save(n,p,facts="Антон · профессия: хирург")
        self.accept(n,p)
        lim=self.record(n,"physical_continuity",{"character_id":char,"cause":"Травма",
                        "limitation":"Не может ходить","recovery":"Восстановление"},p["id"])
        draft=self.a.new_novel_part(n)
        line="Антон побежал через тихий двор к двери."
        draft=self.save(n,draft,line+"\n"+line,facts="Антон · профессия: кузнец")
        q=self.a.realism_review(n,draft["id"])
        f=next(x for x in q["findings"] if x["kind"]=="physical-continuity")
        self.assertEqual(f["source"]["record_id"],lim["id"])
        self.assertIn("Не может ходить",f["source"]["excerpt"])
        self.assertTrue(any(x["kind"]=="repeat-line" and x["excerpt"]==line for x in q["findings"]))
        self.assertTrue(any(x["kind"]=="canon-change" and x["evidence"]=="exact-field" for x in q["findings"]))
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"хирург")
    def test_bounded_and_planned_not_confirmed(self):
        n,p=self.new()
        self.record(n,"offstage",{"event":"Секретное восстание","location":"Граница"})
        q=self.a.realism_review(n,p["id"],"Секретное восстание началось утром.")
        f=next(x for x in q["findings"] if x["kind"]=="planning-evidence")
        self.assertEqual(f["severity"],"unknown")
        self.assertIn("авторский план",f["reason"])
        with self.assertRaises(ValueError):
            self.a.realism_review(n,p["id"],"Z"*24001)
        q=self.a.realism_review(n,p["id"],("Антон тихо смотрел на цветущие деревья.\n"*1000)[:24000])
        self.assertLessEqual(len(q["findings"]),MAX_FINDINGS)
        self.assertEqual(q["metrics"]["criteria_total"],23)
        self.assertLessEqual(len(json.dumps(q,ensure_ascii=False)),40000)

if __name__=="__main__":
    unittest.main()
