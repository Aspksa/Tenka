"""Scene craft stays local and respects the novel boundary and timeline."""
import json
import tempfile
import unittest
from pathlib import Path

from scene_craft import APPROACHES, MAX_FINDINGS, MAX_DIFF_OPERATIONS, scene_diff
from server import App


class NoCloud:
    def models(self,key):
        return ["mock"]
    def complete(self,*a):
        raise AssertionError("Local craft must not invoke a model")


class SceneCraftTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.a = App(Path(self.temp.name)/"test.db",NoCloud())
    def tearDown(self):
        self.temp.cleanup()
    def new(self, title="Дворец", premise="Антон прибыл в новый город."):
        response = self.a.create_novel(title,premise)
        nid = response["novel"]["id"]
        return nid, self.a.novel_part(nid,response["parts"][0]["id"])
    def save(self,nid,p,body="",facts="",intent="",summary="История"):
        return self.a.save_novel_part(nid,p["id"],p["revision"],p["title"],intent,body,summary,facts)
    def accept(self,nid,p,allow=False):
        self.a.accept_novel_part(nid,p["id"],p["revision"],allow)
    def test_auto_and_explicit_all_approaches(self):
        n,p = self.new()
        sample = {"action":"Бой и погоня","dialogue":"Живой диалог","romance":"Романтика и поцелуй",
                  "tension":"Нарастает напряжение","twist":"Поворот сюжета и разоблачение",
                  "reflective":"Внутренний монолог и мысли","cinematic":"Кинематографические кадры"}
        for mode,q in sample.items():
            with self.subTest(mode=mode):
                result = self.a.scene_plan(n,p["id"],q)
                self.assertEqual(result["approach"],mode)
                self.assertEqual(result["label"],APPROACHES[mode]["label"])
                self.assertIn("ограниченную перспективу",result["instruction"])
                self.assertTrue(result["beats"] and result["checks"])
                self.assertEqual(self.a.scene_plan(n,p["id"],"Бой",mode)["approach"],mode)
        self.assertEqual(self.a.scene_plan(n,p["id"])["approach"],"cinematic")
        with self.assertRaises(ValueError):
            self.a.scene_plan(n,p["id"],"q","bad")
    def test_current_instruction_outranks_saved_intent_and_no_cross_roman(self):
        n,p = self.new()
        p = self.save(n,p,body="Долгая беседа и разговор",intent="Любовь и поцелуй")
        self.assertEqual(self.a.scene_plan(n,p["id"])["approach"],"romance")
        self.assertEqual(self.a.scene_plan(n,p["id"],"Новая погоня")["approach"],"action")
        self.assertEqual(self.a.scene_plan(n,p["id"],"Без романтики, живой диалог")["approach"],"dialogue")
        self.assertEqual(self.a.scene_plan(n,p["id"],"Без романтики, диалог")["approach"],"dialogue")
        n2,p2 = self.new("Чужая история","Тайна незнакомого романа")
        with self.assertRaises(ValueError):
            self.a.scene_plan(n,p2["id"])
        with self.assertRaises(ValueError):
            self.a.scene_check(n2,p["id"])
        self.assertNotIn("незнакомого романа",json.dumps(self.a.scene_plan(n,p["id"]),ensure_ascii=False))
    def test_dialogue_and_repeat_with_exact_excerpt(self):
        n,p = self.new()
        line = "Герой долго смотрел в открытые окна."
        body = line+"\n— Привет, сказал Антон.\n"+line+"\nПотом он улыбнулся."
        p = self.save(n,p,body)
        result = self.a.scene_check(n,p["id"])
        m = result["metrics"]
        self.assertEqual(m["paragraphs"],4)
        self.assertEqual(m["sentences"],4)
        self.assertEqual(m["dialogue_lines"],1)
        self.assertGreater(m["dialogue_share"],0)
        self.assertTrue(any(f["kind"]=="repeat-line" and f["excerpt"]==line for f in result["findings"]))
        repeats = [f for f in result["findings"] if f["kind"]=="repeat-phrase"]
        self.assertTrue(repeats)
        self.assertTrue(all(f["excerpt"] in body for f in repeats))
        self.assertEqual(self.a.scene_check(n,p["id"],"  Новый текст.  ")["metrics"]["characters"],16)
        self.assertEqual(self.a.novel_part(n,p["id"])["body"],body)
    def test_literal_previous_part_and_temporal_canon(self):
        n,p = self.new()
        phrase = "Антон медленно открыл тяжёлую дубовую дверь старой библиотеки рядом с башней."
        p = self.save(n,p,phrase,"Королева · хвосты: 30")
        self.accept(n,p)
        second = self.a.new_novel_part(n)
        second = self.save(n,second,phrase+" Затем улыбнулся.","Королева · хвосты: 31")
        findings = self.a.scene_check(n,second["id"])["findings"]
        repeated = next(f for f in findings if f["kind"]=="previous-repeat")
        self.assertIn(repeated["excerpt"],phrase)
        self.assertEqual(repeated["source"]["part_id"],p["id"])
        self.assertEqual(repeated["source"]["part"],1)
        self.assertIn(repeated["source"]["excerpt"],phrase)
        conflict = next(f for f in findings if f["kind"]=="canon-change")
        self.assertEqual(conflict["excerpt"],"Королева · хвосты: 31")
        self.assertEqual(conflict["source"]["expected"],"30")
        self.assertEqual(conflict["source"]["proposed"],"31")
        self.assertEqual(conflict["source"]["part_id"],p["id"])
        self.accept(n,second,True)
        # Later accepted change must not affect evidence for the earlier part.
        self.assertFalse(any(f["kind"]=="canon-change" for f in self.a.scene_check(n,p["id"])["findings"]))
        self.assertEqual(self.a.novel_state(n)["canon"][0]["value"],"31")
        n2,p2 = self.new("Чужая", "Другое событие")
        p2 = self.save(n2,p2,phrase,"Королева · хвосты: 40")
        self.assertFalse(any(f["kind"] in ("canon-change","previous-repeat") for f in self.a.scene_check(n2,p2["id"])["findings"]))
    def test_incomplete_facts_and_rhythm_are_hints_not_edits(self):
        n,p = self.new()
        body = ("Ветер " * 56).strip()+".\nДа. Нет. Жди. Стой. Уйди. Иди."
        p = self.save(n,p,body,facts="Не дописан факт")
        result = self.a.scene_check(n,p["id"])
        self.assertTrue(any(f["kind"]=="canon-format" for f in result["findings"]))
        self.assertTrue(any(f["kind"]=="sentence-rhythm" and f["severity"]=="hint" for f in result["findings"]))
        self.assertIn("не оценка художественного качества",result["note"])
        self.assertEqual(self.a.novel_part(n,p["id"])["body"],body)
    def test_diff_evidence_and_bounds(self):
        before = "Антон шёл.\nСтарая строка.\nКонец."
        after = "Антон шёл.\nНовая строка.\nКонец."
        result = scene_diff(before,after)
        self.assertEqual(result["metrics"]["added_words"],1)
        self.assertEqual(result["metrics"]["removed_words"],1)
        self.assertEqual(result["operations"][0]["before"],"Старая строка.")
        self.assertEqual(result["operations"][0]["after"],"Новая строка.")
        self.assertEqual(result["operations"][0]["before_line"],2)
        self.assertEqual(result,self.a.scene_diff(before,after))
        n,p = self.new()
        long = ("Антон прошёл через тихий сад.\n"*900)[:24000]
        result = self.a.scene_check(n,p["id"],long)
        self.assertLessEqual(len(result["findings"]),MAX_FINDINGS)
        self.assertLessEqual(len(json.dumps(result,ensure_ascii=False)),20000)
        result = scene_diff("x\n"*10000,"y\n"*10000)
        self.assertTrue(result["truncated"])
        self.assertTrue(result["metrics"]["word_counts_partial"])
        self.assertTrue(result["metrics"]["line_counts_partial"])
        self.assertLessEqual(len(result["operations"]),MAX_DIFF_OPERATIONS)
        self.assertLessEqual(len(result["operations"][0]["before"]),260)
        with self.assertRaises(ValueError):
            self.a.scene_check(n,p["id"],"X"*24001)
        with self.assertRaises(ValueError):
            scene_diff("X"*24001,"")
    def test_novel_preview_uses_real_plan_without_provider(self):
        n,p = self.new()
        self.a.connect("mock-only")
        self.a.select("mock")
        result = self.a.novel_preview(n,p["id"],"continue","Нежная романтика",approach="romance")
        self.assertEqual(result["scene_plan"]["approach"],"romance")
        self.assertIn("Романтика",result["messages"][0]["content"])
        self.assertIn("собственную инициативу",result["messages"][0]["content"])
        self.assertLessEqual(sum(len(x["content"]) for x in result["messages"]),24000)


if __name__ == "__main__":
    unittest.main()
