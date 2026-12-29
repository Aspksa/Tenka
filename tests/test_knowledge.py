import tempfile
import unittest
from pathlib import Path

from knowledge import KnowledgeMixin
from server import App


# The mixin remains independently testable before/after App integration.
if issubclass(App, KnowledgeMixin):
    KnowledgeApp=App
else:
    class KnowledgeApp(KnowledgeMixin,App):
        def __init__(self,path,provider=None):
            super().__init__(path,provider)
            with self.db() as c:self.init_knowledge(c)


class NoCloud:
    def models(self,*a):raise AssertionError('Knowledge must remain local')
    def complete(self,*a):raise AssertionError('Knowledge must remain local')


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db.sqlite';self.a=KnowledgeApp(self.path,NoCloud())
    def tearDown(self):self.tmp.cleanup()
    def lesson(self,agent='maid',outcome='helped',text='Сверять журнал ремонта перед запуском.',request='r1'):
        with self.a.db() as c:c.execute("INSERT INTO requests(id,agent,model,question,status,answer) VALUES(?,?,?,'task','complete','answer')",(request,agent,'test'))
        self.a.save_lesson(agent,request,outcome,text)
        with self.a.db() as c:return c.execute('SELECT id FROM lessons WHERE agent=? AND request_id=?',(agent,request)).fetchone()[0]
    def test_explicit_sharing_and_retrieval_isolation(self):
        id=self.lesson()
        self.a.save_memory('maid','Секрет ремонта Мирай')
        self.a.save_memory('empress','Личный журнал налогов')
        self.assertEqual(self.a.shared_library(),[])
        self.assertEqual(self.a.retrieve_knowledge('empress','ремонт')['results'],[])
        self.assertEqual({r['source'] for r in self.a.retrieve_knowledge('maid','ремонта')['results']},{'lessons','memory'})
        shared=self.a.share_lesson('maid',id)[0]
        self.assertEqual(self.a.share_lesson('maid',id),[shared])  # idempotent
        result=self.a.retrieve_knowledge('empress','ремонтом')
        self.assertEqual([r['source'] for r in result['results']],['shared'])
        self.assertEqual(result['counts']['shared'],1)
        self.assertEqual(result['results'][0]['source_id'],shared['id'])
        self.assertNotIn('Секрет',str(result))
        self.assertEqual(self.a.growth_summary('empress')['available'],1)
        self.assertEqual(self.a.growth_summary('empress')['received'],0)
        self.a.adopt_shared('empress',shared['id'])
        self.assertEqual(self.a.growth_summary('empress')['received'],1)
        self.assertEqual(self.a.adopt_shared('empress',shared['id'])['received'],1)
        self.assertEqual(self.a.unadopt_shared('empress',shared['id'])['received'],0)
        self.assertEqual(self.a.growth_summary('maid')['confirmed'],1)
        self.assertEqual(self.a.growth_summary('maid')['helped'],1)
    def test_revocation_edit_and_republication(self):
        id=self.lesson(); old=self.a.share_lesson('maid',id)[0];self.a.adopt_shared('empress',old['id'])
        self.a.save_lesson('maid','r1','failed','Проверять журнал вручную.')
        self.assertEqual(self.a.shared_library(),[])
        self.assertEqual(self.a.growth_summary('empress')['received'],0)
        self.assertEqual(self.a.growth_summary('maid')['failed'],1)
        self.assertEqual(self.a.retrieve_knowledge('empress','ремонт')['results'],[])
        self.a.save_lesson('maid','r1','helped',old['text'])  # reverting never republishes
        self.assertEqual(self.a.shared_library(),[])
        new=self.a.share_lesson('maid',id)[0];self.assertNotEqual(old['id'],new['id'])
        self.assertEqual(self.a.growth_summary('empress')['received'],0)
        self.a.revoke_shared(new['id'])
        self.assertEqual(self.a.shared_library(),[])
        self.assertEqual(self.a.growth_summary('maid')['confirmed'],1)  # local lesson preserved
        new2=self.a.share_lesson('maid',id)[0]
        self.a.delete_lesson('maid',id)
        self.assertEqual(self.a.shared_library(),[])
        self.assertNotIn('share:'+str(new2['id']),{n['id'] for n in self.a.knowledge_graph()['nodes']})
    def test_requires_existing_completed_source_and_agent(self):
        id=self.lesson()
        for agent,value in [('empress',id),('maid',False),('maid','1'),('maid',-2),('maid',2**100)]:
            with self.assertRaises(ValueError):self.a.share_lesson(agent,value)
        shared=self.a.share_lesson('maid',id)[0]
        with self.assertRaises(ValueError):self.a.adopt_shared('maid',shared['id'])
        with self.a.db() as c:c.execute("UPDATE requests SET status='unknown' WHERE id='r1'")
        self.assertEqual(self.a.shared_library(),[])
        with self.assertRaises(ValueError):self.a.share_lesson('maid',id)
        with self.a.db() as c:c.execute("UPDATE requests SET status='complete' WHERE id='r1'")
        self.assertEqual(self.a.shared_library(),[])
        with self.assertRaises(ValueError):self.a.adopt_shared('empress',shared['id'])
    def test_document_search_local_restart_and_delete(self):
        content=('Пустой раздел для проверки. '*90)+'\nКонтрольный блок: телескоп астрономической станции.\n'+('Обычный текст отчёта. '*90)
        doc=self.a.import_document('maid','Отчёт станции',content)
        self.assertGreater(doc['chunks'],1)
        self.assertEqual(self.a.list_documents('empress'),[])
        a=KnowledgeApp(self.path,NoCloud())
        results=a.retrieve_knowledge('maid','телескоп')['results']
        self.assertTrue(results)
        self.assertEqual(results[0]['document_id'],doc['id'])
        self.assertEqual(results[0]['title'],'Отчёт станции')
        self.assertEqual(a.retrieve_knowledge('empress','телескоп')['results'],[])
        with self.assertRaises(ValueError):a.delete_document('empress',doc['id'])
        self.assertEqual(a.delete_document('maid',doc['id']),[])
        self.assertEqual(a.retrieve_knowledge('maid','телескоп')['results'],[])
    def test_graph_integrity(self):
        id=self.lesson(); shared=self.a.share_lesson('maid',id)[0]
        self.a.adopt_shared('empress',shared['id']);self.a.save_memory('empress','Реальная запись')
        self.a.import_document('maid','Справка','Текст справки')
        graph=self.a.knowledge_graph();ids=[n['id'] for n in graph['nodes']]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(all(l['source'] in ids and l['target'] in ids for l in graph['links']))
        self.assertIn({'source':'request:r1','target':'lesson:'+str(id),'kind':'evidence'},graph['links'])
        self.assertIn({'source':'lesson:'+str(id),'target':'share:'+str(shared['id']),'kind':'published'},graph['links'])
        self.assertIn({'source':'share:'+str(shared['id']),'target':'agent:empress','kind':'adopted'},graph['links'])
        self.a.revoke_shared(shared['id']);self.assertNotIn('share:'+str(shared['id']),{n['id'] for n in self.a.knowledge_graph()['nodes']})
    def test_bounds_and_empty_retrieval(self):
        for title,body in [('', 'abc'),('too long','x'*24001),('x','\x00')]:
            with self.assertRaises(ValueError):self.a.import_document('maid',title,body)
        with self.assertRaises(ValueError):self.a.retrieve_knowledge('maid',' ')
        self.a.save_memory('maid','Космическая станция')
        for q in ['и в не на','Бензиновая заправка']:
            self.assertEqual(self.a.retrieve_knowledge('maid',q)['results'],[])
        for i in range(24):self.a.save_memory('maid','Станция '+('Проверка '*215)+str(i))
        results=self.a.retrieve_knowledge('maid','станция')['results']
        self.assertLessEqual(len(results),12);self.assertLessEqual(sum(len(r['text']) for r in results),12000)
        self.assertGreater(self.a.retrieve_knowledge('maid','станция')['counts']['memory'],len(results))

if __name__=='__main__':unittest.main()
