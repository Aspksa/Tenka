import tempfile,unittest,urllib.parse
from pathlib import Path
from server import App
class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.a=App(Path(self.temp.name)/"db")
    def tearDown(self): self.temp.cleanup()
    def test_research_query_only(self):
        self.a.key="private-key"
        self.a.save_memory("scout","private-memory")
        seen=[]
        def fetch(url):
            seen.append(url)
            return {"query":{"search":[{"title":"Test","snippet":"<b>Found</b>","timestamp":"2026-01-01T00:00:00Z"}]}}
        self.a._research_fetch=fetch
        r=self.a.research("открытый запрос", "wiki_ru")
        self.assertEqual(len(seen),1)
        self.assertEqual(urllib.parse.urlsplit(seen[0]).hostname,"ru.wikipedia.org")
        self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0]).query)["srsearch"],["открытый запрос"])
        self.assertNotIn("private",seen[0])
        self.assertEqual(r["results"][0]["snippet"],"Found")
        self.assertEqual(r["results"][0]["url"],"https://ru.wikipedia.org/wiki/Test")
        with self.assertRaises(ValueError): self.a.research("test","http://localhost")
        self.assertEqual(len(seen),1)
    def test_source_links_validated(self):
        self.a._research_fetch=lambda u: {"items":[{"full_name":"a/b","description":"repo"},{"full_name":"javascript:alert(1)"}]}
        self.assertEqual([x["url"] for x in self.a.research("repo","github")["results"]],["https://github.com/a/b"])
    def test_guard_does_not_expose_key(self):
        self.a.key="secret"
        result=self.a.guard_report()
        self.assertTrue(result["connected"])
        self.assertNotIn("secret",str(result))
    def test_rag_snapshot_revoke_prevents_send(self):
        class Mock:
            def models(self,key):return ["mock"]
            def complete(self,*args):raise AssertionError("Unexpected call")
        self.a.provider=Mock();self.a.connect("test");self.a.select("mock")
        doc=self.a.import_document("librarian","Протокол","Двигатель требует проверки")
        preview=self.a.preview("librarian","Проверка двигателя",False,False,False,True)
        self.assertIn("Двигатель",str(preview))
        self.a.delete_document("librarian",doc["id"])
        with self.assertRaises(ValueError):self.a.send(preview["id"],"librarian")
    def test_court_own_context_is_explicit_and_versioned(self):
        class Mock:
            def models(self,key):return ["mock"]
            def complete(self,*args):raise AssertionError("Unexpected call")
        self.a.provider=Mock();self.a.connect("test");self.a.select("mock")
        doc=self.a.import_document("librarian","Двигатель","Двигатель: личная выписка Сэйры")
        self.a.save_memory("maid","Двигатель: чужой секрет")
        plain=self.a.court_preview("Сэйра, проверь документ про двигатель")
        self.assertNotIn("личная выписка",str(plain))
        p=self.a.court_preview("Сэйра, проверь документ про двигатель",include_own=True)
        self.assertIn("личная выписка",str(p));self.assertNotIn("чужой секрет",str(p))
        self.a.delete_document("librarian",doc["id"])
        with self.assertRaises(ValueError):self.a.court_send(p["id"])
    def test_explicit_feedback_only(self):
        with self.a.db() as c:
            c.execute("INSERT INTO requests(id,agent,model,question,status) VALUES('r','maid','m','Вопрос','complete')")
        self.assertIsNone(self.a.feedback_candidate("maid","надеюсь, помогло"))
        r=self.a.feedback_candidate("maid","Не помогло: проверять сперва журнал")
        self.assertEqual((r["request_id"],r["outcome"]),("r","failed"))
        self.assertEqual(self.a.growth_summary("maid")["confirmed"],0)
        self.a.save_lesson("maid",r["request_id"],r["outcome"],r["text"])
        self.assertEqual(self.a.growth_summary("maid")["failed"],1)
        with self.assertRaises(ValueError):self.a.feedback_candidate("empress","Помогло: правило")
